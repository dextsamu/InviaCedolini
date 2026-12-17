// Thin client for the local FastAPI backend (same origin; see server.py).

export type DocType = 'MENSILE' | 'TREDICESIMA' | 'QUATTORDICESIMA' | 'CU';
export type SecurityMode = 'auto' | 'ssl' | 'starttls';

export type Session = {
  token: string;
  version: string;
  doc_types: DocType[];
  data_dir: string;
  security_modes: SecurityMode[];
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
  has_password: boolean;
}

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
    throw new ApiError('Il programma non risponde: controlla che la finestra del server sia aperta.');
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
  putSettings: (s: Omit<Settings, 'has_password'> & {password?: string}) =>
    request<Settings>('PUT', '/api/settings', s),
  testConnection: () => request<{ok: boolean; message: string}>('POST', '/api/settings/test-connection'),

  getEmployees: () => request<{rows: EmployeeRow[]}>('GET', '/api/employees'),
  putEmployees: (rows: Employee[]) => request<{rows: EmployeeRow[]}>('PUT', '/api/employees', {rows}),
  importEmployees: (file: File, mode: 'merge' | 'replace') => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('mode', mode);
    return request<{rows: EmployeeRow[]; imported: number}>('POST', '/api/employees/import', fd);
  },

  createBatch: (file: File, docType: DocType | '') => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('doc_type', docType);
    return request<Batch>('POST', '/api/batches', fd);
  },
  getBatch: (id: string) => request<Batch>('GET', `/api/batches/${id}`),
  setExtra: (id: string, file: File | null) => {
    const fd = new FormData();
    if (file) fd.append('file', file);
    return request<Batch>('POST', `/api/batches/${id}/extra`, fd);
  },
  sendTest: (id: string, cf?: string) =>
    request<{ok: boolean; message: string}>('POST', `/api/batches/${id}/test`, cf ? {cf} : {}),
  send: (id: string) => request<Batch>('POST', `/api/batches/${id}/send`),
  cancel: (id: string) => request<Batch>('POST', `/api/batches/${id}/cancel`),

  getHistory: () => request<{rows: HistoryRow[]}>('GET', '/api/history'),
  resend: (id: string, email?: string) =>
    request<{ok: boolean; message: string}>('POST', `/api/history/${id}/resend`, email ? {email} : {}),
  clearHistory: () => request<{ok: boolean}>('DELETE', '/api/history'),

  openOutput: () => request<{ok: boolean}>('POST', '/api/open-output'),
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
};

/** Same substitution as modules/service.py render_template, for the preview. */
export function renderTemplate(template: string, r: BatchResult): string {
  const tipo = r.tipo ? r.tipo.charAt(0).toUpperCase() + r.tipo.slice(1).toLowerCase() : '';
  return template
    .split('{NOME}').join(r.nome || '')
    .split('{COGNOME}').join(r.cognome || '')
    .split('{MESE}').join(r.periodo || '')
    .split('{TIPO}').join(tipo)
    .split('{FILE}').join(r.file || '');
}

export function settingsPayload(s: Settings, password?: string) {
  const {has_password: _ignored, ...rest} = s;
  void _ignored;
  return password ? {...rest, password} : rest;
}
