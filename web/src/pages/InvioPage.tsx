import {useCallback, useEffect, useMemo, useState, type CSSProperties} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {CheckboxInput} from '@astryxdesign/core/CheckboxInput';
import {DateInput} from '@astryxdesign/core/DateInput';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {TimeInput, type ISOTimeString} from '@astryxdesign/core/TimeInput';
import type {ISODateString} from '@astryxdesign/core/Calendar';
import {Divider} from '@astryxdesign/core/Divider';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {FileInput} from '@astryxdesign/core/FileInput';
import {Grid} from '@astryxdesign/core/Grid';
import {Icon} from '@astryxdesign/core/Icon';
import {Layout, LayoutContent, LayoutFooter, LayoutHeader, LayoutPanel} from '@astryxdesign/core/Layout';
import {Link} from '@astryxdesign/core/Link';
import {List, ListItem} from '@astryxdesign/core/List';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';
import {ProgressBar} from '@astryxdesign/core/ProgressBar';
import {Selector} from '@astryxdesign/core/Selector';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {Step, Stepper} from '@astryxdesign/core/Stepper';
import {Table, type TableColumn, pixel} from '@astryxdesign/core/Table';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextArea} from '@astryxdesign/core/TextArea';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Token} from '@astryxdesign/core/Token';
import {Tooltip} from '@astryxdesign/core/Tooltip';
import {useToast} from '@astryxdesign/core/Toast';
import {
  ArrowTopRightOnSquareIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ExclamationTriangleIcon,
  ArrowDownTrayIcon,
  FolderOpenIcon,
  ArrowPathIcon,
  EnvelopeIcon,
  CalendarDaysIcon,
} from '@heroicons/react/24/outline';
import {
  api,
  DOC_TYPE_LABELS,
  errorMessage,
  fileUrl,
  formatDateTime,
  isAccountReady,
  renderTemplate,
  stripEmoji,
  type Batch,
  type Scheduled,
  type BatchResult,
  type DocType,
  type Settings,
} from '../api';
import {footerActionsZone, footerZone, MultilineText, ResultStatus} from '../components/status';
import {EmailPreview} from '../components/EmailPreview';
import {navigate} from '../nav';
import {SCHEDULE_NOTE} from './ProgrammatiPage';

const STEPS = [{label: 'Carica'}, {label: 'Verifica'}, {label: 'Invia'}];
const PLACEHOLDERS = ['{NOME}', '{COGNOME}', '{MESE}', '{TIPO}', '{FILE}'];
const AUTO = 'AUTO';
const TYPE_OPTIONS = [
  {value: AUTO, label: 'Automatico', description: 'Riconosciuto dal contenuto del PDF'},
  ...(Object.keys(DOC_TYPE_LABELS) as DocType[]).map(t => ({value: t, label: DOC_TYPE_LABELS[t]})),
];
const DOCUMENTO: DocType = 'DOCUMENTO';
const PROTECTED_NOTE =
  'Il PDF allegato è protetto: per aprirlo usa come password il tuo codice fiscale (16 caratteri, in maiuscolo).';

// The page image keeps the paper's proportions and never overflows the panel.
const previewImage: CSSProperties = {
  display: 'block',
  width: '100%',
  height: 'auto',
  borderRadius: 'var(--radius-container)',
};

function fullName(r: BatchResult) {
  return `${r.nome} ${r.cognome}`.trim();
}

function typeLabel(t: DocType | null | undefined) {
  return t ? DOC_TYPE_LABELS[t] ?? t : 'Non riconosciuto';
}

function batchTypeLabel(b: Batch) {
  return b.doc_type === DOCUMENTO ? `Documento generico: ${b.doc_label}` : typeLabel(b.doc_type);
}

function pad(n: number) {
  return String(n).padStart(2, '0');
}

