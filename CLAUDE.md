# InvioBustePaga — note per Claude

App desktop Windows e Linux: divide il PDF cumulativo delle buste paga per codice fiscale e invia a ogni dipendente la sua busta via email. Exe unico (PyInstaller) = server FastAPI locale + UI React/Astryx in Edge `--app`. Setup, comandi base e mappa cartelle: vedi `README.md`.

## Stato e decisioni (aggiorna quando cambiano)
- Versione in `server.py` (`VERSION`). Ramo principale `main`.
- Nome visibile **InviaCedolini** (`modules/branding.py`, `web/src/api.ts` `APP_NAME`, `build.ps1`, installer, workflow). I nomi interni restano `InviaBustePaga` per compatibilità dati: cartella `%APPDATA%\InviaBustePaga`, profilo Edge, servizio keyring, cartella attività pianificate, `InviaBustePaga.log`. Non rinominarli.
- Repository previsto `dextsamu/InviaCedolini` (già in `UPDATE_REPO`), licenza MIT a nome Samuele Cucurnia. **Creazione e push solo con OK esplicito dell'utente.**
- Sito: `site/` (statico, niente tracker) pubblicato da `.github/workflows/pages.yml` su `https://dextsamu.github.io/InviaCedolini/`. Screenshot solo con dati finti.
- Firma exe: SignPath Foundation ha rifiutato il 2026-12-17 (reputazione pubblica insufficiente); ripresentare quando ci sono più stelle, download, articoli. `site/code-signing-policy.html` resta la policy richiesta. Intanto: attestazione di provenienza nelle release, distribuzione anche via winget.
- Esclusi per scelta dell'utente: PEC, certificati di firma a pagamento.
- Tredicesima verificata con dati reali (2026-12-17). Da verificare: invio M365 OAuth.

## Dati reali: non toccare
- L'utente usa l'exe portabile **dalla cartella del repo**: `aziende/`, `aziende.json`, `InviaBustePaga.log` qui sono dati veri (in `.gitignore`). Mai cancellarli, spostarli o leggerli senza motivo.
- L'app dell'utente può essere aperta sulla porta 8765: **mai** fermare processi `InviaCedolini.exe` o `InviaBustePaga.exe` non lanciati da te, mai chiudere finestre Edge che non hai aperto tu (identifica la finestra solo dal PID del processo che hai lanciato).
- Keyring di Windows reale: se un test scrive credenziali (es. `prova@example.com`), cancellale a fine prova.
- Mai dati personali veri in test, fixture o commit.

## Sviluppo e test
- Python: sempre `.venv\Scripts\python.exe` (3.14, creato con uv). Node 24 in `web/`.
- Dipendenze Python: sorgenti `requirements*.in`, i `.txt` sono generati con hash (`uv pip compile --universal --generate-hashes --python-version 3.14`, vedi README). Non modificare i `.txt` a mano.
- Test: `.venv\Scripts\python.exe -m pytest -q` (tutti devono passare). UI: `cd web; npm run build` (tsc + vite, zero errori).
- Backend di prova isolato: `IBP_PORT=8799` + `IBP_DATA_DIR=<cartella temp>` + `launcher.py --no-window`. `APPDATA=<temp>` per simulare le firme di Outlook.
- Verifica visiva: playwright-core con Edge installato (`channel: 'msedge'`), script in `%TEMP%\ibp_e2e\`. Controlla light e dark.
- Build completa: `.\build.ps1` in background (~2-3 min): test → UI → PyInstaller `--windowed` → selfcheck (scrive nel log, non in console) → installer Inno Setup → zip → `SHA256SUMS.txt` in `dist\`. Dopo la build, se l'utente non ha l'app aperta, copia `dist\InviaCedolini.exe` nella root.
- `--selfcheck`: aggiungi lì ogni nuovo modulo importato dinamicamente.
- Linux: `build.sh` (stessi passi, binario unico console, `.tar.gz` in `dist/`), CI `test-linux` su ubuntu-22.04 (glibc minima). Prove locali nella WSL `Ubuntu` (niente sudo, niente gnome-keyring): copia solo i file tracciati in `~/ibp`, mai i dati reali. Script WSL lanciati da PowerShell (`wsl -d Ubuntu -- bash <file>`), non da Git Bash.

## Architettura essenziale
- `launcher.py`: avvio, log su file (exe senza console), Edge con profilo dedicato (su Linux Chrome/Chromium/Edge/Brave non snap, finestra seguita via `SingletonLock`); si chiude quando la finestra si chiude, mai durante un invio. `--run-scheduled` per l'Utilità di pianificazione o il timer systemd utente (`modules/scheduler.py`).
- CLI: `modules/cli.py` (lanciata da `launcher.py --cli`) + `cli_stub.py` → `InviaCedolini-cli.exe` console (solo stdlib) che esegue l'exe principale con pipe e ne inoltra output e codice di uscita. Su Linux niente stub: `./InviaCedolini --cli`, Ctrl+C via SIGINT. Regole: simulazione senza `--conferma`, anomalie bloccano, `Service` e cartella di lavoro propri.
- `server.py`: API con controllo Host + token per sessione (`X-App-Token` o `?t=`). Nessun CORS.
- `modules/service.py`: analisi PDF, composizione email, invio in thread, archivio, storico. `modules/companies.py`: più aziende in `aziende/<id>/`, migrazione dei dati vecchi.
- `modules/mailer.py`: una connessione SMTP per lotto; `describe_error` → (messaggio italiano, fatale). Un errore fatale ferma il lotto (evita blocco account).
- `modules/signature.py`: firma da file/Outlook, HTML ripulito con allowlist, immagini inline `cid:`.
- Password e token solo nel Gestore credenziali (keyring), mai restituiti al client.
- UI: solo componenti Astryx (`@astryxdesign/*`, versione bloccata) + `@heroicons/react`; testi in italiano; niente emoji.

## Insidie note
- Patch Python dentro heredoc bash: `\a`, `\b`, `\n`, `\x01` vengono interpretati e corrompono i file. Per stringhe con backslash usa Edit o `chr(92)`.
- File scritti da Python su Windows: usa `newline="\n"`. Eccezione: `ISTRUZIONI_USO.txt` resta CRLF.
- PowerShell 5.1: gli avvisi di npm su stderr non sono errori, controlla `$LASTEXITCODE`.
- Gmail con password per le app revocata può chiudere la connessione invece di rispondere 535: in `mailer.connect` diventa errore di autenticazione.

## Git
- Conventional Commits in inglese; mai commit né push diretti su `main`.
- Ogni modifica passa da pull request (scelta 2026-12-18, per CodeQL e revisione): ramo → push → `gh pr create` → CI e CodeQL verdi → approvazione dell'altro collaboratore (`samudext`) → merge. Non approvare né unire al posto suo.
- Release: la modifica di versione passa da PR; il tag `vX.Y.Z` si crea su `main` dopo il merge.
- Non committare exe, `dist/`, `build/`, log, dati utente.
