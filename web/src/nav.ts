export type Route = 'invio' | 'programmati' | 'dipendenti' | 'impostazioni' | 'storico';

export const ROUTES: readonly Route[] = ['invio', 'programmati', 'dipendenti', 'impostazioni', 'storico'];

export function navigate(route: Route, ...rest: string[]) {
  window.location.hash = `#/${[route, ...rest].join('/')}`;
}
