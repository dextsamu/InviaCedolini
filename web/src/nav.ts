export type Route = 'invio' | 'dipendenti' | 'impostazioni' | 'storico';

export const ROUTES: readonly Route[] = ['invio', 'dipendenti', 'impostazioni', 'storico'];

export function navigate(route: Route) {
  window.location.hash = `#/${route}`;
}
