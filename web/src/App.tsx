import {useEffect, useState} from 'react';
import {AppShell} from '@astryxdesign/core/AppShell';
import {SideNav, SideNavHeading, SideNavItem, SideNavSection} from '@astryxdesign/core/SideNav';
import {NavIcon} from '@astryxdesign/core/NavIcon';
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
} from '@heroicons/react/24/outline';
import {errorMessage, loadSession, type Session} from './api';
import InvioPage from './pages/InvioPage';
import DipendentiPage from './pages/DipendentiPage';
import ImpostazioniPage from './pages/ImpostazioniPage';
import StoricoPage from './pages/StoricoPage';
import {ROUTES, type Route} from './nav';

function readHash(): {route: Route; rest: string[]} {
  const parts = window.location.hash.replace(/^#\/?/, '').split('/').filter(Boolean);
  const route = ROUTES.find(r => r === parts[0]) ?? 'invio';
  return {route, rest: parts.slice(1)};
}

const NAV: {route: Route; label: string; icon: typeof PaperAirplaneIcon}[] = [
  {route: 'invio', label: 'Invio', icon: PaperAirplaneIcon},
  {route: 'dipendenti', label: 'Dipendenti', icon: UsersIcon},
  {route: 'storico', label: 'Storico', icon: ClockIcon},
];

export default function App() {
  const [{route, rest}, setLocation] = useState(readHash);
  const [session, setSession] = useState<Session | null>(null);
  const [sessionError, setSessionError] = useState<string | null>(null);

  useEffect(() => {
    const onHash = () => setLocation(readHash());
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  useEffect(() => {
    loadSession().then(setSession, e => setSessionError(errorMessage(e)));
  }, []);

  let page = null;
  if (session) {
    if (route === 'dipendenti') page = <DipendentiPage />;
    else if (route === 'impostazioni') page = <ImpostazioniPage />;
    else if (route === 'storico') page = <StoricoPage />;
    // Invio stays mounted-by-key so a running send keeps its state while the user looks elsewhere
  }

  return (
    <AppShell
      contentPadding={0}
      sideNav={
        <SideNav
          header={
            <SideNavHeading
              heading="Invia Buste Paga"
              subheading={session ? `Versione ${session.version}` : undefined}
              icon={<NavIcon icon={<Icon icon={DocumentDuplicateIcon} size="sm" />} />}
              headingHref="#/invio"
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
