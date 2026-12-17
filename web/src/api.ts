// Thin client for the local FastAPI backend (same origin; see server.py).

export type DocType = 'MENSILE' | 'TREDICESIMA' | 'QUATTORDICESIMA' | 'CU' | 'DOCUMENTO';
export type SmtpAuth = 'password' | 'oauth_microsoft';
export type EmailStyle = 'html' | 'text';
export type SecurityMode = 'auto' | 'ssl' | 'starttls';

export const APP_NAME = 'InviaCedolini';

export type Session = {
  token: string;
  app_name: string;
  version: string;
  doc_types: DocType[];
  data_dir: string;
  security_modes: SecurityMode[];
  installed: boolean;
  company: Company;
}

export type Company = {
  id: string;
  name: string;
  active: boolean;
}

export type Settings = {
  email_subject: string;
  email_body: string;
  smtp_server: string;
  smtp_port: number;
  smtp_security: SecurityMode;
  sender_email: string;
  sender_name: string;
  protect_pdf: boolean;
  throttle_seconds: number;
  archive: boolean;
  smtp_auth: SmtpAuth;
  ms_client_id: string;
  ms_tenant: string;
  email_style: EmailStyle;
  brand_color: string;
  email_footer: string;
  doc_subject: string;
  doc_body: string;
  retention_months: number;
  has_password: boolean;
  ms_connected: boolean;
  has_logo: boolean;
}

/** Fields the server computes: never sent back with PUT /api/settings. */
const READ_ONLY_SETTINGS = ['has_password', 'ms_connected', 'has_logo'] as const;
type ReadOnlySetting = (typeof READ_ONLY_SETTINGS)[number];
export type SettingsUpdate = Partial<Omit<Settings, ReadOnlySetting>> & {password?: string};

export type Employee = {
  CODICEFISCALE: string;
  EMAIL: string;
  NOME: string;
  COGNOME: string;
}

export type EmployeeRow = Employee & {
  problems: string[];
}

export type ResultState = '' | 'OK' | 'ERRORE' | 'NO EMAIL';

export type BatchResult = {
  cf: string;
  file: string;
  email: string | null;
  pages: number;
  nome: string;
  cognome: string;
  periodo: string;
  tipo: string;
  warnings: string[];
  /** false = not in the employee list: nome/cognome, if any, were read from the PDF */
  known?: boolean;
  stato: ResultState;
  errore: string;
}

export type Job = {
  running: boolean;
  done: number;
  total: number;
  current: string;
  finished_at: string | null;
  failed?: boolean;
  message: string;
}

export type Batch = {
  id: string;
  doc_type: DocType | null;
  doc_label: string;
  detected_type: DocType | null;
  results: BatchResult[];
  anomalies: string[];
  job: Job;
  has_report: boolean;
  extra_file: string | null;
}

export type HistoryRow = {
  id: string;
  data: string;
  destinatario: string;
  email: string;
  cf: string;
  stato: string;
  periodo: string;
  tipo: string;
  errore: string;
  file_available: boolean;
}

export type ScheduleStatus = 'programmato' | 'in corso' | 'inviato' | 'con errori';

export type Scheduled = {
  id: string;
  when: string;
  status: ScheduleStatus;
  count: number;
  periodo: string;
  doc_type: DocType | null;
  doc_label: string;
  message: string;
}

export type SignatureState = {has_signature: boolean; html: string; outlook: string[]};

export type OAuthStart = {user_code: string; verification_uri: string; expires_in: number};
export type OAuthStatus = {status: 'idle' | 'pending' | 'connected' | 'error'; message: string; connected: boolean};

export type UpdateInfo = {
  enabled: boolean;
  available: boolean;
  current: string;
  latest?: string;
  notes?: string;
  page?: string;
  error?: string;
}

export class ApiError extends Error {}

let session: Session | null = null;

export async function loadSession(): Promise<Session> {
  if (session) return session;
  const res = await fetch('/api/session');
  if (!res.ok) throw new ApiError('Impossibile contattare il programma: riavvialo.');
  session = (await res.json()) as Session;
  return session;
}

