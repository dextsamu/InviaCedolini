# Novità

Tutte le modifiche rilevanti, dalla più recente. Le versioni seguono il [Semantic Versioning](https://semver.org/lang/it/).

## Non ancora rilasciato

- Riga di comando: durante l'invio mostra l'avanzamento (`Invio 3/8: Mario Rossi`) su stderr; l'output JSON resta pulito.
- Versione portatile: l'aggiornamento automatico sostituisce anche `InviaCedolini-cli.exe` (e lo aggiunge a chi non l'aveva).

## 2.4.0 — 2026-12-17

- Riga di comando `InviaCedolini-cli.exe` (`aziende`, `analizza`, `invia`): simulazione predefinita, invio solo con `--conferma`, blocco in caso di anomalie o di buste già inviate, output JSON e codici di uscita per gli script.

## 2.3.0 — 2026-12-17

- Nomi letti dalla busta: se un dipendente non è in elenco, nome e cognome vengono presi dal cedolino (solo se coincidono con il codice fiscale).
- "Aggiungi email" direttamente dalla verifica, senza passare dalla pagina Dipendenti.
- Controllo delle email tornate indietro (IMAP): lo storico segna gli indirizzi rifiutati.
- Backup e ripristino delle impostazioni, copia delle informazioni di diagnostica (senza dati personali).
- Release con attestazione di provenienza (`gh attestation verify`), azioni CI bloccate per SHA, OpenSSF Scorecard.

## 2.2.1 — 2026-12-17

- Tema nei colori del marchio, logo nella barra laterale.

## 2.2.0 — 2026-12-17

- Prima release pubblica come InviaCedolini: più aziende, invio programmato, firma da Outlook, verbale PDF, aggiornamenti automatici, installer e versione portatile.
