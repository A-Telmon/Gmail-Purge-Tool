# Gmail Purge Tool

*[Read in English](README.md)*

Piccola app per Windows che fa pulizia nella casella Gmail:

1. **Scansiona** la casella e trova newsletter e notifiche con un link di
   disiscrizione, raggruppate per mittente.
2. Ti fa **disdire** l'iscrizione con un clic (in automatico quando il mittente lo permette).
3. **Sposta nel Cestino** tutte le mail dei mittenti che scegli
   (restano recuperabili per 30 giorni).

Interfaccia in inglese / italiano, tema Auto / Giorno / Notte.

## Scaricare e usare

1. Scarica **`GmailPurgeTool.exe`** dalla pagina [Releases](../../releases) e avvialo.
   Se Windows mostra "PC protetto da Windows": **Ulteriori informazioni → Esegui comunque**
   (l'app non è firmata digitalmente).
2. In **Home** clicca **+ Add account → Sign in with Google** e scegli il tuo account Gmail.
3. Se Google mostra **"Google non ha verificato questa app"**: clicca
   **Avanzate → Vai a Gmail Purge Tool (non sicura)** → **Continua**.
4. Scegli quante mail analizzare e premi **Scan**.
5. Seleziona i mittenti e scegli **Unsubscribe**, **Delete emails** o **Unsubscribe & delete**.

Per l'italiano: **Settings** (ingranaggio) → **Language → Italiano**.
Nelle impostazioni ci sono anche il tema e il filtro di ricerca Gmail, con alcuni filtri
pronti (ultimi 12 mesi, Promozioni, Aggiornamenti/Social, solo non lette).

## Privacy

- L'app gira solo sul tuo PC e parla direttamente con Google: nessun server in mezzo.
- Chiede il permesso `gmail.modify` (leggere le intestazioni, spostare nel Cestino, inviare
  le mail di disiscrizione richieste da alcuni mittenti). Non cancella mai le mail per sempre.
- Gli accessi sono salvati in `%APPDATA%\GmailPurgeTool`. **Disconnetti** nell'app revoca
  l'accesso; puoi farlo anche da https://myaccount.google.com/permissions

## Avviare dal codice sorgente

Serve Python 3.10+ su Windows.

1. Crea un tuo client OAuth Google (gratis):
   - [Google Cloud Console](https://console.cloud.google.com/) → nuovo progetto
   - **API e servizi → Libreria** → abilita **Gmail API**
   - **Google Auth Platform → Branding**: nome app *Gmail Purge Tool*; **Pubblico**: Esterno,
     aggiungi il tuo Gmail tra gli **utenti di test**
   - **Client → Crea client → App desktop** → **Scarica JSON**
2. Salva il file scaricato come **`app_client.json`** in questa cartella
   (formato in `app_client.example.json`). È in `.gitignore`: non caricarlo mai su GitHub.
3. Doppio clic su **`run.bat`**.

L'app cerca `app_client.json` in `%APPDATA%\GmailPurgeTool`, poi accanto al programma,
poi dentro l'`.exe`: puoi quindi usare il tuo client anche con l'`.exe` scaricato.

### Creare l'.exe

Doppio clic su **`build.bat`** → `dist\GmailPurgeTool.exe` (con `app_client.json` incluso).

## Limiti

- Google concede circa 15.000 "unità" al minuto per utente: l'app rallenta da sola
  quando si avvicina al limite.
- Un'app OAuth pubblicata ma non verificata da Google può essere usata al massimo
  da 100 utenti.

## Licenza

[MIT](LICENSE)
