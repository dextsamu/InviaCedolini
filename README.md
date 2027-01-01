<p align="center"><img src="site/img/icon.png" width="80" height="80" alt=""></p>

<h1 align="center">InviaCedolini</h1>

<p align="center">Ogni dipendente riceve solo la sua busta paga.</p>

<p align="center">
  <a href="https://github.com/dextsamu/InviaCedolini/releases/latest"><img src="https://img.shields.io/github/v/release/dextsamu/InviaCedolini?label=versione" alt="Ultima versione"></a>
  <a href="https://github.com/dextsamu/InviaCedolini/releases"><img src="https://img.shields.io/github/downloads/dextsamu/InviaCedolini/total?label=download" alt="Download"></a>
  <a href="https://github.com/dextsamu/InviaCedolini/actions/workflows/ci.yml"><img src="https://github.com/dextsamu/InviaCedolini/actions/workflows/ci.yml/badge.svg" alt="Test"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/dextsamu/InviaCedolini?label=licenza" alt="Licenza MIT"></a>
  <a href="https://scorecard.dev/viewer/?uri=github.com/dextsamu/InviaCedolini"><img src="https://api.scorecard.dev/projects/github.com/dextsamu/InviaCedolini/badge" alt="OpenSSF Scorecard"></a>
  <a href="https://www.bestpractices.dev/projects/18307"><img src="https://www.bestpractices.dev/projects/18307/badge" alt="OpenSSF Best Practices"></a>
</p>

<p align="center">
  <a href="https://github.com/dextsamu/InviaCedolini/releases/latest"><b>Scarica per Windows o Linux</b></a> ·
  <a href="https://dextsamu.github.io/InviaCedolini/">Sito</a> ·
  <a href="ISTRUZIONI_USO.txt">Istruzioni</a>
</p>

Programma per Windows e Linux che prende il **PDF unico delle buste paga** prodotto dal consulente o dal gestionale paghe, lo divide per dipendente (riconosce il codice fiscale) e invia a ognuno **solo il proprio documento** via email. Gratuito e open source (licenza MIT).

Funziona interamente sul tuo PC: nessun dato viene inviato a servizi esterni, a parte le email che spedisci con il tuo account.

<picture>
  <source srcset="site/img/verifica-dark.webp" media="(prefers-color-scheme: dark)">
  <img src="site/img/verifica.webp" width="1280" alt="Schermata di verifica: buste trovate, email associate e anomalie da controllare prima dell'invio">
</picture>

### Guarda come funziona

<img src="site/img/demo.gif" width="800" alt="Animazione: dal PDF unico all'invio delle buste paga, con dati di esempio">

