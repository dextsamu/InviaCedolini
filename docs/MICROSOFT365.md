# Accesso con Microsoft 365 (OAuth)

Microsoft sta disattivando l'invio SMTP con sola password (Basic Authentication): dalla fine del 2026 è spento di default sui nuovi tenant e la rimozione definitiva sarà annunciata nella seconda metà del 2027 ([annuncio Microsoft](https://techcommunity.microsoft.com/blog/Exchange/updated-exchange-online-smtp-auth-basic-authentication-deprecation-timeline/4489835)). Con l'accesso Microsoft 365 il programma non conserva la password: usa un token rilasciato da Microsoft, salvato in Gestione Credenziali di Windows.

Ogni azienda registra **una volta** la propria app (gratis, circa 10 minuti, serve un amministratore del tenant o un utente autorizzato a registrare app).

## 1. Registra l'app

1. Apri <https://entra.microsoft.com> → **Identità** → **Applicazioni** → **Registrazioni app** → **Nuova registrazione**.
2. Nome: `Invia Buste Paga`. Tipi di account: **Solo account in questa directory organizzativa** (oppure "qualsiasi directory organizzativa" se gestisci più aziende con tenant diversi). Nessun URI di reindirizzamento. **Registra**.
3. Copia l'**ID applicazione (client)** e, se hai scelto "solo questa directory", anche l'**ID della directory (tenant)**.
4. **Autenticazione** → in fondo, **Consenti flussi client pubblici** = **Sì** → Salva.
5. **Autorizzazioni API** → **Aggiungi un'autorizzazione** → **API usate dall'organizzazione** → cerca **Office 365 Exchange Online** → **Autorizzazioni delegate** → spunta **SMTP.Send** → Aggiungi. Se richiesto, **Concedi consenso amministratore**.

## 2. Abilita l'SMTP autenticato sulla casella

Nell'interfaccia di amministrazione di Microsoft 365 → **Utenti** → seleziona la casella mittente → **Posta** → **Gestisci app di posta elettronica** → spunta **SMTP autenticato**.

## 3. Configura il programma

In **Impostazioni → Account email**:

- Server `smtp.office365.com`, porta `587`, sicurezza **STARTTLS**.
- Email mittente: la casella del punto 2.
- Metodo di accesso: **Microsoft 365**, incolla il **Client ID** (e il **Tenant ID** se ce l'hai; altrimenti lascia `organizations`). Salva.
- Premi **Accedi con Microsoft**: compare un codice. Apri la pagina indicata, inserisci il codice e accedi con la casella mittente.
- Premi **Verifica connessione**.

## Problemi comuni

| Messaggio | Soluzione |
|---|---|
| "va attivata l'opzione 'Consenti flussi client pubblici'" | Punto 1.4 |
| "Client ID non valido o app non trovata" | Client ID errato, oppure tenant sbagliato |
| "Autenticazione fallita" dopo l'accesso | SMTP autenticato non abilitato sulla casella (punto 2), oppure l'accesso è stato fatto con un account diverso dal mittente |
| "Accesso Microsoft scaduto o revocato" | Ripeti "Accedi con Microsoft" |
