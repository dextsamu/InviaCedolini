import {useCallback, useEffect, useState} from 'react';
import {AppShell} from '@astryxdesign/core/AppShell';
import {SideNav, SideNavHeading, SideNavItem, SideNavSection} from '@astryxdesign/core/SideNav';
import {NavIcon} from '@astryxdesign/core/NavIcon';
import {NavHeadingMenu, NavHeadingMenuItem} from '@astryxdesign/core/NavMenu';
import {useToast} from '@astryxdesign/core/Toast';
import {Icon} from '@astryxdesign/core/Icon';
import {Center} from '@astryxdesign/core/Center';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {Button} from '@astryxdesign/core/Button';
import {Text} from '@astryxdesign/core/Text';
import {
  PaperAirplaneIcon,
  UsersIcon,
  Cog6ToothIcon,
  ClockIcon,
  DocumentDuplicateIcon,
  ExclamationTriangleIcon,
  CalendarDaysIcon,
  BuildingOffice2Icon,
  CheckIcon,
  AdjustmentsHorizontalIcon,
} from '@heroicons/react/24/outline';
import {APP_NAME, api, errorMessage, loadSession, type Company, type Session} from './api';
import InvioPage from './pages/InvioPage';
import DipendentiPage from './pages/DipendentiPage';
import ImpostazioniPage from './pages/ImpostazioniPage';
import StoricoPage from './pages/StoricoPage';
import ProgrammatiPage from './pages/ProgrammatiPage';
import {navigate, ROUTES, type Route} from './nav';

function readHash(): {route: Route; rest: string[]} {
  const parts = window.location.hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  const route = ROUTES.find(r => r === parts[0]) ?? 'invio';
  return {route, rest: parts.slice(1)};
}

const NAV: {route: Route; label: string; icon: typeof PaperAirplaneIcon}[] = [
  {route: 'invio', label: 'Invio', icon: PaperAirplaneIcon},
  {route: 'programmati', label: 'Programmati', icon: CalendarDaysIcon},
  {route: 'dipendenti', label: 'Dipendenti', icon: UsersIcon},
  {route: 'storico', label: 'Storico', icon: ClockIcon},
];

export default function App() {
  const [{route, rest}, setLocation] = useState(readHash);
  const [session, setSession] = useState<Session | null>(null);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const [companies, setCompanies] = useState<Company[]>([]);
  const showToast = useToast();

  useEffect(() => {
    const onHash = () => setLocation(readHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  useEffect(() => {
    loadSession().then(setSession, e => setSessionError(errorMessage(e)));
  }, []);

  const reloadCompanies = useCallback(() => {
    api.getCompanies().then(d => setCompanies(d.rows), () => {});
  }, []);

  useEffect(() => {
    if (session) reloadCompanies();
  }, [session, reloadCompanies]);

  // Every page holds data of the active company: a full reload is the simplest correct refresh.
  async function switchCompany(id: string) {
    try {
      await api.activateCompany(id);
      window.location.reload();
    } catch (e) {
      showToast({body: errorMessage(e), type: 'error', uniqueID: 'company-error'});
    }
  }

  const activeCompany = companies.find(c => c.active) ?? session?.company;

  let page = null;
  if (session) {
    if (route === 'dipendenti') page = <DipendentiPage />;
    else if (route === 'impostazioni')
      page = <ImpostazioniPage section={rest[0]} onCompaniesChange={reloadCompanies} onSwitchCompany={switchCompany} />;
    else if (route === 'storico') page = <StoricoPage />;
    else if (route === 'programmati') page = <ProgrammatiPage />;
    // Invio stays mounted-by-key so a running send keeps its state while the user looks elsewhere
  }

  return (
    <AppShell
      contentPadding={0}
      sideNav={
        <SideNav
          header={
            <SideNavHeading
              heading={activeCompany?.name ?? APP_NAME}
              subheading={session ? `${session.app_name} ${session.version}` : undefined}
              icon={<NavIcon icon={<Icon icon={DocumentDuplicateIcon} size="sm" />} />}
              menu={
                session ? (
                  <NavHeadingMenu minWidth={260}>
                    {companies.map(c => (
                      <NavHeadingMenuItem
                        key={c.id}
                        label={c.name}
                        description={c.active ? 'Azienda attiva' : 'Passa a questa azienda'}
                        icon={c.active ? CheckIcon : BuildingOffice2Icon}
                        onClick={c.active ? undefined : () => switchCompany(c.id)}
                      />
                    ))}
                    <NavHeadingMenuItem
                      label="Gestisci aziende"
                      icon={AdjustmentsHorizontalIcon}
                      onClick={() => navigate('impostazioni', 'aziende')}
                    />
                  </NavHeadingMenu>
                ) : undefined
              }
            />
          }
          footer={
            <SideNavSection title="Configurazione" isHeaderHidden>
              <SideNavItem
                label="Impostazioni"
                icon={Cog6ToothIcon}
                href="#/impostazioni"
                isSelected={route === 'impostazioni'}
              />
            </SideNavSection>
          }>
          <SideNavSection title="Menu" isHeaderHidden>
            {NAV.map(item => (
              <SideNavItem
                key={item.route}
                label={item.label}
                icon={item.icon}
                href={`#/${item.route}`}
                isSelected={route === item.route}
              />
            ))}
          </SideNavSection>
        </SideNav>
      }>
      {sessionError ? (
        <Center height="100%">
          <EmptyState
            icon={<Icon icon={ExclamationTriangleIcon} size="lg" color="warning" />}
            title="Programma non raggiungibile"
            description={sessionError}
            actions={<Button label="Riprova" variant="primary" onClick={() => window.location.reload()} />}
          />
        </Center>
      ) : !session ? (
        <Center height="100%">
          <Text color="secondary">Caricamento...</Text>
        </Center>
      ) : (
        <>
          <InvioPage isActive={route === 'invio'} initialBatchId={route === 'invio' ? rest[0] : undefined} />
          {page}
        </>
      )}
    </AppShell>
  );
}
