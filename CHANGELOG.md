# Novità

Tutte le modifiche rilevanti, dalla più recente. Le versioni seguono il [Semantic Versioning](https://semver.org/lang/it/).

## Non ancora rilasciato

- Versione per Linux (x86_64): archivio `.tar.gz` con un solo programma che apre la finestra (Chrome, Chromium, Edge o Brave) e fa anche da riga di comando (`./InviaCedolini --cli`). Invii programmati con i timer di systemd, password nel Portachiavi o in KWallet, aggiornamento automatico.
- Se l'archivio delle password del sistema non è disponibile, le Impostazioni lo spiegano invece di dare un errore generico.

## 2.5.0 — 2026-12-18

- Lettura dei PDF più robusta: codici fiscali scritti lettera per lettera, a gruppi o spezzati su due righe; periodi come `GEN 2026`, `Gen-26`, `Gennaio/2026`, `03.2026`, `MESE 01 ANNO 2026`.
- Un PDF scansionato, o senza codici fiscali, ora spiega perché non sono state trovate buste.
- Riga di comando:
  - avanzamento durante l'invio (`Invio 3/8: Mario Rossi`);
  - Ctrl+C ferma l'invio dopo l'email in corso, e `--continua` invia poi solo le buste mancanti;
  - comando `diagnosi`, che descrive come è scritto un PDF senza dati personali, da allegare a una segnalazione;
  - messaggi di errore in italiano.
- Versione portatile: l'aggiornamento automatico sostituisce anche `InviaCedolini-cli.exe` (e lo aggiunge a chi non l'aveva).
- Un aggiornamento scaricato che non supera il controllo del checksum viene cancellato.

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