/** For <img src>, new windows and downloads: the token travels as ?t=. */
export function fileUrl(path: string, params: Record<string, string | number> = {}): string {
  const q = new URLSearchParams({...Object.fromEntries(Object.entries(params).map(([k, v]) => [k, String(v)])), t: session?.token ?? ''});
  return `${path}?${q.toString()}`;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const {token} = await loadSession();
  const headers: Record<string, string> = {'X-App-Token': token};
  let payload: BodyInit | undefined;
  if (body instanceof FormData) {
    payload = body;
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }
  let res: Response;
  try {
    res = await fetch(path, {method, headers, body: payload});
  } catch {
    throw new ApiError('Il programma non risponde: chiudi questa finestra e riapri ' + APP_NAME + '.');
  }
  if (!res.ok) {
    let detail = `Errore ${res.status}`;
    try {
      const data = await res.json();
      if (typeof data.detail === 'string') detail = data.detail;
      else if (Array.isArray(data.detail)) detail = 'Dati non validi: controlla i campi.';
    } catch {
      /* not JSON */
    }
    throw new ApiError(detail);
  }
  return (await res.json()) as T;
}

export const api = {
  getSettings: () => request<Settings>('GET', '/api/settings'),
  /** Partial update: send only the changed fields. */
  putSettings: (s: SettingsUpdate) => request<Settings>('PUT', '/api/settings', s),
  testConnection: () => request<{ok: boolean; message: string}>('POST', '/api/settings/test-connection'),

  getEmployees: () => request<{rows: EmployeeRow[]}>('GET', '/api/employees'),
  putEmployees: (rows: Employee[]) => request<{rows: EmployeeRow[]}>('PUT', '/api/employees', {rows}),
  importEmployees: (file: File, mode: 'merge' | 'replace') => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('mode', mode);
    return request<{rows: EmployeeRow[]; imported: number}>('POST', '/api/employees/import', fd);
  },

  createBatch: (file: File, docType: DocType | '', docLabel = '') => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('doc_type', docType);
    fd.append('doc_label', docLabel);
    return request<Batch>('POST', '/api/batches', fd);
  },
  getBatch: (id: string) => request<Batch>('GET', `/api/batches/${id}`),
  addBatchEmployees: (id: string, rows: {cf: string; email: string; nome: string; cognome: string}[]) =>
    request<Batch>('POST', `/api/batches/${id}/employees`, {rows}),
  setExtra: (id: string, file: File | null) => {
    const fd = new FormData();
    if (file) fd.append('file', file);
    return request<Batch>('POST', `/api/batches/${id}/extra`, fd);
  },
  sendTest: (id: string, cf?: string) =>
    request<{ok: boolean; message: string}>('POST', `/api/batches/${id}/test`, cf ? {cf} : {}),
  send: (id: string) => request<Batch>('POST', `/api/batches/${id}/send`),
  cancel: (id: string) => request<Batch>('POST', `/api/batches/${id}/cancel`),

  schedule: (id: string, when: string) => request<Scheduled>('POST', `/api/batches/${id}/schedule`, {when}),
  getScheduled: () => request<{rows: Scheduled[]}>('GET', '/api/scheduled'),
  cancelScheduled: (sid: string) => request<{rows: Scheduled[]}>('DELETE', `/api/scheduled/${sid}`),

  getHistory: () => request<{rows: HistoryRow[]}>('GET', '/api/history'),
  resend: (id: string, email?: string) =>
    request<{ok: boolean; message: string}>('POST', `/api/history/${id}/resend`, email ? {email} : {}),
  checkBounces: () => request<{bounced: {destinatario: string; email: string}[]}>('POST', '/api/history/check-bounces'),
  clearHistory: () => request<{ok: boolean}>('DELETE', '/api/history'),

  openOutput: () => request<{ok: boolean}>('POST', '/api/open-output'),

  getCompanies: () => request<{rows: Company[]}>('GET', '/api/companies'),
  createCompany: (name: string) => request<{id: string; rows: Company[]}>('POST', '/api/companies', {name}),
  renameCompany: (id: string, name: string) => request<{rows: Company[]}>('PUT', `/api/companies/${id}`, {name}),
  activateCompany: (id: string) => request<{rows: Company[]}>('POST', `/api/companies/${id}/activate`),
  deleteCompany: (id: string) => request<{rows: Company[]}>('DELETE', `/api/companies/${id}`),

  msStart: () => request<OAuthStart>('POST', '/api/oauth/microsoft/start'),
  msStatus: () => request<OAuthStatus>('GET', '/api/oauth/microsoft/status'),
  msDisconnect: () => request<{ok: boolean}>('POST', '/api/oauth/microsoft/disconnect'),

  uploadLogo: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<Settings>('POST', '/api/logo', fd);
  },
  deleteLogo: () => request<Settings>('DELETE', '/api/logo'),
  getSignature: () => request<SignatureState>('GET', '/api/signature'),
  uploadSignature: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<SignatureState>('POST', '/api/signature', fd);
  },
  importOutlookSignature: (name: string) => request<SignatureState>('POST', '/api/signature/outlook', {name}),
  deleteSignature: () => request<SignatureState>('DELETE', '/api/signature'),
  emailPreview: (params: {batch_id?: string; cf?: string; doc_type?: string}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v) as [string, string][]);
    return request<{subject: string; html: string}>('GET', `/api/email-preview?${q.toString()}`);
  },
  getDiagnostics: () => request<{text: string}>('GET', '/api/diagnostics'),
  importBackup: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{restored: string[]}>('POST', '/api/backup', fd);
  },
  runRetention: () => request<{entries: number; files: number}>('POST', '/api/retention/run'),

  checkUpdate: () => request<UpdateInfo>('GET', '/api/update/check'),
  applyUpdate: () => request<{message: string}>('POST', '/api/update/apply'),
};

