# Sicurezza

InviaCedolini tratta buste paga, quindi dati personali: le segnalazioni di sicurezza sono benvenute e hanno la precedenza.

## Come segnalare

Usa la [segnalazione privata di GitHub](https://github.com/dextsamu/InviaCedolini/security/advisories/new). **Non aprire una issue pubblica** per una vulnerabilità e non allegare dati personali reali.

Indica la versione, i passi per riprodurre il problema e l'impatto che ti aspetti. Riceverai una risposta entro 7 giorni; la correzione esce in una nuova release, con il tuo nome nelle note se lo desideri.

## Versioni supportate

Solo l'ultima release riceve correzioni. Il programma si aggiorna da solo (Impostazioni → Aggiornamenti).

## Ambito

- Server locale: ascolta solo su `127.0.0.1`, con controllo dell'host e token di sessione.
- Credenziali: password e token Microsoft stanno in Gestione credenziali di Windows.
- Firma email: l'HTML importato viene ripulito con una lista di tag e attributi consentiti.
- Aggiornamenti: scaricati dalle release di questo repository e verificati con `SHA256SUMS.txt`.
