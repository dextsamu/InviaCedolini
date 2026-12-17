# Contribuire

Grazie per l'interesse. Segnalazioni, idee e correzioni sono benvenute.

## Regola principale: niente dati personali

Mai buste paga vere, codici fiscali reali, indirizzi email di persone esistenti o schermate con dati veri, né nelle issue né nel codice. Nei test si usano dati inventati (`example.com`, codici fiscali di fantasia).

## Ambiente di sviluppo

Requisiti, comandi e struttura delle cartelle sono nel [README](README.md#sviluppo). Per provare il programma senza toccare i tuoi dati usa una cartella separata:

```powershell
$env:IBP_DATA_DIR = "$env:TEMP\ibp_devdata"; .\.venv\Scripts\python.exe launcher.py --no-window
```

## Prima di aprire una pull request

- `python -m pytest -q` e `cd web; npm run build` devono passare.
- Ogni nuova funzione o correzione rilevante arriva con i suoi test automatici in `tests/`.
- Aggiungi una riga a `CHANGELOG.md`.
- Testi dell'interfaccia in italiano; componenti Astryx, niente emoji.
- Commit in stile [Conventional Commits](https://www.conventionalcommits.org/) (`fix: ...`, `feat: ...`).
- Una modifica per pull request, con una breve spiegazione del perché.

Contribuendo accetti che il tuo codice sia distribuito con la [licenza MIT](LICENSE).