Video completo sul [sito](https://dextsamu.github.io/InviaCedolini/#come-funziona). Tutti i dati sono di esempio.

## Funzioni

- **Divisione automatica** del PDF per codice fiscale, compresi i casi di omocodia; il codice fiscale del datore di lavoro (ditte individuali) viene ignorato.
- **Buste paga, tredicesima, quattordicesima, CU e documenti generici** (lettere, comunicazioni, contratti): riconoscimento automatico o scelta manuale; nome file, oggetto e archivio restano distinti.
- **Più aziende** nella stessa installazione, ognuna con anagrafica, account email, modelli e archivio separati: adatto anche a consulenti del lavoro.
- **Controllo anomalie** prima dell'invio, anteprima di ogni documento e **invio di prova** a te stesso.
- **Email con logo e colori aziendali** (o testo semplice), **firma** da file o importata da Outlook, anteprima del messaggio.
- **PDF protetto da password** (opzionale): ogni documento si apre con il codice fiscale del dipendente.
- **Invio programmato** a data e ora (Utilità di pianificazione di Windows o timer di systemd su Linux: il programma può essere chiuso).
- **Nessun doppio invio**: "Riprova" invia solo le mail non partite; con password errata o server irraggiungibile l'invio si ferma subito.
- Gmail, Aruba, qualsiasi SMTP (465 SSL / 587 STARTTLS) e **Microsoft 365 con accesso sicuro OAuth** ([guida](docs/MICROSOFT365.md)).
- **Anagrafica dipendenti** con import da Excel/CSV e controllo di codici fiscali ed email; chi manca si aggiunge dalla verifica, con **nome e cognome letti dalla busta** (solo se corrispondono al codice fiscale).
- **Email tornate indietro**: legge in sola lettura la posta in arrivo (IMAP) e segna gli invii non consegnati.
- **Storico** con reinvio del singolo documento, **verbale PDF** di ogni invio, **archivio** per anno/mese e **cancellazione automatica** dopo N mesi (GDPR).
- **Aggiornamenti automatici** dalle release di GitHub (con verifica del checksum).
- **Backup delle impostazioni** per cambiare PC e **diagnostica senza dati personali** per le segnalazioni.

## Installazione

Dall'ultima [release](../../releases):

- **Installer** (`InviaCedolini-Setup-…exe`, consigliato): installa per il solo utente corrente, senza diritti di amministratore; i dati stanno in `%APPDATA%\InviaBustePaga`.
- **Portatile** (`InviaCedolini-…zip`): estrai in una cartella e avvia `InviaCedolini.exe`; i dati stanno accanto all'eseguibile.
- **winget** (Gestione pacchetti di Windows): `winget install SamueleCucurnia.InviaCedolini` scarica e avvia lo stesso installer, senza passare dal browser.

Per verificare che un file scaricato sia stato compilato da GitHub Actions a partire da questo repository: `gh attestation verify InviaCedolini-Setup-vX.Y.Z.exe --repo dextsamu/InviaCedolini`.

Windows potrebbe mostrare "Windows ha protetto il PC": clicca *Ulteriori informazioni* → *Esegui comunque* (l'eseguibile non è ancora firmato digitalmente).

**Linux** (x86_64, glibc 2.35 o più recente: Ubuntu 22.04, Debian 12, Fedora 36 e successive): scarica `InviaCedolini-…-linux-x86_64.tar.gz`, estrai e avvia `./InviaCedolini`. La finestra si apre in Chrome, Chromium, Edge o Brave (non snap), altrimenti nel browser predefinito; serve un archivio delle password attivo (GNOME Portachiavi o KWallet). Dettagli in [LEGGIMI-LINUX.txt](installer/LEGGIMI-LINUX.txt).

Poi vai in **Impostazioni**, configura l'account email e premi *Verifica connessione*. Dettagli d'uso: [ISTRUZIONI_USO.txt](ISTRUZIONI_USO.txt).

### Riga di comando

Per script, procedure automatiche e integrazioni c'è `InviaCedolini-cli.exe`, accanto a `InviaCedolini.exe`. Usa le stesse aziende, impostazioni e dipendenti del programma:

```powershell
InviaCedolini-cli.exe analizza buste.pdf --json      # chi riceve cosa, senza inviare
InviaCedolini-cli.exe invia buste.pdf                # simulazione
InviaCedolini-cli.exe invia buste.pdf --conferma     # invio vero
```

Per sicurezza l'invio si blocca se ci sono anomalie, buste senza email o buste dello stesso periodo già inviate (rilanciare per sbaglio lo script non manda doppioni). Ctrl+C ferma l'invio dopo l'email in corso; `--continua` invia poi solo le buste mancanti. Codici di uscita: `0` ok, `1` errore, `2` argomenti errati, `3` bloccato da anomalie, `4` alcune email non inviate. Tutte le opzioni: `InviaCedolini-cli.exe --help`. Su Linux lo stesso programma fa da riga di comando: `./InviaCedolini --cli invia buste.pdf`.

Se le buste di un programma paghe non vengono divise o lette bene, `InviaCedolini-cli.exe diagnosi buste.pdf` descrive come è scritto il PDF senza dati personali (programma che l'ha creato, testo per pagina, codici fiscali trovati, struttura con lettere e numeri nascosti): allegala a una [segnalazione](https://github.com/dextsamu/InviaCedolini/issues/new?template=bug.yml).

### Dove finiscono i dati

Ogni azienda ha una cartella `aziende\<nome>` con `dipendenti.csv`, `settings.json`, `history.json`, il logo e `output` (archivio e verbali). Le password e i token di accesso Microsoft sono in **Gestione Credenziali di Windows** (su Linux nel Portachiavi o in KWallet), mai in chiaro su file. Il programma è raggiungibile solo dal PC stesso (`127.0.0.1`), con controllo dell'host e token di sessione.

## Privacy (GDPR)

Le buste paga sono dati personali. Il programma aiuta (controllo anomalie, PDF protetto, invio di prova, conservazione limitata), ma la responsabilità del trattamento resta del datore di lavoro: verifica gli indirizzi email, informa i dipendenti dell'invio per email e scegli per quanto tempo conservare storico e archivio.

## Sviluppo

Requisiti: Python 3.14, Node 24, [uv](https://docs.astral.sh/uv/) (consigliato), [Inno Setup 6](https://jrsoftware.org/isinfo.php) per l'installer.

```powershell
uv venv --python 3.14 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
cd web; npm ci; cd ..

# backend (API su http://127.0.0.1:8765), dati di prova in una cartella a parte
$env:IBP_DATA_DIR = "$env:TEMP\ibp_devdata"; .\.venv\Scripts\python.exe launcher.py --no-window
# interfaccia con ricarica automatica
cd web; npm run dev

# test, exe, installer, zip e checksum in dist\
.\.venv\Scripts\python.exe -m pytest -q
.\build.ps1
```

Su Linux: `python3.14 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`, poi `./build.sh` (test, interfaccia, binario, selfcheck e archivio `.tar.gz` in `dist/`).

Dipendenze Python: si modificano `requirements.in` e `requirements-dev.in`; i file `.txt` con gli hash si rigenerano con
`uv pip compile --universal --generate-hashes --python-version 3.14 requirements.in -o requirements.txt` (stesso comando per `requirements-dev`).

| Percorso | Contenuto |
|---|---|
| `launcher.py` | avvio: server locale + finestra Edge; `--run-scheduled` per gli invii programmati |
| `server.py` | API HTTP (FastAPI) |
| `modules/` | divisione PDF, invio email, OAuth Microsoft, aziende, storico, programmazione, aggiornamenti |
| `web/` | interfaccia React con il design system Astryx |
| `installer/` | script Inno Setup |
| `tests/` | test automatici (pytest) |

Release: aggiorna `VERSION` in `server.py`, crea il tag `vX.Y.Z` uguale e fai push: la GitHub Action compila exe, installer, zip e archivio Linux e li allega alla release. Gli aggiornamenti automatici leggono le release di `UPDATE_REPO` in `modules/updater.py`. Il sito in `site/` viene pubblicato su GitHub Pages a ogni modifica su `main`.

## Code signing policy

Gli eseguibili delle release sono compilati automaticamente da GitHub Actions a partire da questo repository. Regole, ruoli del team e privacy: [Code signing policy](https://dextsamu.github.io/InviaCedolini/code-signing-policy.html). Gli eseguibili non sono ancora firmati digitalmente: la richiesta di firma gratuita a SignPath Foundation verrà ripresentata quando il progetto sarà più diffuso. Nel frattempo ogni release si verifica con `SHA256SUMS.txt` e con l'attestazione di provenienza (`gh attestation verify`).

## Contribuire e sicurezza

Problemi e idee: [segnalazioni](https://github.com/dextsamu/InviaCedolini/issues/new/choose), senza mai allegare dati personali. Codice: [CONTRIBUTING.md](CONTRIBUTING.md). Vulnerabilità: in privato, vedi [SECURITY.md](SECURITY.md).

## Licenza

[MIT](LICENSE)