function isoDate(d: Date): ISODateString {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}` as ISODateString;
}

/** Tomorrow at 09:00: a sensible first proposal for a scheduled send. */
function defaultSchedule() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return {date: isoDate(d), time: '09:00' as ISOTimeString};
}

export default function InvioPage({isActive, initialBatchId}: {isActive: boolean; initialBatchId?: string}) {
  const showToast = useToast();
  const fail = useCallback(
    (e: unknown) => showToast({body: errorMessage(e), type: 'error', uniqueID: 'invio-error'}),
    [showToast],
  );

  const [step, setStep] = useState(0);
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [docType, setDocType] = useState<string>(AUTO);
  const [docLabel, setDocLabel] = useState('');
  const [extraFile, setExtraFile] = useState<File | null>(null);
  const [batch, setBatch] = useState<Batch | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [reanalyzeType, setReanalyzeType] = useState<string>(AUTO);

  const [selectedCf, setSelectedCf] = useState<string | null>(null);
  const [page, setPage] = useState(0);

  const [settings, setSettings] = useState<Settings | null>(null);
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [isSavingMessage, setIsSavingMessage] = useState(false);

  const [hasConfirmed, setHasConfirmed] = useState(false);
  const [isTesting, setIsTesting] = useState(false);
  const [isStarting, setIsStarting] = useState(false);

  const [isScheduleOpen, setIsScheduleOpen] = useState(false);
  const [scheduleDate, setScheduleDate] = useState<ISODateString | undefined>();
  const [scheduleTime, setScheduleTime] = useState<ISOTimeString | undefined>();
  const [isScheduling, setIsScheduling] = useState(false);
  const [scheduled, setScheduled] = useState<Scheduled | null>(null);

  // Missing email, filled in from the review step and saved to the employee list
  const [emailCf, setEmailCf] = useState<string | null>(null);
  const [emailForm, setEmailForm] = useState({nome: '', cognome: '', email: ''});
  const [isSavingEmail, setIsSavingEmail] = useState(false);

  useEffect(() => {
    api.getSettings().then(setSettings, fail);
  }, [fail]);

  // Generic documents have their own subject/body templates
  const isDoc = batch?.doc_type === DOCUMENTO;
  const savedSubject = settings ? (isDoc ? settings.doc_subject : settings.email_subject) : '';
  const savedBody = settings ? (isDoc ? settings.doc_body : settings.email_body) : '';
  useEffect(() => {
    setSubject(savedSubject);
    setBody(savedBody);
  }, [savedSubject, savedBody]);

  // Re-read settings when coming back from Impostazioni, so the sender check is current
  useEffect(() => {
    if (isActive) api.getSettings().then(setSettings, () => {});
  }, [isActive]);

  // Deep link #/invio/<batchId>: reopen a batch still held by the backend
  useEffect(() => {
    if (!initialBatchId) return;
    api.getBatch(initialBatchId).then(
      b => {
        setBatch(b);
        setSelectedCf(b.results[0]?.cf ?? null);
        setReanalyzeType(b.doc_type ?? AUTO);
        if (b.doc_label) setDocLabel(b.doc_label);
        setStep(b.job.running || b.job.total > 0 ? 2 : 1);
      },
      () => {},
    );
  }, [initialBatchId]);

  // Live progress while the backend is sending
  const isRunning = !!batch?.job.running;
  useEffect(() => {
    if (!batch || !isRunning) return;
    const id = window.setInterval(() => {
      api.getBatch(batch.id).then(setBatch, () => {});
    }, 700);
    return () => window.clearInterval(id);
  }, [batch?.id, isRunning]); // eslint-disable-line react-hooks/exhaustive-deps

  const results = batch?.results ?? [];
  const anomalies = useMemo(() => (batch?.anomalies ?? []).map(stripEmoji), [batch]);
  const selected = results.find(r => r.cf === selectedCf) ?? results[0] ?? null;
  const withEmail = results.filter(r => r.email).length;
  const pending = results.filter(r => r.email && r.stato !== 'OK').length;
  const delivered = results.filter(r => r.stato === 'OK').length;
  const failed = results.filter(r => r.stato === 'ERRORE').length;
  const isFinished = !!batch && !isRunning && !!batch.job.finished_at;
  const canSend = !!settings && isAccountReady(settings);
  const isMessageDirty = !!settings && (subject !== savedSubject || body !== savedBody);
  const needsLabel = (t: string) => t === DOCUMENTO && !docLabel.trim();
  const needsConfirm = anomalies.length > 0 && delivered === 0;

  async function analyze(file: File, type: string) {
    setIsAnalyzing(true);
    try {
      let b = await api.createBatch(file, type === AUTO ? '' : (type as DocType), type === DOCUMENTO ? docLabel.trim() : '');
      if (extraFile) b = await api.setExtra(b.id, extraFile);
      setBatch(b);
      setSelectedCf(b.results[0]?.cf ?? null);
      setPage(0);
      setHasConfirmed(false);
      setScheduled(null);
      setReanalyzeType(type === AUTO ? AUTO : type);
      setStep(1);
      if (b.results.length === 0) {
        showToast({body: 'Nessuna busta trovata nel PDF.', type: 'error', uniqueID: 'invio-error'});
      }
    } catch (e) {
      fail(e);
    } finally {
      setIsAnalyzing(false);
    }
  }

  async function changeExtra(file: File | null) {
    setExtraFile(file);
    if (batch && !isRunning) {
      try {
        setBatch(await api.setExtra(batch.id, file));
      } catch (e) {
        fail(e);
      }
    }
  }

  async function saveMessage() {
    if (!settings) return;
    setIsSavingMessage(true);
    try {
      const saved = await api.putSettings(
        isDoc ? {doc_subject: subject, doc_body: body} : {email_subject: subject, email_body: body},
      );
      setSettings(saved);
      showToast({body: 'Messaggio salvato nelle impostazioni.'});
    } catch (e) {
      fail(e);
    } finally {
      setIsSavingMessage(false);
    }
  }

  async function sendTest() {
    if (!batch) return;
    setIsTesting(true);
    try {
      const res = await api.sendTest(batch.id, selected?.cf);
      showToast({body: res.message});
    } catch (e) {
      fail(e);
    } finally {
      setIsTesting(false);
    }
  }

  async function startSend() {
    if (!batch) return;
    setIsStarting(true);
    try {
      setBatch(await api.send(batch.id));
    } catch (e) {
      fail(e);
    } finally {
      setIsStarting(false);
    }
  }

  async function cancelSend() {
    if (!batch) return;
    try {
      setBatch(await api.cancel(batch.id));
      showToast({body: "Interruzione richiesta: l'invio si ferma dopo la busta in corso."});
    } catch (e) {
      fail(e);
    }
  }

  function openSchedule() {
    const d = defaultSchedule();
    setScheduleDate(d.date);
    setScheduleTime(d.time);
    setIsScheduleOpen(true);
  }

  const scheduleWhen = scheduleDate && scheduleTime ? `${scheduleDate}T${scheduleTime.slice(0, 5)}` : '';
  const scheduleError = !scheduleWhen
    ? undefined
    : new Date(scheduleWhen).getTime() < Date.now() + 2 * 60 * 1000
      ? "Scegli un orario almeno 2 minuti nel futuro."
      : undefined;

  async function confirmSchedule() {
    if (!batch || !scheduleWhen || scheduleError) return;
    setIsScheduling(true);
    try {
      setScheduled(await api.schedule(batch.id, scheduleWhen));
      setIsScheduleOpen(false);
    } catch (e) {
      fail(e);
    } finally {
      setIsScheduling(false);
    }
  }

  function openEmailDialog(r: BatchResult) {
    setEmailForm({nome: r.nome, cognome: r.cognome, email: ''});
    setEmailCf(r.cf);
  }

  async function saveEmail() {
    if (!batch || !emailCf) return;
    setIsSavingEmail(true);
    try {
      const b = await api.addBatchEmployees(batch.id, [{cf: emailCf, ...emailForm, email: emailForm.email.trim()}]);
      setBatch(b);
      // Straight on to the next employee without an email, if any
      const next = b.results.find(r => !r.email && r.cf !== emailCf);
      if (next) openEmailDialog(next);
      else setEmailCf(null);
    } catch (e) {
      fail(e);
    } finally {
      setIsSavingEmail(false);
    }
  }

  function reset() {
    if (isRunning) return;
    setBatch(null);
    setPdfFile(null);
    setExtraFile(null);
    setDocType(AUTO);
    setDocLabel('');
    setScheduled(null);
    setHasConfirmed(false);
    setStep(0);
  }

  function goTo(index: number) {
    if (index === 0 || batch) setStep(index);
  }

  if (!isActive) return null;

  // ── Step panels ────────────────────────────────────────────────────────────

  const uploadStep = (
    <VStack gap={5}>
      <VStack gap={1}>
        <Heading level={2}>Carica il PDF</Heading>
        <Text color="secondary">
          Scegli il file unico esportato dal programma paghe, oppure un PDF con un documento per ogni dipendente: viene
          diviso in un PDF per dipendente in base al codice fiscale. Il file originale non viene conservato.
        </Text>
      </VStack>
      <FileInput
        label={docType === DOCUMENTO ? 'PDF dei documenti' : 'PDF delle buste paga'}
        mode="dropzone"
        accept="application/pdf,.pdf"
        value={pdfFile}
        onChange={f => setPdfFile(Array.isArray(f) ? f[0] ?? null : f)}
        placeholder="Trascina qui il PDF o fai clic per sceglierlo"
        isRequired
      />
      <Selector
        label="Tipo documento"
        description="Lascia Automatico se non sei sicuro: puoi cambiarlo dopo l'analisi."
        options={TYPE_OPTIONS}
        value={docType}
        onChange={v => setDocType(v ?? AUTO)}
        width={320}
      />
      {docType === DOCUMENTO && (
        <TextInput
          label="Nome del documento"
          description="Compare nell'oggetto e nel testo dell'email e nel nome dei file, es. Comunicazione ferie."
          value={docLabel}
          onChange={setDocLabel}
          placeholder="Comunicazione ferie"
          isRequired
          width={420}
        />
      )}
      <FileInput
        label="Allegato aggiuntivo per tutti"
        description="Ad esempio una circolare: viene allegato a ogni email insieme alla busta."
        value={extraFile}
        onChange={f => changeExtra(Array.isArray(f) ? f[0] ?? null : f)}
        placeholder="Scegli un file"
        isOptional
      />
    </VStack>
  );

  // One period per batch is the norm: then it is shown once above the table, not on every row
  const periods = [...new Set(results.map(r => r.periodo))];
  const columns: TableColumn<BatchResult>[] = [
    {
      key: 'nome',
      header: 'Dipendente',
      width: pixel(180),
      renderCell: r => (
        <VStack gap={0}>
          <Link onClick={() => { setSelectedCf(r.cf); setPage(0); }} weight={r.cf === selected?.cf ? 'semibold' : undefined}>
            {fullName(r) || 'Non in anagrafica'}
          </Link>
          <Text type="supporting" color="secondary" hasTabularNumbers textWrap="nowrap">
            {r.cf}
          </Text>
        </VStack>
      ),
    },
    {
      key: 'email',
      header: 'Email',
      renderCell: r =>
        r.email ? (
          <Text maxLines={1} wordBreak="break-all">{r.email}</Text>
        ) : isRunning ? (
          <Text color="secondary">Nessuna</Text>
        ) : (
          <Button label="Aggiungi email" size="sm" onClick={() => openEmailDialog(r)} />
        ),
    },
    {key: 'pages', header: 'Pag.', width: pixel(56), align: 'end', renderCell: r => <Text hasTabularNumbers>{r.pages}</Text>},
    ...(periods.length > 1
      ? [
          {
            key: 'periodo',
            header: isDoc ? 'Documento' : 'Periodo',
            width: pixel(130),
            renderCell: (r: BatchResult) => <Text maxLines={2}>{r.periodo}</Text>,
          },
        ]
      : []),
    {
      key: 'stato',
      header: 'Stato',
      width: pixel(130),
      renderCell: r => (
        <HStack gap={1.5} vAlign="center">
          <ResultStatus stato={r.stato} hasEmail={!!r.email} />
          {r.warnings.length > 0 && (
            <Tooltip content={r.warnings.join(' · ')}>
              <Icon icon={ExclamationTriangleIcon} size="sm" color="warning" label={`${r.warnings.length} avvisi`} />
            </Tooltip>
          )}
        </HStack>
      ),
    },
  ];

  const reviewStep = batch && (
    <VStack gap={5}>
      <Grid columns={4} gap={3}>
        <Metric label={isDoc ? 'Documenti trovati' : 'Buste trovate'} value={results.length} />
        <Metric label="Con email" value={withEmail} />
        <Metric label="Senza email" value={results.length - withEmail} />
        <Metric label="Anomalie" value={anomalies.length} isAlert={anomalies.length > 0} />
      </Grid>

      <HStack gap={3} vAlign="end" wrap="wrap">
        <VStack gap={1}>
          <Text type="label">Tipo documento</Text>
          <HStack gap={2} vAlign="center">
            <Text weight="semibold">
              {batchTypeLabel(batch)}
              {!isDoc && periods.length === 1 && periods[0] ? ` · ${periods[0]}` : ''}
            </Text>
            {batch.doc_type === DOCUMENTO ? null : batch.doc_type === batch.detected_type ? (
              <Text type="supporting" color="secondary">riconosciuto automaticamente</Text>
            ) : (
              <Text type="supporting" color="secondary">scelto a mano (rilevato: {typeLabel(batch.detected_type)})</Text>
            )}
          </HStack>
        </VStack>
        <StackItem size="fill" />
        <Selector
          label="Cambia tipo"
          isLabelHidden
          options={TYPE_OPTIONS}
          value={reanalyzeType}
          onChange={v => setReanalyzeType(v ?? AUTO)}
          width={220}
          isDisabled={!pdfFile || isRunning}
          disabledMessage="Ricarica il PDF dal passo Carica per analizzarlo di nuovo."
        />
        {reanalyzeType === DOCUMENTO && (
          <TextInput
            label="Nome del documento"
            isLabelHidden
            value={docLabel}
            onChange={setDocLabel}
            placeholder="Nome del documento"
            width={200}
            isDisabled={!pdfFile || isRunning}
          />
        )}
        <Button
          label="Rianalizza"
          icon={<Icon icon={ArrowPathIcon} size="sm" />}
          isLoading={isAnalyzing}
          isDisabled={!pdfFile || isRunning || needsLabel(reanalyzeType)}
          tooltip={needsLabel(reanalyzeType) ? 'Indica il nome del documento' : undefined}
          onClick={() => pdfFile && analyze(pdfFile, reanalyzeType)}
        />
      </HStack>

      {anomalies.length > 0 ? (
        <Banner
          status="warning"
          title={`${anomalies.length} ${anomalies.length === 1 ? 'anomalia da controllare' : 'anomalie da controllare'}`}
          description={`Controlla l'anteprima ${isDoc ? 'dei documenti segnalati' : 'delle buste segnalate'} prima di inviare.`}
          collapsible={false}>
          <List density="compact" listStyle="disc">
            {anomalies.map((a, i) => (
              <ListItem key={i} label={<Text>{a}</Text>} />
            ))}
          </List>
        </Banner>
      ) : (
        <Banner status="success" title="Nessuna anomalia rilevata" />
      )}

      <Table<BatchResult>
        data={results}
        columns={columns}
        idKey="cf"
        density="compact"
        hasHover
        emptyState={<EmptyState title="Nessuna busta trovata" description="Il PDF non contiene codici fiscali riconoscibili." isCompact />}
      />
    </VStack>
  );

  const previewPanel = selected && batch && (
    <VStack gap={4}>
      <VStack gap={1}>
        <Heading level={3}>{fullName(selected) || 'Dipendente non in anagrafica'}</Heading>
        <Text type="supporting" color="secondary">{selected.file}</Text>
      </VStack>
      {selected.warnings.length > 0 && (
        <Banner status="warning" title={selected.warnings.join(' · ')} />
      )}
      <Card padding={0}>
        <img
          key={`${batch.id}-${selected.cf}-${page}`}
          src={fileUrl(`/api/batches/${batch.id}/preview/${encodeURIComponent(selected.cf)}`, {page})}
          alt={`Anteprima pagina ${page + 1} della busta di ${fullName(selected) || selected.cf}`}
          style={previewImage}
        />
      </Card>
      <HStack gap={2} vAlign="center">
        {selected.pages > 1 && (
          <>
            <Button
              label="Pagina precedente"
              isIconOnly
              size="sm"
              icon={<Icon icon={ChevronLeftIcon} size="sm" />}
              isDisabled={page === 0}
              onClick={() => setPage(p => Math.max(0, p - 1))}
            />
            <Text hasTabularNumbers>
              Pagina {page + 1} di {selected.pages}
            </Text>
            <Button
              label="Pagina successiva"
              isIconOnly
              size="sm"
              icon={<Icon icon={ChevronRightIcon} size="sm" />}
              isDisabled={page >= selected.pages - 1}
              onClick={() => setPage(p => Math.min(selected.pages - 1, p + 1))}
            />
          </>
        )}
        <StackItem size="fill" />
        <Button
          label="Apri PDF"
          size="sm"
          icon={<Icon icon={ArrowTopRightOnSquareIcon} size="sm" />}
          onClick={() => window.open(fileUrl(`/api/batches/${batch.id}/pdf/${encodeURIComponent(selected.cf)}`), '_blank')}
        />
      </HStack>

      <Divider />

      <VStack gap={3}>
        <HStack gap={2} vAlign="center">
          <StackItem size="fill">
            <Heading level={3}>{isDoc ? 'Messaggio per i documenti' : 'Messaggio'}</Heading>
          </StackItem>
          {isMessageDirty && <Badge variant="warning" label="Non salvato" />}
        </HStack>
        <TextInput label="Oggetto" value={subject} onChange={setSubject} size="sm" />
        <TextArea label="Testo" value={body} onChange={setBody} rows={6} size="sm" />
        <HStack gap={1} wrap="wrap">
          {PLACEHOLDERS.map(p => (
            <Token key={p} label={p} size="sm" onClick={() => setBody(b => `${b}${p}`)} description={`Aggiungi ${p} al testo`} />
          ))}
        </HStack>
        <HStack gap={2}>
          <Button
            label="Salva messaggio"
            variant="primary"
            size="sm"
            isDisabled={!isMessageDirty}
            isLoading={isSavingMessage}
            onClick={saveMessage}
          />
          {isMessageDirty && settings && (
            <Button
              label="Annulla modifiche"
              variant="ghost"
              size="sm"
              onClick={() => {
                setSubject(savedSubject);
                setBody(savedBody);
              }}
            />
          )}
        </HStack>
        <Card variant="muted" padding={3}>
          <VStack gap={2}>
            <Text type="supporting" color="secondary">
              Anteprima per {fullName(selected) || selected.cf}
            </Text>
            <Text weight="semibold">{renderTemplate(subject, selected)}</Text>
            <VStack gap={0}>
              <MultilineText text={renderTemplate(body, selected)} />
              {settings?.protect_pdf && (
                <>
                  <Text display="block">{' '}</Text>
                  <Text display="block">{PROTECTED_NOTE}</Text>
                </>
              )}
            </VStack>
          </VStack>
        </Card>
      </VStack>
    </VStack>
  );

  const sendColumns: TableColumn<BatchResult>[] = [
    {key: 'nome', header: 'Dipendente', renderCell: r => <Text>{fullName(r) || r.cf}</Text>},
    {key: 'email', header: 'Email', renderCell: r => (r.email ? <Text>{r.email}</Text> : <Text color="secondary">Nessuna</Text>)},
    {key: 'stato', header: 'Stato', width: pixel(140), renderCell: r => <ResultStatus stato={r.stato} hasEmail={!!r.email} />},
    {
      key: 'errore',
      header: 'Errore',
      renderCell: r => (r.errore ? <Text color="secondary" maxLines={2}>{r.errore}</Text> : null),
    },
  ];

  const job = batch?.job;
  const sendStep = batch && (
    <VStack gap={5}>
      <VStack gap={1}>
        <Heading level={2}>{isDoc ? 'Invia i documenti' : 'Invia le buste'}</Heading>
        <Text color="secondary">
          Vengono inviati solo i documenti con email non ancora consegnati: riprovare non manda mai due volte lo stesso
          documento. Puoi inviare subito oppure programmare l'invio.
        </Text>
      </VStack>

      {scheduled && (
        <Banner
          status="success"
          title={`Invio programmato per il ${formatDateTime(scheduled.when).replace(' ', ' alle ')}`}
          description={`${scheduled.count} ${scheduled.count === 1 ? 'destinatario' : 'destinatari'}. ${SCHEDULE_NOTE}`}
          endContent={<Button label="Vedi programmati" variant="secondary" onClick={() => navigate('programmati')} />}
        />
      )}

      {settings && !canSend && (
        <Banner
          status="error"
          title="Account email non configurato"
          description="Completa l'account email (mittente e password, oppure accesso Microsoft 365) in Impostazioni prima di inviare."
          endContent={<Button label="Vai a Impostazioni" variant="secondary" onClick={() => navigate('impostazioni')} />}
        />
      )}

      <MetadataList orientation="vertical">
        <MetadataListItem label="Da inviare">{pending}</MetadataListItem>
        <MetadataListItem label="Senza email">
          {results.length - withEmail > 0 ? `${results.length - withEmail} (non verranno inviate)` : 'Nessuna'}
        </MetadataListItem>
        <MetadataListItem label="Già inviate">{delivered}</MetadataListItem>
        <MetadataListItem label="Tipo documento">{batchTypeLabel(batch)}</MetadataListItem>
        <MetadataListItem label="Allegato aggiuntivo">{batch.extra_file ?? 'Nessuno'}</MetadataListItem>
        <MetadataListItem label="Mittente">
          {settings?.sender_email ? `${settings.sender_name ? `${settings.sender_name} · ` : ''}${settings.sender_email}` : 'Non configurato'}
        </MetadataListItem>
      </MetadataList>

      <VStack gap={2}>
        <Heading level={3}>Anteprima email</Heading>
        <EmailPreview
          ratio={3 / 2}
          batchId={batch.id}
          cf={selected?.cf}
          refreshKey={`${savedSubject}|${savedBody}`}
          caption={`Come la riceve ${selected ? fullName(selected) || selected.cf : 'il primo destinatario'}${isMessageDirty ? ' (le modifiche non salvate al messaggio non sono incluse)' : ''}.`}
        />
      </VStack>

      <Card variant="muted" padding={4}>
        <HStack gap={3} vAlign="center" wrap="wrap">
          <StackItem size="fill">
            <VStack gap={0.5}>
              <Text weight="semibold">Prova prima su di te</Text>
              <Text type="supporting" color="secondary">
                {settings?.sender_email
                  ? `Arriva a ${settings.sender_email} ${isDoc ? 'il documento' : 'la busta'} di ${selected ? fullName(selected) || selected.cf : 'un dipendente'} con oggetto [PROVA].`
                  : 'Configura il mittente per inviare una prova.'}
              </Text>
            </VStack>
          </StackItem>
          <Button
            label="Invia prova a me"
            icon={<Icon icon={EnvelopeIcon} size="sm" />}
            isLoading={isTesting}
            isDisabled={!canSend || isRunning}
            onClick={sendTest}
          />
        </HStack>
      </Card>


      {needsConfirm && !isRunning && !scheduled && (
        <CheckboxInput
          label={`Ho controllato ${anomalies.length === 1 ? "l'anomalia segnalata" : `le ${anomalies.length} anomalie segnalate`} e voglio procedere`}
          value={hasConfirmed}
          onChange={setHasConfirmed}
          isRequired
        />
      )}

      {job && (job.running || job.total > 0) && (
        <Card padding={4}>
          <VStack gap={3}>
            <HStack gap={3} vAlign="center">
              <StackItem size="fill">
                <Text weight="semibold">
                  {job.running
                    ? job.current
                      ? `Invio a ${job.current}...`
                      : 'Connessione al server di posta...'
                    : `Invio concluso alle ${job.finished_at ?? ''}`}
                </Text>
              </StackItem>
              <Text hasTabularNumbers color="secondary">
                {job.done} di {job.total}
              </Text>
              {job.running && <Button label="Interrompi" variant="destructive" size="sm" onClick={cancelSend} />}
            </HStack>
            <ProgressBar
              label="Avanzamento invio"
              isLabelHidden
              value={job.done}
              max={Math.max(job.total, 1)}
              variant={job.running ? 'accent' : failed > 0 ? 'warning' : 'success'}
            />
            {job.message && !job.failed && <Text color="secondary">{job.message}</Text>}
          </VStack>
        </Card>
      )}

      {isFinished && batch.job.failed && (
        <Banner
          status="error"
          title="Invio non partito"
          description={batch.job.message.replace(/^Invio non partito: /, '')}
        />
      )}

      {isFinished && !batch.job.failed && (
        <Banner
          status={failed > 0 ? 'warning' : 'success'}
          title={failed > 0 ? `${delivered} inviate, ${failed} non riuscite` : `${delivered} buste inviate`}
          description={failed > 0 ? 'Controlla gli errori qui sotto, correggi e premi Riprova falliti.' : undefined}
        />
      )}

      {isFinished && (
        <HStack gap={2} wrap="wrap">
          {batch.has_report && (
            <Button
              label="Scarica report"
              icon={<Icon icon={ArrowDownTrayIcon} size="sm" />}
              href={fileUrl(`/api/batches/${batch.id}/report`)}
            />
          )}
          <Button
            label="Apri cartella output"
            icon={<Icon icon={FolderOpenIcon} size="sm" />}
            clickAction={() => api.openOutput().then(() => undefined, e => { fail(e); })}
          />
          {failed > 0 && (
            <Button
              label="Riprova falliti"
              icon={<Icon icon={ArrowPathIcon} size="sm" />}
              isLoading={isStarting}
              isDisabled={!canSend}
              onClick={startSend}
            />
          )}
          <StackItem size="fill" />
          <Button label="Nuovo invio" variant="ghost" onClick={reset} />
        </HStack>
      )}

      <Table<BatchResult> data={results} columns={sendColumns} idKey="cf" density="compact" />

    </VStack>
  );

  // ── Frame (form-wizard template) ───────────────────────────────────────────

  const isWide = step === 1;
  const sendDisabledReason = !canSend
    ? "Configura prima l'account email"
    : scheduled
      ? 'Invio già programmato: annullalo da Programmati per inviare ora'
      : pending === 0
        ? 'Non ci sono documenti da inviare'
        : needsConfirm && !hasConfirmed
          ? 'Conferma di aver controllato le anomalie'
          : undefined;
  const unit = isDoc ? (pending === 1 ? 'documento' : 'documenti') : pending === 1 ? 'busta' : 'buste';

  const scheduleDialog = (
    <Dialog isOpen={isScheduleOpen} onOpenChange={setIsScheduleOpen} purpose="form" width={520}>
      <Layout
        header={
          <DialogHeader
            title="Programma invio"
            subtitle={`${pending} ${unit} · ${batch ? batchTypeLabel(batch) : ''}`}
            onOpenChange={setIsScheduleOpen}
          />
        }
        content={
          <LayoutContent>
            <VStack gap={4}>
              <HStack gap={3} vAlign="start" wrap="wrap">
                <StackItem size="fill">
                  <DateInput
                    label="Data"
                    value={scheduleDate}
                    onChange={setScheduleDate}
                    min={isoDate(new Date())}
                    weekStartsOn="mon"
                    isRequired
                  />
                </StackItem>
                <TimeInput
                  label="Ora"
                  value={scheduleTime}
                  onChange={setScheduleTime}
                  hourFormat="24h"
                  increment={5}
                  isRequired
                  width={140}
                />
              </HStack>
              {scheduleError && <Banner status="error" title={scheduleError} />}
              <Text color="secondary">{SCHEDULE_NOTE}</Text>
              <Text type="supporting" color="secondary">
                Vengono programmati i documenti con email non ancora inviati, con il messaggio e l'allegato aggiuntivo
                attuali. Puoi annullare l'invio dalla pagina Programmati finché non è partito.
              </Text>
            </VStack>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack gap={2} hAlign="end">
              <Button label="Annulla" variant="secondary" onClick={() => setIsScheduleOpen(false)} />
              <Button
                label="Programma"
                variant="primary"
                isDisabled={!scheduleWhen || !!scheduleError}
                isLoading={isScheduling}
                onClick={confirmSchedule}
              />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );

  const emailTarget = results.find(r => r.cf === emailCf);
  const missingEmail = results.filter(r => !r.email).length;
  const closeEmail = (isOpen: boolean) => {
    if (!isOpen) setEmailCf(null);
  };
  const emailDialog = (
    <Dialog isOpen={!!emailTarget} onOpenChange={closeEmail} purpose="form" width={480}>
      <Layout
        header={
          <DialogHeader
            title="Aggiungi email"
            subtitle={`${emailTarget?.cf ?? ''}${missingEmail > 1 ? ` · ${missingEmail} senza email` : ''}`}
            onOpenChange={closeEmail}
          />
        }
        content={
          <LayoutContent>
            <VStack gap={4}>
              <Text color="secondary">
                Il dipendente viene salvato in anagrafica: dai prossimi invii l'email sarà già associata.
                {emailTarget?.known === false && fullName(emailTarget) ? ' Nome e cognome sono stati letti dal PDF: controllali.' : ''}
              </Text>
              <HStack gap={3} wrap="wrap">
                <StackItem size="fill">
                  <TextInput label="Nome" value={emailForm.nome} onChange={v => setEmailForm(f => ({...f, nome: v}))} />
                </StackItem>
                <StackItem size="fill">
                  <TextInput label="Cognome" value={emailForm.cognome} onChange={v => setEmailForm(f => ({...f, cognome: v}))} />
                </StackItem>
              </HStack>
              <TextInput
                label="Email"
                type="email"
                value={emailForm.email}
                onChange={v => setEmailForm(f => ({...f, email: v}))}
                placeholder="nome.cognome@example.com"
                isRequired
              />
            </VStack>
          </LayoutContent>
        }
        footer={
          <LayoutFooter>
            <HStack gap={2} hAlign="end">
              <Button label="Annulla" variant="secondary" onClick={() => setEmailCf(null)} />
              <Button
                label={missingEmail > 1 ? 'Salva e vai al prossimo' : 'Salva'}
                variant="primary"
                isDisabled={!emailForm.email.trim()}
                isLoading={isSavingEmail}
                onClick={saveEmail}
              />
            </HStack>
          </LayoutFooter>
        }
      />
    </Dialog>
  );

  return (
    <>
    {scheduleDialog}
    {emailDialog}
    <Layout
      height="fill"
      contentWidth={isWide ? undefined : 760}
      padding={5}
      defaultHasDividers
      header={
        <LayoutHeader hasDivider={false}>
          <VStack gap={5}>
            <HStack wrap="wrap" gap={3} vAlign="center">
              <StackItem size="fill">
                <Heading level={1}>{isDoc ? 'Invio documenti' : 'Invio buste paga'}</Heading>
              </StackItem>
              {batch && step > 0 && !isRunning && (
                <Button label="Ricomincia" variant="ghost" onClick={reset} />
              )}
            </HStack>
            <Stepper
              activeStep={step}
              orientation="horizontal"
              onStepClick={goTo}
              label="Avanzamento invio"
              density="balanced"
              indicatorPosition="on-track">
              {STEPS.map((s, i) => (
                <Step
                  key={s.label}
                  step={i}
                  label={s.label}
                  isDisabled={i > 0 && !batch}
                  status={i === 1 && batch && anomalies.length > 0 ? 'warning' : i === 2 && isFinished ? (failed ? 'warning' : 'success') : undefined}
                />
              ))}
            </Stepper>
          </VStack>
        </LayoutHeader>
      }
      end={
        isWide && batch ? (
          <LayoutPanel width={420} hasDivider padding={5} label="Anteprima busta">
            {previewPanel ?? <EmptyState title="Nessuna busta" description="Seleziona una riga per vederne l'anteprima." isCompact />}
          </LayoutPanel>
        ) : undefined
      }
      content={
        <LayoutContent role="main">
          {step === 0 && uploadStep}
          {step === 1 && reviewStep}
          {step === 2 && sendStep}
        </LayoutContent>
      }
      footer={
        <LayoutFooter>
          <HStack wrap="wrap" gap={3} vAlign="center">
            <StackItem size="fill" style={footerZone}>
              {step > 0 && (
                <Button label="Indietro" variant="secondary" onClick={() => setStep(s => s - 1)} />
              )}
            </StackItem>
            <Text type="supporting" color="secondary">
              Passo {step + 1} di {STEPS.length}
            </Text>
            <StackItem size="fill" style={footerActionsZone}>
              <HStack wrap="wrap" gap={3} hAlign="end">
                {step === 0 && batch && (
                  <Button label="Vai alla verifica" variant="secondary" onClick={() => setStep(1)} />
                )}
                {step === 0 && (
                  <Button
                    label={batch ? 'Analizza di nuovo' : 'Analizza'}
                    variant="primary"
                    isLoading={isAnalyzing}
                    isDisabled={!pdfFile || isRunning || needsLabel(docType)}
                    tooltip={!pdfFile ? 'Scegli prima il PDF' : needsLabel(docType) ? 'Indica il nome del documento' : undefined}
                    onClick={() => pdfFile && analyze(pdfFile, docType)}
                  />
                )}
                {step === 1 && (
                  <Button label="Continua" variant="primary" isDisabled={results.length === 0} onClick={() => setStep(2)} />
                )}
                {step === 2 && !isRunning && (
                  <Button
                    label="Programma invio..."
                    variant="secondary"
                    icon={<Icon icon={CalendarDaysIcon} size="sm" />}
                    isDisabled={!!sendDisabledReason}
                    tooltip={sendDisabledReason}
                    onClick={openSchedule}
                  />
                )}
                {step === 2 && (
                  <Button
                    label={isRunning ? 'Invio in corso...' : `Invia ${pending} ${unit}`}
                    variant="primary"
                    isLoading={isStarting || isRunning}
                    isDisabled={!!sendDisabledReason}
                    tooltip={sendDisabledReason}
                    onClick={startSend}
                  />
                )}
              </HStack>
            </StackItem>
          </HStack>
        </LayoutFooter>
      }
    />
    </>
  );
}

function Metric({label, value, isAlert}: {label: string; value: number; isAlert?: boolean}) {
  return (
    <Card variant={isAlert ? 'yellow' : 'muted'} padding={4}>
      <VStack gap={1}>
        <Text type="supporting" color="secondary">{label}</Text>
        <Text type="display-3" hasTabularNumbers>{value}</Text>
      </VStack>
    </Card>
  );
}
