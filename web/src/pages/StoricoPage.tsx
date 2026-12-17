import {useCallback, useEffect, useMemo, useState} from 'react';
import {AlertDialog} from '@astryxdesign/core/AlertDialog';
import {Badge} from '@astryxdesign/core/Badge';
import {Button} from '@astryxdesign/core/Button';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {Icon} from '@astryxdesign/core/Icon';
import {Layout, LayoutContent, LayoutFooter} from '@astryxdesign/core/Layout';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {Table, type TableColumn, pixel} from '@astryxdesign/core/Table';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useToast} from '@astryxdesign/core/Toast';
import {ArrowPathIcon, EnvelopeOpenIcon, MagnifyingGlassIcon, TrashIcon} from '@heroicons/react/24/outline';
import {api, DOC_TYPE_LABELS, errorMessage, formatDateTime as formatDate, type DocType, type HistoryRow} from '../api';
import {StatusText} from '../components/status';

type StatusFilter = 'all' | 'ok' | 'error';

export default function StoricoPage() {
  const showToast = useToast();
  const [rows, setRows] = useState<HistoryRow[] | null>(null);
  const [status, setStatus] = useState<StatusFilter>('all');
  const [query, setQuery] = useState('');
  const [isClearOpen, setIsClearOpen] = useState(false);
  const [isClearing, setIsClearing] = useState(false);
  const [resendRow, setResendRow] = useState<HistoryRow | null>(null);
  const [resendEmail, setResendEmail] = useState('');
  const [isResending, setIsResending] = useState(false);
  const [isChecking, setIsChecking] = useState(false);

  const fail = useCallback(
    (e: unknown) => showToast({body: errorMessage(e), type: 'error', uniqueID: 'storico-error'}),
    [showToast],
  );

  const reload = useCallback(() => {
    api.getHistory().then(d => setRows(d.rows), fail);
  }, [fail]);

  useEffect(reload, [reload]);

  const visible = useMemo(() => {
    if (!rows) return [];
    const q = query.trim().toLowerCase();
    return rows.filter(r => {
      if (status === 'ok' && r.stato !== 'OK') return false;
      if (status === 'error' && r.stato === 'OK') return false;
      if (!q) return true;
      return [r.destinatario, r.email, r.cf, r.periodo].some(v => (v || '').toLowerCase().includes(q));
    });
  }, [rows, status, query]);

  const errorCount = rows?.filter(r => r.stato !== 'OK').length ?? 0;

  async function checkBounces() {
    setIsChecking(true);
    try {
      const {bounced} = await api.checkBounces();
      reload();
      showToast(
        bounced.length
          ? {body: `${bounced.length} ${bounced.length === 1 ? 'email tornata indietro' : 'email tornate indietro'}: controlla l'indirizzo e reinvia.`, type: 'error'}
          : {body: 'Nessuna email tornata indietro.'},
      );
    } catch (e) {
      fail(e);
    } finally {
      setIsChecking(false);
    }
  }

  async function clearHistory() {
    setIsClearing(true);
    try {
      await api.clearHistory();
      setIsClearOpen(false);
      showToast({body: 'Storico cancellato.'});
      reload();
    } catch (e) {
      fail(e);
    } finally {
      setIsClearing(false);
    }
  }

  async function resend() {
    if (!resendRow) return;
    setIsResending(true);
    try {
      const email = resendEmail.trim();
      const res = await api.resend(resendRow.id, email && email !== resendRow.email ? email : undefined);
      showToast({body: res.message});
      setResendRow(null);
      reload();
    } catch (e) {
      fail(e);
      reload();
    } finally {
      setIsResending(false);
    }
  }

  const columns: TableColumn<HistoryRow>[] = [
    {key: 'data', header: 'Data', width: pixel(140), renderCell: r => <Text hasTabularNumbers>{formatDate(r.data)}</Text>},
    {
      key: 'destinatario',
      header: 'Destinatario',
      renderCell: r => (
        <VStack gap={0}>
          <Text>{r.destinatario || 'Senza nome'}</Text>
          <Text type="supporting" color="secondary">{r.email || 'Nessuna email'}</Text>
        </VStack>
      ),
    },
    {
      key: 'periodo',
      header: 'Periodo / documento',
      width: pixel(170),
      renderCell: r => <Text maxLines={2}>{r.periodo}</Text>,
    },
    {
      key: 'tipo',
      header: 'Tipo',
      width: pixel(130),
      renderCell: r => <Text>{r.tipo === 'DOCUMENTO' ? 'Documento' : DOC_TYPE_LABELS[r.tipo as DocType] ?? r.tipo}</Text>,
    },
    {
      key: 'stato',
      header: 'Stato',
      renderCell: r =>
        r.stato === 'OK' ? (
          <StatusText variant="success" label="Inviata" />
        ) : (
          <VStack gap={0.5}>
            <HStack>
              <Badge variant="error" label={r.stato === 'RIFIUTATA' ? 'Tornata indietro' : 'Errore'} />
            </HStack>
            {r.errore && (
              <Text type="supporting" color="secondary" maxLines={2}>
                {r.errore}
              </Text>
            )}
          </VStack>
        ),
    },
    {
      key: 'actions',
      header: '',
      width: pixel(120),
      align: 'end',
      renderCell: r => (
        <Button
          label="Reinvia"
          size="sm"
          icon={<Icon icon={ArrowPathIcon} size="sm" />}
          isDisabled={!r.file_available}
          tooltip={r.file_available ? undefined : 'Il file non è più disponibile'}
          onClick={() => {
            setResendRow(r);
            setResendEmail(r.email || '');
          }}
        />
      ),
    },
  ];

  return (
    <Layout
      height="fill"
      contentWidth={1100}
      content={
        <LayoutContent role="main" padding={0}>
          <VStack padding={5} gap={5}>
            <HStack gap={3} vAlign="center" wrap="wrap">
              <StackItem size="fill">
                <VStack gap={1}>
                  <Heading level={1}>Storico invii</Heading>
                  <Text color="secondary">
                    {rows
                      ? `${rows.length} invii registrati${errorCount ? ` · ${errorCount} non riusciti` : ''}`
                      : 'Caricamento...'}
                  </Text>
                </VStack>
              </StackItem>
              <Button
                label="Controlla email tornate indietro"
                variant="secondary"
                icon={<Icon icon={EnvelopeOpenIcon} size="sm" />}
                isLoading={isChecking}
                isDisabled={!rows || !rows.some(r => r.stato === 'OK')}
                tooltip="Cerca nella posta in arrivo i messaggi di mancata consegna degli ultimi 30 giorni. Non modifica né cancella la posta."
                onClick={checkBounces}
              />
              <Button
                label="Cancella storico"
                variant="secondary"
                icon={<Icon icon={TrashIcon} size="sm" />}
                isDisabled={!rows || rows.length === 0}
                onClick={() => setIsClearOpen(true)}
              />
            </HStack>

            <HStack gap={3} vAlign="center" hAlign="between" wrap="wrap">
              <SegmentedControl label="Filtra per stato" value={status} onChange={v => setStatus(v as StatusFilter)}>
                <SegmentedControlItem value="all" label="Tutti" />
                <SegmentedControlItem value="ok" label="Inviati" />
                <SegmentedControlItem value="error" label="Non riusciti" />
              </SegmentedControl>
              <VStack width={320}>
                <TextInput
                  label="Cerca nello storico"
                  isLabelHidden
                  value={query}
                  onChange={setQuery}
                  placeholder="Cerca per nome, email, codice fiscale o periodo"
                  startIcon={<Icon icon={MagnifyingGlassIcon} size="sm" />}
                  hasClear
                />
              </VStack>
            </HStack>

            {rows && (
              <Table<HistoryRow>
                data={visible}
                columns={columns}
                idKey="id"
                density="compact"
                hasHover
                emptyState={
                  rows.length === 0 ? (
                    <EmptyState title="Nessun invio registrato" description="Qui compaiono le buste inviate e gli eventuali errori." isCompact />
                  ) : (
                    <EmptyState
                      title="Nessun risultato"
                      description="Nessun invio corrisponde ai filtri."
                      actions={
                        <Button
                          label="Azzera filtri"
                          variant="secondary"
                          onClick={() => {
                            setQuery('');
                            setStatus('all');
                          }}
                        />
                      }
                      isCompact
                    />
                  )
                }
              />
            )}
          </VStack>

          <AlertDialog
            isOpen={isClearOpen}
            onOpenChange={setIsClearOpen}
            title="Cancellare lo storico?"
            description="Vengono eliminate tutte le voci dello storico. Le buste archiviate restano nella cartella output, ma non si potranno più reinviare da qui."
            actionLabel="Cancella storico"
            cancelLabel="Annulla"
            isActionLoading={isClearing}
            onAction={clearHistory}
          />

          <Dialog isOpen={!!resendRow} onOpenChange={o => !o && setResendRow(null)} purpose="form" width={480}>
            {resendRow && (
              <Layout
                header={
                  <DialogHeader
                    title={resendRow.tipo === 'DOCUMENTO' ? 'Reinvia documento' : 'Reinvia busta'}
                    subtitle={`${resendRow.destinatario || resendRow.cf} · ${resendRow.periodo}`}
                    onOpenChange={o => !o && setResendRow(null)}
                  />
                }
                content={
                  <LayoutContent>
                    <TextInput
                      label="Email destinatario"
                      description="Puoi correggerla se quella registrata era sbagliata. L'anagrafica non viene modificata."
                      type="email"
                      value={resendEmail}
                      onChange={setResendEmail}
                      hasAutoFocus
                    />
                  </LayoutContent>
                }
                footer={
                  <LayoutFooter>
                    <HStack gap={2} hAlign="end">
                      <Button label="Annulla" variant="secondary" onClick={() => setResendRow(null)} />
                      <Button
                        label="Reinvia"
                        variant="primary"
                        isDisabled={!resendEmail.trim()}
                        isLoading={isResending}
                        onClick={resend}
                      />
                    </HStack>
                  </LayoutFooter>
                }
              />
            )}
          </Dialog>
        </LayoutContent>
      }
    />
  );
}