export function errorMessage(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

/** The backend prefixes some anomaly lines with emoji; the UI shows none. */
export function stripEmoji(text: string): string {
  return text.replace(/[\p{Extended_Pictographic}\u{FE0F}\u{200D}]/gu, '').trim();
}

export const DOC_TYPE_LABELS: Record<DocType, string> = {
  MENSILE: 'Mensile',
  TREDICESIMA: 'Tredicesima',
  QUATTORDICESIMA: 'Quattordicesima',
  CU: 'CU',
  DOCUMENTO: 'Documento generico',
};

/** Same as modules/service.py doc_kind_label: the document name for generic documents. */
function docKindLabel(r: BatchResult): string {
  if (r.tipo === 'DOCUMENTO') return r.periodo || '';
  if (r.tipo === 'CU') return 'CU';
  return r.tipo ? r.tipo.charAt(0).toUpperCase() + r.tipo.slice(1).toLowerCase() : '';
}

/** Same substitution as modules/service.py render_template, for the preview. */
export function renderTemplate(template: string, r: BatchResult): string {
  const tipo = docKindLabel(r);
  return template
    .split('{NOME}').join(r.nome || '')
    .split('{COGNOME}').join(r.cognome || '')
    .split('{MESE}').join(r.periodo || '')
    .split('{TIPO}').join(tipo)
    .split('{FILE}').join(r.file || '');
}

/** Only the fields of `form` that differ from `saved` (PUT /api/settings is a partial update). */
export function settingsDiff(saved: Settings, form: Settings, password?: string): SettingsUpdate {
  const out: Record<string, unknown> = {};
  for (const key of Object.keys(form) as (keyof Settings)[]) {
    if ((READ_ONLY_SETTINGS as readonly string[]).includes(key)) continue;
    if (form[key] !== saved[key]) out[key] = form[key];
  }
  if (password) out.password = password;
  return out as SettingsUpdate;
}

/** "YYYY-MM-DDTHH:MM[:SS]" or "YYYY-MM-DD HH:MM[:SS]" -> "DD/MM/YYYY HH:MM". */
export function formatDateTime(value: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(value);
  return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}` : value;
}

/** The account can send: sender set plus password, or Microsoft 365 connected. */
export function isAccountReady(s: Settings): boolean {
  if (!s.sender_email) return false;
  return s.smtp_auth === 'oauth_microsoft' ? !!s.ms_client_id && s.ms_connected : s.has_password;
}

/** Title shown for a document: the name for generic documents, else the period. */
export function documentTitle(docType: string | null | undefined, periodo: string, docLabel?: string): string {
  if (docType === 'DOCUMENTO') return docLabel || periodo || 'Documento';
  const t = docType ? DOC_TYPE_LABELS[docType as DocType] ?? docType : '';
  return [t, periodo].filter(Boolean).join(' · ');
}
