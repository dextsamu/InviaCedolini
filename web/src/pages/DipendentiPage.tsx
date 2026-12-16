import {useCallback, useEffect, useMemo, useRef, useState} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {FileInput} from '@astryxdesign/core/FileInput';
import {Icon} from '@astryxdesign/core/Icon';
import {Layout, LayoutContent, LayoutFooter} from '@astryxdesign/core/Layout';
import {RadioList, RadioListItem} from '@astryxdesign/core/RadioList';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {Table, type TableColumn, pixel} from '@astryxdesign/core/Table';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useToast} from '@astryxdesign/core/Toast';
import {
  ArrowUpTrayIcon,
  MagnifyingGlassIcon,
  PlusIcon,
  TrashIcon,
} from '@heroicons/react/24/outline';
import {api, errorMessage, type Employee, type EmployeeRow} from '../api';
import {StatusText} from '../components/status';

type Row = EmployeeRow & {
  key: number;
  isEdited: boolean;
}

type Field = keyof Employee;

export default function DipendentiPage() {
  const showToast = useToast();
  const nextKey = useRef(1);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [isDirty, setIsDirty] = useState(false);
  const [query, setQuery] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [importNotice, setImportNotice] = useState<string | null>(null);

  const [isImportOpen, setIsImportOpen] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importMode, setImportMode] = useState<'merge' | 'replace'>('merge');
  const [isImporting, setIsImporting] = useState(false);

  const fail = useCallback(
    (e: unknown) => showToast({body: errorMessage(e), type: 'error', uniqueID: 'dip-error'}),
    [showToast],
  );

  const adopt = useCallback((list: EmployeeRow[], isEdited: boolean) => {
    setRows(list.map(r => ({...r, key: nextKey.current++, isEdited})));
  }, []);

  useEffect(() => {
    api.getEmployees().then(d => adopt(d.rows, false), fail);
  }, [adopt, fail]);

  // Warn before closing the window with unsaved edits
  useEffect(() => {
    if (!isDirty) return;
    const onUnload = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener('beforeunload', onUnload);
    return () => window.removeEventListener('beforeunload', onUnload);
  }, [isDirty]);

  const visible = useMemo(() => {
    if (!rows) return [];
    const q = query.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(r =>
      [r.CODICEFISCALE, r.EMAIL, r.NOME, r.COGNOME].some(v => v.toLowerCase().includes(q)),
    );
  }, [rows, query]);

  const problemCount = rows?.filter(r => !r.isEdited && r.problems.length > 0).length ?? 0;

  function edit(key: number, field: Field, value: string) {
    setRows(prev => prev && prev.map(r => (r.key === key ? {...r, [field]: value, isEdited: true} : r)));
    setIsDirty(true);
  }

  function addRow() {
    setQuery('');
    setRows(prev => [
      ...(prev ?? []),
      {key: nextKey.current++, CODICEFISCALE: '', EMAIL: '', NOME: '', COGNOME: '', problems: [], isEdited: true},
    ]);
    setIsDirty(true);
  }

  function removeRow(key: number) {
    setRows(prev => prev && prev.filter(r => r.key !== key));
    setIsDirty(true);
  }

  async function save() {
    if (!rows) return;
    setIsSaving(true);
    try {
      const payload = rows
        .map(({CODICEFISCALE, EMAIL, NOME, COGNOME}) => ({
          CODICEFISCALE: CODICEFISCALE.trim().toUpperCase(),
          EMAIL: EMAIL.trim(),
          NOME: NOME.trim(),
          COGNOME: COGNOME.trim(),
        }))
        .filter(r => r.CODICEFISCALE || r.EMAIL || r.NOME || r.COGNOME);
      const res = await api.putEmployees(payload);
      adopt(res.rows, false);
      setIsDirty(false);
      setImportNotice(null);
      const bad = res.rows.filter(r => r.problems.length > 0).length;
      showToast({body: bad ? `Anagrafica salvata: ${bad} righe da controllare.` : 'Anagrafica salvata.'});
    } catch (e) {
      fail(e);
    } finally {
      setIsSaving(false);
    }
  }

  async function runImport() {
    if (!importFile) return;
    setIsImporting(true);
    try {
      const res = await api.importEmployees(importFile, importMode);
      adopt(res.rows, false);
      setIsDirty(true);
      setIsImportOpen(false);
      setImportFile(null);
      setImportNotice(
        `${res.imported} righe lette dal file (${importMode === 'merge' ? 'unite alle esistenti' : 'in sostituzione'}). Controlla e premi Salva per confermare.`,
      );
    } catch (e) {
      fail(e);
    } finally {
      setIsImporting(false);
    }
  }

  async function discard() {
    try {
      const d = await api.getEmployees();
      adopt(d.rows, false);
      setIsDirty(false);
      setImportNotice(null);
    } catch (e) {
      fail(e);
    }
  }

  const cell = (field: Field, label: string, type: 'text' | 'email' = 'text') => (r: Row) => (
    <TextInput
      label={label}
      isLabelHidden
      size="sm"
      type={type}
      value={r[field]}
      onChange={v => edit(r.key, field, v)}
      placeholder={label}
    />
  );

  const columns: TableColumn<Row>[] = [
    {key: 'CODICEFISCALE', header: 'Codice fiscale', width: pixel(200), renderCell: cell('CODICEFISCALE', 'Codice fiscale')},
    {key: 'COGNOME', header: 'Cognome', renderCell: cell('COGNOME', 'Cognome')},
    {key: 'NOME', header: 'Nome', renderCell: cell('NOME', 'Nome')},
    {key: 'EMAIL', header: 'Email', renderCell: cell('EMAIL', 'Email', 'email')},
    {
      key: 'problems',
      header: 'Controllo',
      width: pixel(210),
      renderCell: r =>
        r.isEdited ? (
          <StatusText variant="accent" label="Da salvare" />
        ) : r.problems.length === 0 ? (
          <StatusText variant="success" label="Valido" />
        ) : (
          <HStack gap={1} wrap="wrap">
            {r.problems.map(p => (
              <Badge key={p} variant={p.toLowerCase().includes('mancante') ? 'warning' : 'error'} label={p} />
            ))}
          </HStack>
        ),
    },
    {
      key: 'actions',
      header: '',
      width: pixel(56),
      align: 'end',
      renderCell: r => (
        <Button
          label={`Elimina ${r.NOME} ${r.COGNOME}`.trim()}
          isIconOnly
          variant="ghost"
          size="sm"
          icon={<Icon icon={TrashIcon} size="sm" />}
          tooltip="Elimina riga"
          onClick={() => removeRow(r.key)}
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
                  <HStack gap={2} vAlign="center">
                    <Heading level={1}>Dipendenti</Heading>
                    {isDirty && <Badge variant="warning" label="Modifiche non salvate" />}
                  </HStack>
                  <Text color="secondary">
                    {rows ? `${rows.length} in anagrafica` : 'Caricamento...'}
                    {problemCount > 0 ? ` · ${problemCount} da controllare` : ''}
                  </Text>
                </VStack>
              </StackItem>
              <Button
                label="Importa da Excel/CSV"
                icon={<Icon icon={ArrowUpTrayIcon} size="sm" />}
                onClick={() => setIsImportOpen(true)}
              />
              {isDirty && <Button label="Annulla modifiche" variant="ghost" onClick={discard} />}
              <Button label="Salva" variant="primary" isDisabled={!isDirty} isLoading={isSaving} onClick={save} />
            </HStack>

            {importNotice && (
              <Banner status="info" title="Importazione da confermare" description={importNotice} />
            )}

            <HStack gap={3} vAlign="center" hAlign="between" wrap="wrap">
              <VStack width={320}>
                <TextInput
                  label="Cerca dipendente"
                  isLabelHidden
                  value={query}
                  onChange={setQuery}
                  placeholder="Cerca per nome, codice fiscale o email"
                  startIcon={<Icon icon={MagnifyingGlassIcon} size="sm" />}
                  hasClear
                />
              </VStack>
              <Button label="Aggiungi dipendente" icon={<Icon icon={PlusIcon} size="sm" />} onClick={addRow} />
            </HStack>

            {rows && (
              <Table<Row>
                data={visible}
                columns={columns}
                idKey="key"
                density="compact"
                emptyState={
                  query ? (
                    <EmptyState
                      title="Nessun dipendente trovato"
                      description={`Nessuna riga contiene "${query}".`}
                      actions={<Button label="Azzera ricerca" variant="secondary" onClick={() => setQuery('')} />}
                      isCompact
                    />
                  ) : (
                    <EmptyState
                      title="Anagrafica vuota"
                      description="Importa un file Excel o CSV con le colonne CODICEFISCALE, EMAIL, NOME, COGNOME, oppure aggiungi i dipendenti a mano."
                      actions={<Button label="Importa da Excel/CSV" variant="primary" onClick={() => setIsImportOpen(true)} />}
                      isCompact
                    />
                  )
                }
              />
            )}
          </VStack>
          <Dialog isOpen={isImportOpen} onOpenChange={setIsImportOpen} purpose="form" width={520}>
            <Layout
              header={
                <DialogHeader
                  title="Importa dipendenti"
                  subtitle="File Excel (.xlsx) o CSV con le colonne CODICEFISCALE, EMAIL, NOME, COGNOME"
                  onOpenChange={setIsImportOpen}
                />
              }
              content={
                <LayoutContent>
                  <VStack gap={4}>
                    <FileInput
                      label="File da importare"
                      accept=".xlsx,.xlsm,.xls,.csv,.txt"
                      value={importFile}
                      onChange={f => setImportFile(Array.isArray(f) ? f[0] ?? null : f)}
                      placeholder="Scegli un file"
                    />
                    <RadioList label="Come importare" value={importMode} onChange={v => setImportMode(v as 'merge' | 'replace')}>
                      <RadioListItem
                        value="merge"
                        label="Unisci all'anagrafica"
                        description="Aggiorna i dipendenti esistenti con lo stesso codice fiscale e aggiunge i nuovi."
                      />
                      <RadioListItem
                        value="replace"
                        label="Sostituisci tutto"
                        description="L'anagrafica attuale viene sostituita dal contenuto del file."
                      />
                    </RadioList>
                    <Text type="supporting" color="secondary">
                      Niente viene salvato finché non controlli le righe e premi Salva.
                    </Text>
                  </VStack>
                </LayoutContent>
              }
              footer={
                <LayoutFooter>
                  <HStack gap={2} hAlign="end">
                    <Button label="Annulla" variant="secondary" onClick={() => setIsImportOpen(false)} />
                    <Button
                      label="Importa"
                      variant="primary"
                      isDisabled={!importFile}
                      isLoading={isImporting}
                      onClick={runImport}
                    />
                  </HStack>
                </LayoutFooter>
              }
            />
          </Dialog>
        </LayoutContent>
      }
    />
  );
}
