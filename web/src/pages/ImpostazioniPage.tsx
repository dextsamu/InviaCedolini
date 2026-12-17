import {useCallback, useEffect, useId, useState} from 'react';
import {AlertDialog} from '@astryxdesign/core/AlertDialog';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Center} from '@astryxdesign/core/Center';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {Divider} from '@astryxdesign/core/Divider';
import {Field} from '@astryxdesign/core/Field';
import {FileInput} from '@astryxdesign/core/FileInput';
import {useClipboard} from '@astryxdesign/core/hooks';
import {Icon} from '@astryxdesign/core/Icon';
import {Layout, LayoutContent, LayoutFooter, LayoutPanel} from '@astryxdesign/core/Layout';
import {Link} from '@astryxdesign/core/Link';
import {List, ListItem} from '@astryxdesign/core/List';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';
import {NumberInput} from '@astryxdesign/core/NumberInput';
import {RadioList, RadioListItem} from '@astryxdesign/core/RadioList';
import {Selector} from '@astryxdesign/core/Selector';
import {Spinner} from '@astryxdesign/core/Spinner';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {Switch} from '@astryxdesign/core/Switch';
import {Tab, TabList} from '@astryxdesign/core/TabList';
import {Table, type TableColumn, pixel} from '@astryxdesign/core/Table';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextArea} from '@astryxdesign/core/TextArea';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Thumbnail} from '@astryxdesign/core/Thumbnail';
import {Token} from '@astryxdesign/core/Token';
import {useToast} from '@astryxdesign/core/Toast';
import {
  ArrowPathIcon,
  ArrowTopRightOnSquareIcon,
  AtSymbolIcon,
  BuildingOffice2Icon,
  ChatBubbleBottomCenterTextIcon,
  ArrowDownTrayIcon,
  CheckIcon,
  ClipboardDocumentIcon,
  LifebuoyIcon,
  PaperAirplaneIcon,
  PencilSquareIcon,
  PlusIcon,
  ShieldCheckIcon,
  SparklesIcon,
  TrashIcon,
} from '@heroicons/react/24/outline';
import {
  api,
  errorMessage,
  fileUrl,
  loadSession,
  settingsDiff,
  type Company,
  type OAuthStart,
  type SecurityMode,
  type Settings,
  type SignatureState,
  type UpdateInfo,
} from '../api';
import {EmailPreview} from '../components/EmailPreview';
import {MultilineText, StatusText} from '../components/status';
import {navigate} from '../nav';

type Section = 'account' | 'messaggio' | 'invio' | 'privacy' | 'aggiornamenti' | 'aziende' | 'assistenza';

const NAV_ITEMS: {id: Section; label: string; icon: typeof AtSymbolIcon}[] = [
  {id: 'account', label: 'Account email', icon: AtSymbolIcon},
  {id: 'messaggio', label: 'Messaggio', icon: ChatBubbleBottomCenterTextIcon},
  {id: 'invio', label: 'Invio', icon: PaperAirplaneIcon},
  {id: 'privacy', label: 'Privacy', icon: ShieldCheckIcon},
  {id: 'aziende', label: 'Aziende', icon: BuildingOffice2Icon},
  {id: 'aggiornamenti', label: 'Aggiornamenti', icon: SparklesIcon},
  {id: 'assistenza', label: 'Backup e assistenza', icon: LifebuoyIcon},
];

const SECURITY_OPTIONS: {value: SecurityMode; label: string; description: string}[] = [
  {value: 'auto', label: 'Automatica', description: 'SSL sulla porta 465, STARTTLS sulle altre'},
  {value: 'ssl', label: 'SSL/TLS', description: 'Di solito porta 465'},
  {value: 'starttls', label: 'STARTTLS', description: 'Di solito porta 587'},
];

const PLACEHOLDERS: {token: string; meaning: string}[] = [
  {token: '{NOME}', meaning: 'nome del dipendente'},
  {token: '{COGNOME}', meaning: 'cognome'},
  {token: '{MESE}', meaning: 'periodo, es. GENNAIO 2025 (per i documenti: il nome del documento)'},
  {token: '{TIPO}', meaning: 'tipo documento, es. Tredicesima (per i documenti: il nome del documento)'},
  {token: '{FILE}', meaning: 'nome del file allegato'},
];

const MS_STEPS = [
  'Apri il portale Microsoft Entra (entra.microsoft.com) con un account amministratore.',
  'Vai in Applicazioni, Registrazioni app, Nuova registrazione. Scegli "Account in qualsiasi directory organizzativa" e conferma.',
  'In Autenticazione imposta "Consenti flussi client pubblici" su Sì e salva.',
  'In Autorizzazioni API scegli Aggiungi un\'autorizzazione, API usate dall\'organizzazione, "Office 365 Exchange Online", Autorizzazioni delegate, SMTP.Send.',
  'Copia l\'ID applicazione (client) dalla pagina Panoramica e incollalo qui sotto.',
];

const isSection = (v: string | undefined): v is Section => NAV_ITEMS.some(n => n.id === v);

