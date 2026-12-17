import {useCallback, useEffect, useMemo, useState, type CSSProperties} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {CheckboxInput} from '@astryxdesign/core/CheckboxInput';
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
} from '@heroicons/react/24/outline';
import {
  api,
  DOC_TYPE_LABELS,
  errorMessage,
  fileUrl,
  renderTemplate,
  settingsPayload,
  stripEmoji,
  type Batch,
  type BatchResult,
  type DocType,
  type Settings,
} from '../api';
import {footerActionsZone, footerZone, MultilineText, ResultStatus} from '../components/status';
import {navigate} from '../nav';

const STEPS = [{label: 'Carica'}, {label: 'Verifica'}, {label: 'Invia'}];
const PLACEHOLDERS = ['{NOME}', '{COGNOME}', '{MESE}', '{TIPO}', '{FILE}'];
const AUTO = 'AUTO';
const TYPE_OPTIONS = [
  {value: AUTO, label: 'Automatico', description: 'Riconosciuto dal contenuto del PDF'},
  ...(Object.keys(DOC_TYPE_LABELS) as DocType[]).map(t => ({value: t, label: DOC_TYPE_LABELS[t]})),
];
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

export default function InvioPage({isActive, initialBatchId}: {isActive: boolean; initialBatchId?: string}) {
  const showToast = useToast();
  const fail = useCallback(
    (e: unknown) => showToast({body: errorMessage(e), type: 'error', uniqueID: 'invio-error'}),
    [showToast],
  );

  const [step, setStep] = useState(0);
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [docType, setDocType] = useState<string>(AUTO);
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

  const loadSettings = useCallback(() => {
    api.getSettings().then(s => {
      setSettings(s);
      setSubject(s.email_subject);
      setBody(s.email_body);
    }, fail);
  }, [fail]);

  useEffect(loadSettings, [loadSettings]);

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
  const canSend = !!settings && !!settings.sender_email && settings.has_password;
  const isMessageDirty = !!settings && (subject !== settings.email_subject || body !== settings.email_body);
  const needsConfirm = anomalies.length > 0 && delivered === 0;

  async function analyze(file: File, type: string) {
    setIsAnalyzing(true);
    try {
      let b = await api.createBatch(file, type === AUTO ? '' : (type as DocType));
      if (extraFile) b = await api.setExtra(b.id, extraFile);
      setBatch(b);
      setSelectedCf(b.results[0]?.cf ?? null);
      setPage(0);
      setHasConfirmed(false);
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
      const saved = await api.putSettings({...settingsPayload(settings), email_subject: subject, email_body: body});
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

  function reset() {
    if (isRunning) return;
    setBatch(null);
    setPdfFile(null);
    setExtraFile(null);
    setDocType(AUTO);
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
        <Heading level={2}>Carica il PDF delle buste</Heading>
        <Text color="secondary">
          Scegli il file unico esportato dal programma paghe: viene diviso in un PDF per dipendente in base al codice
          fiscale. Il file originale non viene conservato.
        </Text>
      </VStack>
      <FileInput
        label="PDF delle buste paga"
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

  const columns: TableColumn<BatchResult>[] = [
    {
      key: 'nome',
      header: 'Dipendente',
      renderCell: r => (
        <VStack gap={0}>
          <Link onClick={() => { setSelectedCf(r.cf); setPage(0); }} weight={r.cf === selected?.cf ? 'semibold' : undefined}>
            {fullName(r) || 'Non in anagrafica'}
          </Link>
          <Text type="supporting" color="secondary" hasTabularNumbers>
            {r.cf}
          </Text>
        </VStack>
      ),
    },
    {
      key: 'email',
      header: 'Email',
      renderCell: r => (r.email ? <Text>{r.email}</Text> : <Text color="secondary">Nessuna</Text>),
    },
    {key: 'pages', header: 'Pag.', width: pixel(64), align: 'end', renderCell: r => <Text hasTabularNumbers>{r.pages}</Text>},
    {key: 'periodo', header: 'Periodo', width: pixel(150)},
    {
      key: 'stato',
      header: 'Stato',
      width: pixel(140),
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
        <Metric label="Buste trovate" value={results.length} />
        <Metric label="Con email" value={withEmail} />
        <Metric label="Senza email" value={results.length - withEmail} />
        <Metric label="Anomalie" value={anomalies.length} isAlert={anomalies.length > 0} />
      </Grid>

      <HStack gap={3} vAlign="end" wrap="wrap">
        <VStack gap={1}>
          <Text type="label">Tipo documento</Text>
          <HStack gap={2} vAlign="center">
            <Text weight="semibold">{typeLabel(batch.doc_type)}</Text>
            {batch.doc_type === batch.detected_type ? (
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
        <Button
          label="Rianalizza"
          icon={<Icon icon={ArrowPathIcon} size="sm" />}
          isLoading={isAnalyzing}
          isDisabled={!pdfFile || isRunning}
          onClick={() => pdfFile && analyze(pdfFile, reanalyzeType)}
        />
      </HStack>

      {anomalies.length > 0 ? (
        <Banner
          status="warning"
          title={`${anomalies.length} ${anomalies.length === 1 ? 'anomalia da controllare' : 'anomalie da controllare'}`}
          description="Controlla l'anteprima delle buste segnalate prima di inviare."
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
            <Heading level={3}>Messaggio</Heading>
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
                setSubject(settings.email_subject);
                setBody(settings.email_body);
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
        <Heading level={2}>Invia le buste</Heading>
        <Text color="secondary">
          Vengono inviate solo le buste con email non ancora consegnate: riprovare non manda mai due volte la stessa
          busta.
        </Text>
      </VStack>

      {settings && !canSend && (
        <Banner
          status="error"
          title="Account email non configurato"
          description="Inserisci email mittente e password in Impostazioni prima di inviare."
          endContent={<Button label="Vai a Impostazioni" variant="secondary" onClick={() => navigate('impostazioni')} />}
        />
      )}

      <MetadataList orientation="vertical">
        <MetadataListItem label="Da inviare">{pending}</MetadataListItem>
        <MetadataListItem label="Senza email">
          {results.length - withEmail > 0 ? `${results.length - withEmail} (non verranno inviate)` : 'Nessuna'}
        </MetadataListItem>
        <MetadataListItem label="Già inviate">{delivered}</MetadataListItem>
        <MetadataListItem label="Tipo documento">{typeLabel(batch.doc_type)}</MetadataListItem>
        <MetadataListItem label="Allegato aggiuntivo">{batch.extra_file ?? 'Nessuno'}</MetadataListItem>
        <MetadataListItem label="Mittente">
          {settings?.sender_email ? `${settings.sender_name ? `${settings.sender_name} · ` : ''}${settings.sender_email}` : 'Non configurato'}
        </MetadataListItem>
      </MetadataList>

      <Card variant="muted" padding={4}>
        <HStack gap={3} vAlign="center" wrap="wrap">
          <StackItem size="fill">
            <VStack gap={0.5}>
              <Text weight="semibold">Prova prima su di te</Text>
              <Text type="supporting" color="secondary">
                {settings?.sender_email
                  ? `Arriva a ${settings.sender_email} la busta di ${selected ? fullName(selected) || selected.cf : 'un dipendente'} con oggetto [PROVA].`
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

      {needsConfirm && !isRunning && (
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
    ? 'Configura prima account email e password'
    : pending === 0
      ? 'Non ci sono buste da inviare'
      : needsConfirm && !hasConfirmed
        ? 'Conferma di aver controllato le anomalie'
        : undefined;

  return (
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
                <Heading level={1}>Invio buste paga</Heading>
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
                    isDisabled={!pdfFile || isRunning}
                    tooltip={!pdfFile ? 'Scegli prima il PDF' : undefined}
                    onClick={() => pdfFile && analyze(pdfFile, docType)}
                  />
                )}
                {step === 1 && (
                  <Button label="Continua" variant="primary" isDisabled={results.length === 0} onClick={() => setStep(2)} />
                )}
                {step === 2 && (
                  <Button
                    label={isRunning ? 'Invio in corso...' : `Invia ${pending} ${pending === 1 ? 'busta' : 'buste'}`}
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
