import {useCallback, useEffect, useState} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Divider} from '@astryxdesign/core/Divider';
import {Icon} from '@astryxdesign/core/Icon';
import {Layout, LayoutContent, LayoutPanel} from '@astryxdesign/core/Layout';
import {List, ListItem} from '@astryxdesign/core/List';
import {NumberInput} from '@astryxdesign/core/NumberInput';
import {Selector} from '@astryxdesign/core/Selector';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Stack';
import {Switch} from '@astryxdesign/core/Switch';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextArea} from '@astryxdesign/core/TextArea';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Token} from '@astryxdesign/core/Token';
import {useToast} from '@astryxdesign/core/Toast';
import {AtSymbolIcon, ChatBubbleBottomCenterTextIcon, PaperAirplaneIcon} from '@heroicons/react/24/outline';
import {api, errorMessage, loadSession, settingsPayload, type SecurityMode, type Settings} from '../api';

type Section = 'account' | 'messaggio' | 'invio';

const NAV_ITEMS: {id: Section; label: string; icon: typeof AtSymbolIcon}[] = [
  {id: 'account', label: 'Account email', icon: AtSymbolIcon},
  {id: 'messaggio', label: 'Messaggio', icon: ChatBubbleBottomCenterTextIcon},
  {id: 'invio', label: 'Invio', icon: PaperAirplaneIcon},
];

const SECURITY_OPTIONS: {value: SecurityMode; label: string; description: string}[] = [
  {value: 'auto', label: 'Automatica', description: 'SSL sulla porta 465, STARTTLS sulle altre'},
  {value: 'ssl', label: 'SSL/TLS', description: 'Di solito porta 465'},
  {value: 'starttls', label: 'STARTTLS', description: 'Di solito porta 587'},
];

const PLACEHOLDERS: {token: string; meaning: string}[] = [
  {token: '{NOME}', meaning: 'nome del dipendente'},
  {token: '{COGNOME}', meaning: 'cognome'},
  {token: '{MESE}', meaning: 'periodo, es. GENNAIO 2025'},
  {token: '{TIPO}', meaning: 'tipo documento'},
  {token: '{FILE}', meaning: 'nome del file allegato'},
];

export default function ImpostazioniPage() {
  const showToast = useToast();
  const [active, setActive] = useState<Section>('account');
  const [saved, setSaved] = useState<Settings | null>(null);
  const [form, setForm] = useState<Settings | null>(null);
  const [password, setPassword] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [isTesting, setIsTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ok: boolean; message: string} | null>(null);
  const [dataDir, setDataDir] = useState('');

  const fail = useCallback(
    (e: unknown) => showToast({body: errorMessage(e), type: 'error', uniqueID: 'imp-error'}),
    [showToast],
  );

  useEffect(() => {
    api.getSettings().then(s => {
      setSaved(s);
      setForm(s);
    }, fail);
    loadSession().then(s => setDataDir(s.data_dir), () => {});
  }, [fail]);

  const isDirty = !!form && !!saved && (JSON.stringify(form) !== JSON.stringify(saved) || password !== '');

  function set<K extends keyof Settings>(key: K, value: Settings[K]) {
    setForm(f => (f ? {...f, [key]: value} : f));
  }

  async function save() {
    if (!form) return;
    setIsSaving(true);
    try {
      const s = await api.putSettings(settingsPayload(form, password || undefined));
      setSaved(s);
      setForm(s);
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
            onClick={() => setActive(item.id)}
          />
        ))}
      </List>
    </VStack>
  );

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
          {form && (
            <VStack gap={6} maxWidth={640}>
              <HStack gap={2} vAlign="center">
                <StackItem size="fill">
                  <Heading level={2}>{NAV_ITEMS.find(n => n.id === active)?.label}</Heading>
                </StackItem>
                {isDirty && <Badge variant="warning" label="Modifiche non salvate" />}
              </HStack>

              {active === 'account' && (
                <VStack gap={5}>
                  <Text color="secondary">
                    Le buste partono da questo indirizzo. La password resta salvata in modo protetto su questo computer.
                  </Text>
                  <HStack gap={3} vAlign="start">
                    <StackItem size="fill">
                      <TextInput
                        label="Server SMTP"
                        value={form.smtp_server}
                        onChange={v => set('smtp_server', v)}
                        placeholder="smtp.gmail.com"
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
                  <TextInput
                    label="Password"
                    type="password"
                    value={password}
                    onChange={setPassword}
                    placeholder={
                      saved?.has_password ? 'Password salvata — lascia vuoto per non cambiarla' : 'Password o password per le app'
                    }
                    autoComplete="new-password"
                  />
                  {saveBar}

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

                  <Card variant="muted" padding={4}>
                    <VStack gap={3}>
                      <Text weight="semibold">Configurazioni comuni</Text>
                      <VStack gap={1}>
                        <Text weight="medium">Gmail</Text>
                        <Text type="supporting" color="secondary">
                          Server smtp.gmail.com, porta 465, SSL. Serve una password per le app: attiva la verifica in
                          due passaggi sull'account Google, poi crea la password in Account Google, Sicurezza, Password
                          per le app, e incollala qui (16 lettere, senza spazi).
                        </Text>
                      </VStack>
                      <VStack gap={1}>
                        <Text weight="medium">Outlook / Microsoft 365</Text>
                        <Text type="supporting" color="secondary">
                          Server smtp.office365.com, porta 587, STARTTLS. L'invio SMTP autenticato deve essere abilitato
                          per la casella dall'amministratore di Microsoft 365.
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
                </VStack>
              )}

              {active === 'messaggio' && (
                <VStack gap={5}>
                  <Text color="secondary">
                    Oggetto e testo dell'email. I segnaposto vengono sostituiti con i dati di ciascun dipendente.
                  </Text>
                  <TextInput label="Oggetto" value={form.email_subject} onChange={v => set('email_subject', v)} />
                  <TextArea label="Testo" value={form.email_body} onChange={v => set('email_body', v)} rows={9} />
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
                          onClick={() => set('email_body', `${form.email_body}${p.token}`)}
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
                  {saveBar}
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
                    label="Archivia le buste inviate"
                    description="Dopo l'invio le buste consegnate vengono spostate nella cartella dell'archivio del periodo, così si possono reinviare dallo Storico."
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
            </VStack>
          )}
        </LayoutContent>
      }
    />
  );
}
