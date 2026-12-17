import {useCallback, useEffect, useState} from 'react';
import {AlertDialog} from '@astryxdesign/core/AlertDialog';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {Icon} from '@astryxdesign/core/Icon';
import {Layout, LayoutContent} from '@astryxdesign/core/Layout';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {Table, type TableColumn, pixel} from '@astryxdesign/core/Table';
import {Heading, Text} from '@astryxdesign/core/Text';
import {useToast} from '@astryxdesign/core/Toast';
import {ArrowPathIcon, CalendarDaysIcon, XMarkIcon} from '@heroicons/react/24/outline';
import {api, documentTitle, errorMessage, formatDateTime, type Scheduled} from '../api';
import {StatusText} from '../components/status';
import {navigate} from '../nav';

export const SCHEDULE_NOTE =
  "Il computer deve essere acceso e con l'utente collegato all'orario scelto; il programma invece può restare chiuso. " +
  "Se a quell'ora il computer è spento, l'invio parte al primo accesso successivo.";

function ScheduleStatus({row}: {row: Scheduled}) {
  if (row.status === 'con errori') return <Badge variant="error" label="Con errori" />;
  if (row.status === 'inviato') return <StatusText variant="success" label="Inviato" />;
  if (row.status === 'in corso') return <StatusText variant="warning" label="In corso" />;
  return <StatusText variant="accent" label="Programmato" />;
}

export default function ProgrammatiPage() {
  const showToast = useToast();
  const [rows, setRows] = useState<Scheduled[] | null>(null);
  const [toCancel, setToCancel] = useState<Scheduled | null>(null);
  const [isCancelling, setIsCancelling] = useState(false);

  const fail = useCallback(
    (e: unknown) => showToast({body: errorMessage(e), type: 'error', uniqueID: 'prog-error'}),
    [showToast],
  );

  const reload = useCallback(() => {
    api.getScheduled().then(d => setRows(d.rows), fail);
  }, [fail]);

  useEffect(reload, [reload]);

  // While something is waiting or running, keep the list current without user action
  const isLive = !!rows?.some(r => r.status === 'programmato' || r.status === 'in corso');
  useEffect(() => {
    if (!isLive) return;
    const id = window.setInterval(() => api.getScheduled().then(d => setRows(d.rows), () => {}), 15000);
    return () => window.clearInterval(id);
  }, [isLive]);

  async function cancel() {
    if (!toCancel) return;
    setIsCancelling(true);
    try {
      const d = await api.cancelScheduled(toCancel.id);
      setRows(d.rows);
      setToCancel(null);
      showToast({body: 'Invio programmato annullato.'});
    } catch (e) {
      fail(e);
      reload();
    } finally {
      setIsCancelling(false);
    }
  }

  const waiting = rows?.filter(r => r.status === 'programmato').length ?? 0;

  const columns: TableColumn<Scheduled>[] = [
    {
      key: 'when',
      header: 'Data e ora',
      width: pixel(150),
      renderCell: r => <Text hasTabularNumbers textWrap="nowrap">{formatDateTime(r.when)}</Text>,
    },
    {
      key: 'periodo',
      header: 'Documento',
      renderCell: r => <Text>{documentTitle(r.doc_type, r.periodo, r.doc_label)}</Text>,
    },
    {
      key: 'count',
      header: 'Destinatari',
      width: pixel(110),
      align: 'end',
      renderCell: r => <Text hasTabularNumbers>{r.count}</Text>,
    },
    {key: 'status', header: 'Stato', width: pixel(140), renderCell: r => <ScheduleStatus row={r} />},
    {
      key: 'message',
      header: 'Esito',
      renderCell: r => (r.message ? <Text color="secondary" maxLines={2}>{r.message}</Text> : null),
    },
    {
      key: 'actions',
      header: '',
      width: pixel(120),
      align: 'end',
      renderCell: r =>
        r.status === 'programmato' ? (
          <Button label="Annulla" size="sm" icon={<Icon icon={XMarkIcon} size="sm" />} onClick={() => setToCancel(r)} />
        ) : null,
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
                  <Heading level={1}>Invii programmati</Heading>
                  <Text color="secondary">
                    {rows
                      ? rows.length
                        ? `${rows.length} ${rows.length === 1 ? 'invio' : 'invii'}${waiting ? ` · ${waiting} in attesa` : ''}`
                        : 'Nessun invio programmato'
                      : 'Caricamento...'}
                  </Text>
                </VStack>
              </StackItem>
              <Button label="Aggiorna" variant="secondary" icon={<Icon icon={ArrowPathIcon} size="sm" />} onClick={reload} />
            </HStack>

            <Banner status="info" title="Come funziona l'invio programmato" description={SCHEDULE_NOTE} />

            {rows && (
              <Table<Scheduled>
                data={rows}
                columns={columns}
                idKey="id"
                density="compact"
                hasHover
                emptyState={
                  <EmptyState
                    icon={<Icon icon={CalendarDaysIcon} size="lg" />}
                    title="Nessun invio programmato"
                    description="Dal passo Invia scegli Programma invio per far partire buste o documenti a un orario preciso."
                    actions={<Button label="Vai a Invio" variant="secondary" onClick={() => navigate('invio')} />}
                    isCompact
                  />
                }
              />
            )}
          </VStack>

          <AlertDialog
            isOpen={!!toCancel}
            onOpenChange={o => !o && setToCancel(null)}
            title="Annullare l'invio programmato?"
            description={
              toCancel
                ? `L'invio del ${formatDateTime(toCancel.when)} (${toCancel.count} destinatari) non partirà. Le buste non vengono inviate e la programmazione viene eliminata.`
                : ''
            }
            actionLabel="Annulla invio"
            cancelLabel="Indietro"
            isActionLoading={isCancelling}
            onAction={cancel}
          />
        </LayoutContent>
      }
    />
  );
}