export default function ImpostazioniPage({
  section,
  onCompaniesChange,
  onSwitchCompany,
}: {
  section?: string;
  onCompaniesChange: () => void;
  onSwitchCompany: (id: string) => void;
}) {
  const showToast = useToast();
  const active: Section = isSection(section) ? section : 'account';
  const [saved, setSaved] = useState<Settings | null>(null);
  const [form, setForm] = useState<Settings | null>(null);
  const [password, setPassword] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [isTesting, setIsTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ok: boolean; message: string} | null>(null);
  const [dataDir, setDataDir] = useState('');
  const [version, setVersion] = useState('');
  const [templateTab, setTemplateTab] = useState<'buste' | 'documenti'>('buste');
  const [logoVersion, setLogoVersion] = useState(0);
  const [isLogoBusy, setIsLogoBusy] = useState(false);
  const [sig, setSig] = useState<SignatureState | null>(null);
  const [sigVersion, setSigVersion] = useState(0);
  const [isSigBusy, setIsSigBusy] = useState(false);
  const [outlookChoice, setOutlookChoice] = useState<string | null>(null);
  const [retentionResult, setRetentionResult] = useState<{entries: number; files: number} | null>(null);
  const [isRetentionRunning, setIsRetentionRunning] = useState(false);
  const colorId = useId();

  const fail = useCallback(
    (e: unknown) => showToast({body: errorMessage(e), type: 'error', uniqueID: 'imp-error'}),
    [showToast],
  );

  const adopt = useCallback((s: Settings) => {
    setSaved(s);
    setForm(s);
  }, []);

  useEffect(() => {
    api.getSettings().then(adopt, fail);
    api.getSignature().then(setSig, fail);
    loadSession().then(s => {
      setDataDir(s.data_dir);
      setVersion(s.version);
    }, () => {});
  }, [adopt, fail]);

  const isDirty = !!form && !!saved && (Object.keys(settingsDiff(saved, form)).length > 0 || password !== '');

  function set<K extends keyof Settings>(key: K, value: Settings[K]) {
    setForm(f => (f ? {...f, [key]: value} : f));
  }

  async function save() {
    if (!form || !saved) return;
    setIsSaving(true);
    try {
      adopt(await api.putSettings(settingsDiff(saved, form, password || undefined)));
      setPassword('');
      showToast({body: 'Impostazioni salvate.'});
    } catch (e) {
      fail(e);
    } finally {
      setIsSaving(false);
    }
  }

  async function testConnection() {
    setIsTesting(true);
    setTestResult(null);
    try {
      setTestResult(await api.testConnection());
    } catch (e) {
      fail(e);
    } finally {
      setIsTesting(false);
    }
  }

  function preset(server: string, port: number, security: SecurityMode) {
    setForm(f => (f ? {...f, smtp_server: server, smtp_port: port, smtp_security: security} : f));
  }

  // Logo changes are applied at once: they are files, not form fields
  async function uploadLogo(file: File | null) {
    if (!file) return;
    setIsLogoBusy(true);
    try {
      const s = await api.uploadLogo(file);
      setSaved(prev => (prev ? {...prev, has_logo: s.has_logo} : s));
      setForm(prev => (prev ? {...prev, has_logo: s.has_logo} : s));
      setLogoVersion(v => v + 1);
      showToast({body: 'Logo caricato.'});
    } catch (e) {
      fail(e);
    } finally {
      setIsLogoBusy(false);
    }
  }

  async function removeLogo() {
    setIsLogoBusy(true);
    try {
      await api.deleteLogo();
      setSaved(prev => (prev ? {...prev, has_logo: false} : prev));
      setForm(prev => (prev ? {...prev, has_logo: false} : prev));
      setLogoVersion(v => v + 1);
    } catch (e) {
      fail(e);
    } finally {
      setIsLogoBusy(false);
    }
  }

  // Signature changes are applied at once, like the logo
  async function changeSignature(action: () => Promise<SignatureState>, done: string) {
    setIsSigBusy(true);
    try {
      setSig(await action());
      setSigVersion(v => v + 1);
      showToast({body: done});
    } catch (e) {
      fail(e);
    } finally {
      setIsSigBusy(false);
    }
  }

  async function runRetention() {
    setIsRetentionRunning(true);
    try {
      setRetentionResult(await api.runRetention());
    } catch (e) {
      fail(e);
    } finally {
      setIsRetentionRunning(false);
    }
  }

  const saveBar = (
    <HStack gap={2} vAlign="center">
      <Button label="Salva" variant="primary" isDisabled={!isDirty} isLoading={isSaving} onClick={save} />
      {isDirty && saved && (
        <Button
          label="Annulla modifiche"
          variant="ghost"
          onClick={() => {
            setForm(saved);
            setPassword('');
          }}
        />
      )}
    </HStack>
  );

  const navList = (
    <VStack gap={4} paddingBlock={4} paddingInline={3}>
      <HStack gap={2} vAlign="center" paddingInline={4}>
        <Heading level={2} accessibilityLevel={1}>
          Impostazioni
        </Heading>
      </HStack>
      <List density="spacious">
        {NAV_ITEMS.map(item => (
          <ListItem
            key={item.id}
            label={item.label}
            startContent={<Icon icon={item.icon} />}
            isSelected={active === item.id}
            onClick={() => navigate('impostazioni', item.id)}
          />
        ))}
      </List>
    </VStack>
  );

  const isOAuth = form?.smtp_auth === 'oauth_microsoft';
  const isDocTab = templateTab === 'documenti';
  const subjectKey = isDocTab ? 'doc_subject' : 'email_subject';
  const bodyKey = isDocTab ? 'doc_body' : 'email_body';

  return (
    <Layout
      height="fill"
      contentWidth={1200}
      start={
        <LayoutPanel hasDivider padding={0} width={260}>
          {navList}
        </LayoutPanel>
      }
      content={
        <LayoutContent role="main" padding={5}>
          {form && saved && (
            <VStack gap={6} maxWidth={680}>
              <HStack gap={2} vAlign="center">
                <StackItem size="fill">
                  <Heading level={2}>{NAV_ITEMS.find(n => n.id === active)?.label}</Heading>
                </StackItem>
                {isDirty && <Badge variant="warning" label="Modifiche non salvate" />}
              </HStack>

              {active === 'account' && (
                <VStack gap={5}>
                  <Text color="secondary">
                    I documenti partono da questo indirizzo. Password e accessi restano salvati in modo protetto su
                    questo computer.
                  </Text>
                  <RadioList
                    label="Metodo di accesso"
                    value={form.smtp_auth}
                    onChange={v => set('smtp_auth', v as Settings['smtp_auth'])}>
                    <RadioListItem
                      value="password"
                      label="Password"
                      description="Gmail, Aruba, Libero, Outlook con password per le app e la maggior parte dei provider."
                    />
                    <RadioListItem
                      value="oauth_microsoft"
                      label="Microsoft 365"
                      description="Accesso con l'account Microsoft dell'azienda, senza salvare la password."
                    />
                  </RadioList>

                  <HStack gap={3} vAlign="start">
                    <StackItem size="fill">
                      <TextInput
                        label="Server SMTP"
                        value={form.smtp_server}
                        onChange={v => set('smtp_server', v)}
                        placeholder={isOAuth ? 'smtp.office365.com' : 'smtp.gmail.com'}
                        autoComplete="off"
                      />
                    </StackItem>
                    <NumberInput
                      label="Porta"
                      value={form.smtp_port}
                      onChange={v => set('smtp_port', v)}
                      min={1}
                      max={65535}
                      isIntegerOnly
                      width={120}
                    />
                  </HStack>
                  <Selector
                    label="Sicurezza connessione"
                    options={SECURITY_OPTIONS}
                    value={form.smtp_security}
                    onChange={v => v && set('smtp_security', v as SecurityMode)}
                    width={320}
                  />
                  {isOAuth && (form.smtp_server !== 'smtp.office365.com' || form.smtp_port !== 587) && (
                    <Banner
                      status="info"
                      title="Per Microsoft 365 si usa smtp.office365.com, porta 587, STARTTLS"
                      endContent={
                        <Button
                          label="Usa questi valori"
                          size="sm"
                          variant="secondary"
                          onClick={() => preset('smtp.office365.com', 587, 'starttls')}
                        />
                      }
                    />
                  )}
                  <TextInput
                    label="Email mittente"
                    type="email"
                    value={form.sender_email}
                    onChange={v => set('sender_email', v)}
                    placeholder="amministrazione@azienda.it"
                    autoComplete="off"
                  />
                  <TextInput
                    label="Nome mittente"
                    description="Il nome che i dipendenti vedono come mittente."
                    value={form.sender_name}
                    onChange={v => set('sender_name', v)}
                    placeholder="Ufficio paghe"
                    isOptional
                  />
                  {!isOAuth && (
                    <TextInput
                      label="Password"
                      type="password"
                      value={password}
                      onChange={setPassword}
                      placeholder={
                        saved.has_password ? 'Password salvata — lascia vuoto per non cambiarla' : 'Password o password per le app'
                      }
                      autoComplete="new-password"
                    />
                  )}
                  {isOAuth && (
                    <>
                      <TextInput
                        label="ID applicazione (client)"
                        description="Dalla registrazione dell'app in Microsoft Entra (vedi i passaggi sotto)."
                        value={form.ms_client_id}
                        onChange={v => set('ms_client_id', v.trim())}
                        placeholder="00000000-0000-0000-0000-000000000000"
                        autoComplete="off"
                      />
                      <TextInput
                        label="Tenant"
                        description="Lascia organizations, oppure indica il dominio o l'ID della directory dell'azienda."
                        value={form.ms_tenant}
                        onChange={v => set('ms_tenant', v.trim())}
                        placeholder="organizations"
                        autoComplete="off"
                      />
                    </>
                  )}
                  {saveBar}

                  {isOAuth && (
                    <>
                      <Divider />
                      <MicrosoftSignIn
                        saved={saved}
                        isDirty={isDirty}
                        onChanged={() => api.getSettings().then(adopt, fail)}
                        fail={fail}
                      />
                    </>
                  )}

                  <Divider />

                  <VStack gap={3}>
                    <HStack gap={3} vAlign="center">
                      <StackItem size="fill">
                        <VStack gap={0.5}>
                          <Text weight="semibold">Verifica connessione</Text>
                          <Text type="supporting" color="secondary">
                            Prova ad accedere con le impostazioni salvate, senza inviare email.
                          </Text>
                        </VStack>
                      </StackItem>
                      <Button
                        label="Verifica connessione"
                        isLoading={isTesting}
                        isDisabled={isDirty}
                        tooltip={isDirty ? 'Salva prima le modifiche' : undefined}
                        onClick={testConnection}
                      />
                    </HStack>
                    {testResult && (
                      <Banner
                        status={testResult.ok ? 'success' : 'error'}
                        title={testResult.ok ? 'Connessione riuscita' : 'Connessione non riuscita'}
                        description={testResult.message}
                        isDismissable
                        dismissLabel="Chiudi"
                        onDismiss={() => setTestResult(null)}
                      />
                    )}
                  </VStack>

                  {isOAuth ? (
                    <Card variant="muted" padding={4}>
                      <VStack gap={3}>
                        <Text weight="semibold">Registrare l'app in Microsoft Entra (una volta per azienda)</Text>
                        <List density="compact" listStyle="decimal">
                          {MS_STEPS.map(step => (
                            <ListItem key={step} label={<Text>{step}</Text>} />
                          ))}
                        </List>
                        <Text type="supporting" color="secondary">
                          La casella del mittente deve avere attivo "SMTP autenticato": lo abilita l'amministratore di
                          Microsoft 365 (interfaccia di amministrazione, Utenti, Posta, Gestisci app di posta).
                        </Text>
                      </VStack>
                    </Card>
                  ) : (
                    <Card variant="muted" padding={4}>
                      <VStack gap={3}>
                        <Text weight="semibold">Configurazioni comuni</Text>
                        <VStack gap={1}>
                          <Text weight="medium">Gmail</Text>
                          <Text type="supporting" color="secondary">
                            Server smtp.gmail.com, porta 465, SSL. Serve una password per le app: attiva la verifica in
                            due passaggi sull'account Google, poi crea la password in Account Google, Sicurezza,
                            Password per le app, e incollala qui (16 lettere, senza spazi).
                          </Text>
                        </VStack>
                        <VStack gap={1}>
                          <Text weight="medium">Outlook / Microsoft 365</Text>
                          <Text type="supporting" color="secondary">
                            Server smtp.office365.com, porta 587, STARTTLS. Se l'azienda ha disattivato le password
                            per SMTP, scegli Microsoft 365 come metodo di accesso.
                          </Text>
                        </VStack>
                        <HStack gap={2} wrap="wrap">
                          <Button label="Usa Gmail" size="sm" onClick={() => preset('smtp.gmail.com', 465, 'ssl')} />
                          <Button
                            label="Usa Outlook / Microsoft 365"
                            size="sm"
                            onClick={() => preset('smtp.office365.com', 587, 'starttls')}
                          />
                        </HStack>
                      </VStack>
                    </Card>
                  )}
                </VStack>
              )}

              {active === 'messaggio' && (
                <VStack gap={5}>
                  <Text color="secondary">
                    Oggetto e testo dell'email. I segnaposto vengono sostituiti con i dati di ciascun dipendente.
                  </Text>
                  <TabList value={templateTab} onChange={v => setTemplateTab(v as 'buste' | 'documenti')} hasDivider>
                    <Tab value="buste" label="Buste paga" />
                    <Tab value="documenti" label="Documenti generici" />
                  </TabList>
                  {isDocTab && (
                    <Text type="supporting" color="secondary">
                      Usato per i documenti di tipo "Documento generico", es. una comunicazione ferie: {'{TIPO}'} diventa
                      il nome del documento scelto al caricamento.
                    </Text>
                  )}
                  <TextInput label="Oggetto" value={form[subjectKey]} onChange={v => set(subjectKey, v)} />
                  <TextArea label="Testo" value={form[bodyKey]} onChange={v => set(bodyKey, v)} rows={8} />
                  <VStack gap={2}>
                    <Text type="label">Segnaposto disponibili</Text>
                    <Text type="supporting" color="secondary">
                      Fai clic per aggiungerlo in fondo al testo.
                    </Text>
                    <HStack gap={2} wrap="wrap">
                      {PLACEHOLDERS.map(p => (
                        <Token
                          key={p.token}
                          label={p.token}
                          description={p.meaning}
                          onClick={() => set(bodyKey, `${form[bodyKey]}${p.token}`)}
                        />
                      ))}
                    </HStack>
                    <VStack gap={0.5}>
                      {PLACEHOLDERS.map(p => (
                        <Text key={p.token} type="supporting" color="secondary">
                          {p.token}: {p.meaning}
                        </Text>
                      ))}
                    </VStack>
                  </VStack>

                  <Divider />

                  <RadioList
                    label="Aspetto dell'email"
                    value={form.email_style}
                    onChange={v => set('email_style', v as Settings['email_style'])}
                    orientation="horizontal">
                    <RadioListItem value="html" label="Grafica con logo" description="Intestazione colorata con logo e piè di pagina." />
                    <RadioListItem value="text" label="Testo semplice" description="Solo testo, come una email scritta a mano." />
                  </RadioList>

                  {form.email_style === 'html' && (
                    <VStack gap={4}>
                      <VStack gap={2}>
                        <Text type="label">Logo</Text>
                        <HStack gap={3} vAlign="center">
                          {saved.has_logo && (
                            <Thumbnail
                              src={fileUrl('/api/logo', {v: logoVersion})}
                              alt="Logo dell'azienda"
                              label="Logo"
                              isLoading={isLogoBusy}
                              onRemove={removeLogo}
                              showRemoveOn="always"
                            />
                          )}
                          <StackItem size="fill">
                            <FileInput
                              label={saved.has_logo ? 'Sostituisci logo' : 'Carica logo'}
                              isLabelHidden
                              accept="image/png,image/jpeg,.png,.jpg,.jpeg"
                              value={null}
                              onChange={f => uploadLogo(Array.isArray(f) ? f[0] ?? null : f)}
                              placeholder={saved.has_logo ? 'Sostituisci il logo (PNG o JPG)' : 'Scegli il logo (PNG o JPG)'}
                              isDisabled={isLogoBusy}
                            />
                          </StackItem>
                        </HStack>
                        <Text type="supporting" color="secondary">
                          Il logo viene salvato subito e compare in alto nell'email. Meglio un'immagine larga e su sfondo
                          trasparente.
                        </Text>
                      </VStack>
                      <Field
                        label="Colore dell'intestazione"
                        inputID={colorId}
                        description="Il colore principale dell'azienda.">
                        <HStack gap={2} vAlign="center">
                          {/* Native color picker: Astryx has no color input; Field is its wrapper for native controls. */}
                          <input
                            id={colorId}
                            type="color"
                            value={form.brand_color}
                            onChange={e => set('brand_color', e.target.value)}
                          />
                          <Text hasTabularNumbers color="secondary">
                            {form.brand_color.toUpperCase()}
                          </Text>
                        </HStack>
                      </Field>
                    </VStack>
                  )}
                  <TextArea
                    label="Piè di pagina"
                    description="Ad esempio ragione sociale, indirizzo e partita IVA. Compare in fondo a ogni email."
                    value={form.email_footer}
                    onChange={v => set('email_footer', v)}
                    rows={3}
                    isOptional
                  />
                  <VStack gap={2}>
                    <Text type="label">Firma</Text>
                    {sig?.has_signature ? (
                      <HStack gap={2} vAlign="center">
                        <StackItem size="fill">
                          <Text color="secondary">Firma attiva: compare in fondo a ogni email (vedi l'anteprima).</Text>
                        </StackItem>
                        <Button
                          label="Rimuovi firma"
                          variant="secondary"
                          icon={<Icon icon={TrashIcon} />}
                          isDisabled={isSigBusy}
                          onClick={() => changeSignature(api.deleteSignature, 'Firma rimossa.')}
                        />
                      </HStack>
                    ) : (
                      <Text color="secondary">Nessuna firma.</Text>
                    )}
                    <FileInput
                      label={sig?.has_signature ? 'Sostituisci firma' : 'Carica firma'}
                      isLabelHidden
                      accept=".htm,.html,.txt,text/html,text/plain"
                      value={null}
                      onChange={f => {
                        const file = Array.isArray(f) ? f[0] ?? null : f;
                        if (file) changeSignature(() => api.uploadSignature(file), 'Firma caricata.');
                      }}
                      placeholder="Scegli il file della firma (.htm, .html o .txt)"
                      isDisabled={isSigBusy}
                    />
                    {sig && sig.outlook.length > 0 && (
                      <HStack gap={2} vAlign="end">
                        <Selector
                          label="Oppure importala da Outlook"
                          options={sig.outlook.map(n => ({value: n, label: n}))}
                          value={outlookChoice ?? undefined}
                          onChange={v => setOutlookChoice(v)}
                          placeholder="Scegli una firma"
                          width={320}
                        />
                        <Button
                          label="Importa"
                          variant="secondary"
                          isDisabled={!outlookChoice || isSigBusy}
                          onClick={() =>
                            outlookChoice &&
                            changeSignature(() => api.importOutlookSignature(outlookChoice), 'Firma di Outlook importata.')
                          }
                        />
                      </HStack>
                    )}
                    <Text type="supporting" color="secondary">
                      Come nei programmi di posta: le immagini della firma vengono allegate all'email. Script e
                      contenuti attivi vengono rimossi. La firma viene salvata subito.
                    </Text>
                  </VStack>
                  {saveBar}

                  <VStack gap={2}>
                    <HStack gap={2} vAlign="center">
                      <StackItem size="fill">
                        <Heading level={3}>Anteprima</Heading>
                      </StackItem>
                      {isDirty && <Text type="supporting" color="secondary">Salva per aggiornare l'anteprima</Text>}
                    </HStack>
                    <EmailPreview
                      docType={isDocTab ? 'DOCUMENTO' : undefined}
                      refreshKey={`${JSON.stringify(saved)}|${logoVersion}|${sigVersion}`}
                      ratio={4 / 3}
                      caption="Con dati di esempio e le impostazioni salvate."
                    />
                  </VStack>
                </VStack>
              )}

              {active === 'invio' && (
                <VStack gap={5}>
                  <Switch
                    label="Proteggi i PDF con password"
                    description="Il PDF si apre con il codice fiscale del dipendente (in maiuscolo). Nell'email viene aggiunta una nota che lo spiega."
                    value={form.protect_pdf}
                    onChange={v => set('protect_pdf', v)}
                  />
                  <Switch
                    label="Archivia i documenti inviati"
                    description="Dopo l'invio i documenti consegnati vengono spostati nella cartella dell'archivio del periodo, così si possono reinviare dallo Storico."
                    value={form.archive}
                    onChange={v => set('archive', v)}
                  />
                  <NumberInput
                    label="Pausa tra un invio e l'altro"
                    description="Alcuni provider bloccano invii troppo rapidi: 1 secondo va bene quasi sempre."
                    value={form.throttle_seconds}
                    onChange={v => set('throttle_seconds', v)}
                    min={0}
                    max={60}
                    step={0.5}
                    units="secondi"
                    width={200}
                  />
                  {saveBar}
                  {dataDir && (
                    <>
                      <Divider />
                      <VStack gap={0.5}>
                        <Text type="label">Cartella dati</Text>
                        <Text type="supporting" color="secondary">
                          {dataDir}
                        </Text>
                      </VStack>
                    </>
                  )}
                </VStack>
              )}

              {active === 'privacy' && (
                <VStack gap={5}>
                  <Text color="secondary">
                    Per il GDPR i dati dei dipendenti vanno conservati solo per il tempo necessario. Qui scegli dopo
                    quanto eliminare le voci dello storico e i documenti archiviati.
                  </Text>
                  <NumberInput
                    label="Conserva storico e archivio per"
                    description="0 = non eliminare mai."
                    value={form.retention_months}
                    onChange={v => set('retention_months', Math.max(0, Math.round(v)))}
                    min={0}
                    max={240}
                    isIntegerOnly
                    units="mesi"
                    width={220}
                  />
                  <Text type="supporting" color="secondary">
                    {form.retention_months === 0
                      ? 'Attualmente non viene eliminato nulla.'
                      : `A ogni avvio del programma vengono eliminati le voci dello storico e i file archiviati più vecchi di ${form.retention_months} ${form.retention_months === 1 ? 'mese' : 'mesi'}. L'anagrafica dei dipendenti non viene toccata.`}
                  </Text>
                  {saveBar}

                  <Divider />

                  <HStack gap={3} vAlign="center">
                    <StackItem size="fill">
                      <VStack gap={0.5}>
                        <Text weight="semibold">Applica ora</Text>
                        <Text type="supporting" color="secondary">
                          Elimina subito ciò che supera il periodo salvato, senza aspettare il prossimo avvio.
                        </Text>
                      </VStack>
                    </StackItem>
                    <Button
                      label="Applica ora"
                      icon={<Icon icon={TrashIcon} size="sm" />}
                      isLoading={isRetentionRunning}
                      isDisabled={isDirty || saved.retention_months === 0}
                      tooltip={
                        isDirty
                          ? 'Salva prima le modifiche'
                          : saved.retention_months === 0
                            ? 'Imposta prima un numero di mesi'
                            : undefined
                      }
                      onClick={runRetention}
                    />
                  </HStack>
                  {retentionResult && (
                    <Banner
                      status="success"
                      title={
                        retentionResult.entries + retentionResult.files === 0
                          ? 'Niente da eliminare'
                          : `Eliminati ${retentionResult.entries} ${retentionResult.entries === 1 ? 'voce' : 'voci'} dello storico e ${retentionResult.files} ${retentionResult.files === 1 ? 'file' : 'file'} archiviati`
                      }
                      isDismissable
                      dismissLabel="Chiudi"
                      onDismiss={() => setRetentionResult(null)}
                    />
                  )}
                </VStack>
              )}

              {active === 'aziende' && (
                <CompaniesSection
                  dataDir={dataDir}
                  onCompaniesChange={onCompaniesChange}
                  onSwitchCompany={onSwitchCompany}
                  fail={fail}
                />
              )}

              {active === 'aggiornamenti' && <UpdatesSection version={version} fail={fail} />}

              {active === 'assistenza' && (
                <SupportSection
                  fail={fail}
                  onRestored={() => {
                    api.getSettings().then(adopt, fail);
                    api.getSignature().then(setSig, fail);
                    setLogoVersion(v => v + 1);
                    setSigVersion(v => v + 1);
                  }}
                />
              )}
            </VStack>
          )}
        </LayoutContent>
      }
    />
  );
}

// ── Microsoft 365 device-code sign-in ────────────────────────────────────────

function MicrosoftSignIn({
  saved,
  isDirty,
  onChanged,
  fail,
}: {
  saved: Settings;
  isDirty: boolean;
  onChanged: () => void;
  fail: (e: unknown) => void;
}) {
  const showToast = useToast();
  const {copy, isCopied} = useClipboard({announce: 'Codice copiato'});
  const [flow, setFlow] = useState<OAuthStart | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isStarting, setIsStarting] = useState(false);
  const [isDisconnecting, setIsDisconnecting] = useState(false);

  // Poll while the user signs in on the Microsoft page
  useEffect(() => {
    if (!flow) return;
    const id = window.setInterval(() => {
      api.msStatus().then(st => {
        if (st.status === 'connected' || st.connected) {
          setFlow(null);
          showToast({body: 'Account Microsoft collegato.'});
          onChanged();
        } else if (st.status === 'error') {
          setFlow(null);
          setError(st.message || 'Accesso non riuscito.');
        }
      }, () => {});
    }, 2000);
    return () => window.clearInterval(id);
  }, [flow, onChanged, showToast]);

  async function start() {
    setIsStarting(true);
    setError(null);
    try {
      setFlow(await api.msStart());
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setIsStarting(false);
    }
  }

  async function disconnect() {
    setIsDisconnecting(true);
    try {
      await api.msDisconnect();
      onChanged();
    } catch (e) {
      fail(e);
    } finally {
      setIsDisconnecting(false);
    }
  }

  const missing = !saved.sender_email
    ? "Inserisci e salva prima l'email mittente."
    : !saved.ms_client_id
      ? "Inserisci e salva prima l'ID applicazione (client)."
      : isDirty
        ? 'Salva prima le modifiche.'
        : undefined;

  return (
    <VStack gap={3}>
      <HStack gap={3} vAlign="center">
        <StackItem size="fill">
          <VStack gap={0.5}>
            <Text weight="semibold">Accesso Microsoft</Text>
            {saved.ms_connected ? (
              <StatusText variant="success" label={`Collegato come ${saved.sender_email}`} />
            ) : (
              <Text type="supporting" color="secondary">
                {missing ?? `Accedi con l'account ${saved.sender_email} per autorizzare l'invio.`}
              </Text>
            )}
          </VStack>
        </StackItem>
        {saved.ms_connected ? (
          <Button label="Disconnetti" variant="secondary" isLoading={isDisconnecting} onClick={disconnect} />
        ) : (
          !flow && (
            <Button
              label="Accedi con Microsoft"
              variant="primary"
              isLoading={isStarting}
              isDisabled={!!missing}
              tooltip={missing}
              onClick={start}
            />
          )
        )}
      </HStack>

      {flow && (
        <Card padding={5}>
          <VStack gap={4}>
            <Text>
              Apri la pagina di accesso Microsoft, inserisci questo codice e accedi con l'account {saved.sender_email}.
            </Text>
            <HStack gap={3} vAlign="center" wrap="wrap">
              <Text type="display-2" hasTabularNumbers weight="semibold">
                {flow.user_code}
              </Text>
              <Button
                label={isCopied ? 'Copiato' : 'Copia codice'}
                icon={<Icon icon={isCopied ? CheckIcon : ClipboardDocumentIcon} size="sm" />}
                onClick={() => copy(flow.user_code)}
              />
            </HStack>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <Button
                label="Apri pagina di accesso"
                variant="primary"
                icon={<Icon icon={ArrowTopRightOnSquareIcon} size="sm" />}
                onClick={() => window.open(flow.verification_uri, '_blank')}
              />
              <Button label="Annulla" variant="ghost" onClick={() => setFlow(null)} />
              <StackItem size="fill" />
              <Spinner size="sm" aria-label="In attesa dell'accesso" />
              <Text type="supporting" color="secondary">
                In attesa dell'accesso · il codice scade tra {Math.max(1, Math.round(flow.expires_in / 60))} minuti
              </Text>
            </HStack>
          </VStack>
        </Card>
      )}

      {error && (
        <Banner
          status="error"
          title="Accesso Microsoft non riuscito"
          description={error}
          isDismissable
          dismissLabel="Chiudi"
          onDismiss={() => setError(null)}
        />
      )}
    </VStack>
  );
}

// ── Companies ────────────────────────────────────────────────────────────────

function CompaniesSection({
  dataDir,
  onCompaniesChange,
  onSwitchCompany,
  fail,
}: {
  dataDir: string;
  onCompaniesChange: () => void;
  onSwitchCompany: (id: string) => void;
  fail: (e: unknown) => void;
}) {
  const showToast = useToast();
  const [rows, setRows] = useState<Company[] | null>(null);
  const [newName, setNewName] = useState('');
  const [isAdding, setIsAdding] = useState(false);
  const [renaming, setRenaming] = useState<Company | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const [isRenaming, setIsRenaming] = useState(false);
  const [deleting, setDeleting] = useState<Company | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  useEffect(() => {
    api.getCompanies().then(d => setRows(d.rows), fail);
  }, [fail]);

  function adopt(list: Company[]) {
    setRows(list);
    onCompaniesChange();
  }

  async function add() {
    const name = newName.trim();
    if (!name) return;
    setIsAdding(true);
    try {
      const d = await api.createCompany(name);
      adopt(d.rows);
      setNewName('');
      showToast({body: `Azienda "${name}" creata. Usa Attiva per lavorare su di essa.`});
    } catch (e) {
      fail(e);
    } finally {
      setIsAdding(false);
    }
  }

  async function rename() {
    if (!renaming) return;
    setIsRenaming(true);
    try {
      adopt((await api.renameCompany(renaming.id, renameValue.trim())).rows);
      setRenaming(null);
    } catch (e) {
      fail(e);
    } finally {
      setIsRenaming(false);
    }
  }

  async function remove() {
    if (!deleting) return;
    setIsDeleting(true);
    try {
      adopt((await api.deleteCompany(deleting.id)).rows);
      showToast({body: `Azienda "${deleting.name}" eliminata. I dati restano in aziende\\_eliminate.`});
      setDeleting(null);
    } catch (e) {
      fail(e);
    } finally {
      setIsDeleting(false);
    }
  }

  const columns: TableColumn<Company>[] = [
    {key: 'name', header: 'Azienda', renderCell: c => <Text weight={c.active ? 'semibold' : undefined}>{c.name}</Text>},
    {
      key: 'active',
      header: 'Stato',
      width: pixel(120),
      renderCell: c => (c.active ? <StatusText variant="success" label="Attiva" /> : null),
    },
    {
      key: 'actions',
      header: '',
      width: pixel(250),
      align: 'end',
      renderCell: c => (
        <HStack gap={1} hAlign="end">
          {!c.active && <Button label="Attiva" size="sm" onClick={() => onSwitchCompany(c.id)} />}
          <Button
            label="Rinomina"
            size="sm"
            variant="ghost"
            isIconOnly
            icon={<Icon icon={PencilSquareIcon} size="sm" />}
            onClick={() => {
              setRenaming(c);
              setRenameValue(c.name);
            }}
          />
          <Button
            label="Elimina"
            size="sm"
            variant="ghost"
            isIconOnly
            icon={<Icon icon={TrashIcon} size="sm" />}
            isDisabled={c.active}
            tooltip={c.active ? "Non puoi eliminare l'azienda attiva: passa prima a un'altra" : 'Elimina'}
            onClick={() => setDeleting(c)}
          />
        </HStack>
      ),
    },
  ];

  return (
    <VStack gap={5}>
      <Text color="secondary">
        Ogni azienda ha i suoi dipendenti, account email, messaggi, storico e archivio. Lavori sempre su quella attiva:
        la cambi da qui o dal menu in alto a sinistra.
      </Text>
      {rows && <Table<Company> data={rows} columns={columns} idKey="id" density="compact" />}
      <HStack gap={2} vAlign="end">
        <StackItem size="fill">
          <TextInput
            label="Nuova azienda"
            value={newName}
            onChange={setNewName}
            onEnter={add}
            placeholder="Ragione sociale"
          />
        </StackItem>
        <Button
          label="Aggiungi"
          icon={<Icon icon={PlusIcon} size="sm" />}
          isDisabled={!newName.trim()}
          isLoading={isAdding}
          onClick={add}
        />
      </HStack>

      <Dialog isOpen={!!renaming} onOpenChange={o => !o && setRenaming(null)} purpose="form" width={440}>
        {renaming && (
          <Layout
            header={<DialogHeader title="Rinomina azienda" onOpenChange={o => !o && setRenaming(null)} />}
            content={
              <LayoutContent>
                <TextInput label="Nome" value={renameValue} onChange={setRenameValue} onEnter={rename} hasAutoFocus />
              </LayoutContent>
            }
            footer={
              <LayoutFooter>
                <HStack gap={2} hAlign="end">
                  <Button label="Annulla" variant="secondary" onClick={() => setRenaming(null)} />
                  <Button
                    label="Salva"
                    variant="primary"
                    isDisabled={!renameValue.trim() || renameValue.trim() === renaming.name}
                    isLoading={isRenaming}
                    onClick={rename}
                  />
                </HStack>
              </LayoutFooter>
            }
          />
        )}
      </Dialog>

      <AlertDialog
        isOpen={!!deleting}
        onOpenChange={o => !o && setDeleting(null)}
        title={`Eliminare "${deleting?.name ?? ''}"?`}
        description={`L'azienda sparisce dall'elenco, ma i suoi dati (dipendenti, impostazioni, storico e archivio) non vengono distrutti: la cartella viene spostata in aziende\\_eliminate${dataDir ? ` dentro ${dataDir}` : ''} e si può recuperare.`}
        actionLabel="Elimina azienda"
        cancelLabel="Annulla"
        isActionLoading={isDeleting}
        onAction={remove}
      />
    </VStack>
  );
}

// ── Updates ──────────────────────────────────────────────────────────────────

function UpdatesSection({version, fail}: {version: string; fail: (e: unknown) => void}) {
  const [info, setInfo] = useState<UpdateInfo | null>(null);
  const [isChecking, setIsChecking] = useState(false);
  const [isApplying, setIsApplying] = useState(false);
  const [applyMessage, setApplyMessage] = useState<string | null>(null);

  const check = useCallback(() => {
    setIsChecking(true);
    api
      .checkUpdate()
      .then(setInfo, fail)
      .finally(() => setIsChecking(false));
  }, [fail]);

  useEffect(check, [check]);

  async function apply() {
    setIsApplying(true);
    try {
      const res = await api.applyUpdate();
      setApplyMessage(res.message);
    } catch (e) {
      fail(e);
      setIsApplying(false);
    }
  }

  return (
    <VStack gap={5}>
      <MetadataList orientation="vertical">
        <MetadataListItem label="Versione installata">{info?.current ?? version}</MetadataListItem>
        {info?.enabled && info.latest && <MetadataListItem label="Ultima versione">{info.latest}</MetadataListItem>}
      </MetadataList>
      <HStack gap={3} vAlign="center">
        <Button
          label="Controlla aggiornamenti"
          icon={<Icon icon={ArrowPathIcon} size="sm" />}
          isLoading={isChecking}
          onClick={check}
        />
        {info && !info.enabled && (
          <Text type="supporting" color="secondary">
            Aggiornamenti automatici non ancora attivi.
          </Text>
        )}
        {info?.enabled && !info.available && !info.error && !isChecking && (
          <StatusText variant="success" label="Il programma è aggiornato" />
        )}
      </HStack>
      {info?.error && <Banner status="warning" title="Controllo non riuscito" description={info.error} />}
      {info?.enabled && info.available && (
        <Card padding={4}>
          <VStack gap={3}>
            <HStack gap={2} vAlign="center">
              <StackItem size="fill">
                <Text weight="semibold">È disponibile la versione {info.latest}</Text>
              </StackItem>
              {info.page && (
                <Link href={info.page} target="_blank">
                  Dettagli
                </Link>
              )}
            </HStack>
            {info.notes && (
              <VStack gap={0}>
                <MultilineText text={info.notes} color="secondary" />
              </VStack>
            )}
            <HStack gap={2} vAlign="center">
              <Button label="Aggiorna ora" variant="primary" isLoading={isApplying} onClick={apply} />
              <Text type="supporting" color="secondary">
                Il programma si chiude e si riapre da solo. Non aggiornare durante un invio.
              </Text>
            </HStack>
          </VStack>
        </Card>
      )}

      <Dialog isOpen={!!applyMessage} onOpenChange={() => {}} purpose="required" width={440}>
        <Center>
          <VStack gap={4} padding={6} hAlign="center">
            <Spinner size="xl" aria-label="Aggiornamento in corso" />
            <Heading level={3}>Aggiornamento in corso…</Heading>
            <Text color="secondary" justify="center">
              {applyMessage ?? ''} Puoi chiudere questa finestra se non si chiude da sola.
            </Text>
          </VStack>
        </Center>
      </Dialog>
    </VStack>
  );
}

function SupportSection({fail, onRestored}: {fail: (e: unknown) => void; onRestored: () => void}) {
  const showToast = useToast();
  const {copy} = useClipboard({announce: 'Diagnostica copiata'});
  const [isCopying, setIsCopying] = useState(false);
  const [backup, setBackup] = useState<File | null>(null);
  const [isImporting, setIsImporting] = useState(false);
  const [isConfirming, setIsConfirming] = useState(false);

  async function copyDiagnostics() {
    setIsCopying(true);
    try {
      copy((await api.getDiagnostics()).text);
      showToast({body: 'Diagnostica copiata: incollala nella segnalazione.'});
    } catch (e) {
      fail(e);
    } finally {
      setIsCopying(false);
    }
  }

  async function importBackup() {
    if (!backup) return;
    setIsImporting(true);
    try {
      const {restored} = await api.importBackup(backup);
      setBackup(null);
      setIsConfirming(false);
      onRestored();
      showToast({body: `Ripristinati: ${restored.join(', ') || 'niente'}.`});
    } catch (e) {
      fail(e);
    } finally {
      setIsImporting(false);
    }
  }

  return (
    <VStack gap={6}>
      <VStack gap={3}>
        <Heading level={3}>Copia delle impostazioni</Heading>
        <Text color="secondary">
          Salva in un file impostazioni, anagrafica dipendenti, logo e firma dell'azienda attiva, per spostarli su un
          altro computer. Password, storico e buste archiviate non sono inclusi: dopo il ripristino reinserisci la
          password e premi Verifica connessione.
        </Text>
        <HStack gap={2}>
          <Button
            label="Esporta impostazioni"
            icon={<Icon icon={ArrowDownTrayIcon} size="sm" />}
            onClick={() => window.open(fileUrl('/api/backup'), '_blank')}
          />
        </HStack>
        <FileInput
          label="Ripristina da file"
          description="Sostituisce impostazioni, dipendenti, logo e firma dell'azienda attiva con quelli del file."
          accept=".zip,application/zip"
          value={backup}
          onChange={f => setBackup(Array.isArray(f) ? f[0] ?? null : f)}
          placeholder="Scegli il file esportato"
        />
        {backup && (
          <HStack gap={2}>
            <Button label="Ripristina" variant="primary" onClick={() => setIsConfirming(true)} />
          </HStack>
        )}
      </VStack>

      <Divider />

      <VStack gap={3}>
        <Heading level={3}>Diagnostica</Heading>
        <Text color="secondary">
          Se qualcosa non funziona, copia la diagnostica e incollala nella segnalazione. Contiene versione, impostazioni
          tecniche e le ultime righe del log, senza indirizzi email, codici fiscali o nomi dei file.
        </Text>
        <HStack gap={3} vAlign="center" wrap="wrap">
          <Button
            label="Copia diagnostica"
            icon={<Icon icon={ClipboardDocumentIcon} size="sm" />}
            isLoading={isCopying}
            onClick={copyDiagnostics}
          />
          <Link href="https://github.com/dextsamu/InviaCedolini/issues/new/choose" target="_blank">
            Apri una segnalazione
          </Link>
        </HStack>
      </VStack>

      <AlertDialog
        isOpen={isConfirming}
        onOpenChange={setIsConfirming}
        title="Ripristinare le impostazioni?"
        description="Impostazioni, anagrafica dipendenti, logo e firma dell'azienda attiva vengono sostituiti con quelli del file. Storico e archivio non vengono toccati."
        actionLabel="Ripristina"
        cancelLabel="Annulla"
        isActionLoading={isImporting}
        onAction={importBackup}
      />
    </VStack>
  );
}
