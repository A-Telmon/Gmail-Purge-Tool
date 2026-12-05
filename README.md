# Gmail Purge Tool

*[Leggi in italiano](README.it.md)*

A small Windows app that cleans up your Gmail inbox:

1. **Scans** your mailbox and finds newsletters and notifications that have an
   unsubscribe link, grouped by sender.
2. **Unsubscribes** you in one click (automatically when the sender supports it).
3. **Moves to Trash** all the emails from the senders you choose
   (they stay recoverable for 30 days).

English / Italian interface, Auto / Day / Night theme.

## Download and use

1. Download **`GmailPurgeTool.exe`** from the [Releases](../../releases) page and run it.
   If Windows shows "Windows protected your PC": **More info → Run anyway**
   (the app is not code-signed).
2. In **Home** click **+ Add account → Sign in with Google** and choose your Gmail account.
3. If Google shows **"Google hasn't verified this app"**: click
   **Advanced → Go to Gmail Purge Tool (unsafe)** → **Continue**.
4. Choose how many emails to scan and press **Scan**.
5. Select the senders and choose **Unsubscribe**, **Delete emails** or
   **Unsubscribe & delete**.

**Settings** (gear icon): theme, language and the Gmail search filter, with a few
ready-made filters (last 12 months, Promotions, Updates/Social, unread only).

## Privacy

- The app runs only on your PC and talks directly to Google: no servers in between.
- It asks for the `gmail.modify` permission (read headers, move to Trash, send the
  unsubscribe emails some senders require). It never deletes emails permanently.
- Sign-in tokens are stored in `%APPDATA%\GmailPurgeTool`.
  **Sign out** in the app revokes access; you can also do it at
  https://myaccount.google.com/permissions

## Run from source

Requires Python 3.10+ on Windows.

1. Create your own Google OAuth client (free):
   - [Google Cloud Console](https://console.cloud.google.com/) → new project
   - **APIs & Services → Library** → enable **Gmail API**
   - **Google Auth Platform → Branding**: app name *Gmail Purge Tool*; **Audience**: External,
     add your Gmail address as a **test user**
   - **Clients → Create client → Desktop app** → **Download JSON**
2. Save the downloaded file as **`app_client.json`** in this folder
   (see `app_client.example.json` for the format).
   The file is in `.gitignore`: never commit it.
3. Double-click **`run.bat`**.

The app looks for `app_client.json` in `%APPDATA%\GmailPurgeTool`, then next to the
program, then inside the `.exe`: so you can also use your own client with the released `.exe`.

### Build the .exe

Double-click **`build.bat`** → `dist\GmailPurgeTool.exe` (with `app_client.json` bundled).

## Limits

- Google allows ~15,000 "units" per minute per user: the app slows down automatically
  when it gets close.
- An OAuth app that is published but not verified by Google can be used by at most
  100 users.

## License

[MIT](LICENSE)
