# Invia Buste Paga

Programma per Windows che prende il **PDF unico delle buste paga** prodotto dal consulente o dal gestionale paghe, lo divide per dipendente (riconosce il codice fiscale) e invia a ognuno **solo la propria busta** via email. Gratuito e open source (licenza MIT).

Funziona interamente sul tuo PC: nessun dato viene inviato a servizi esterni, a parte le email che spedisci con il tuo account.

## Funzioni

- **Divisione automatica** del PDF per codice fiscale, compresi i casi di omocodia; il codice fiscale del datore di lavoro (ditte individuali) viene ignorato.
- **Tredicesima, quattordicesima e CU** riconosciute automaticamente (oppure le scegli tu): nome file, oggetto e archivio restano distinti dalla busta del mese.
- **Controllo anomalie** prima dell'invio: pagine senza codice fiscale, email mancanti o non valide, pagine non consecutive. Anteprima di ogni busta.
- **Invio di prova** a te stesso prima dell'invio vero.
- **PDF protetto da password** (opzionale): ogni busta si apre con il codice fiscale del dipendente.
- **Nessun doppio invio**: se qualcosa va storto, "Riprova" invia solo le mail non partite.
- Gmail, Outlook/Office 365, Aruba e qualsiasi SMTP (porte 465 SSL e 587 STARTTLS); una sola connessione per tutto l'invio, con pausa regolabile tra le mail.
- **Anagrafica dipendenti** modificabile, con import da Excel/CSV e controllo di codici fiscali ed email.
- **Storico** degli invii con reinvio della singola busta, **verbale PDF** di ogni invio e **archivio** ordinato per anno/mese.

## Installazione

1. Scarica lo zip dall'ultima [release](../../releases) ed estrailo in una cartella (es. `Documenti\BustePaga`).
2. Avvia `InviaBustePaga.exe`. Windows potrebbe mostrare "Windows ha protetto il PC": clicca *Ulteriori informazioni* → *Esegui comunque* (l'eseguibile non è firmato digitalmente).
3. Vai in **Impostazioni**, inserisci il tuo account email e premi *Verifica connessione*.

Dettagli d'uso: [ISTRUZIONI_USO.txt](ISTRUZIONI_USO.txt).

### Dove finiscono i dati

Tutto resta nella cartella dell'eseguibile: `dipendenti.csv`, `settings.json`, `history.json` e la cartella `output` (buste archiviate e verbali). La password email è salvata in **Gestione Credenziali di Windows**, mai in chiaro su file. Il programma è raggiungibile solo dal PC stesso (`127.0.0.1`).

## Privacy (GDPR)

Le buste paga sono dati personali. Il programma aiuta (controllo anomalie, PDF protetto, invio di prova), ma la responsabilità del trattamento resta del datore di lavoro: verifica gli indirizzi email dei dipendenti, informali dell'invio per email e definisci per quanto tempo conservi lo storico e l'archivio.

## Sviluppo

Requisiti: Python 3.14, Node 24, [uv](https://docs.astral.sh/uv/) (consigliato).

```powershell
uv venv --python 3.14 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
cd web; npm ci; cd ..

# backend (API su http://127.0.0.1:8765), dati di prova in una cartella a parte
$env:IBP_DATA_DIR = "$env:TEMP\ibp_devdata"; .\.venv\Scripts\python.exe launcher.py --no-window
# interfaccia con ricarica automatica
cd web; npm run dev

# test e build dell'eseguibile
.\.venv\Scripts\python.exe -m pytest -q
.\build.ps1
```

Struttura:

| Percorso | Contenuto |
|---|---|
| `launcher.py` | avvio dell'exe: server locale + finestra Edge |
| `server.py` | API HTTP (FastAPI) |
| `modules/` | divisione PDF, invio email, anagrafica, storico, report |
| `web/` | interfaccia React con il design system Astryx |
| `tests/` | test automatici (pytest) |

Una release si pubblica con un tag `vX.Y.Z`: la GitHub Action compila l'exe e lo allega alla release.

## Licenza

[MIT](LICENSE)
