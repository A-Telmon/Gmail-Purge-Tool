"""
Gmail Purge Tool
----------------
Scansiona la casella Gmail, trova newsletter e notifiche con link di
disiscrizione (header List-Unsubscribe), permette di disdirle con un clic e
di spostare nel Cestino tutte le mail di quei mittenti.

Le mail vengono spostate nel CESTINO (recuperabili per 30 giorni),
non cancellate definitivamente.
"""

import base64
import functools
import hashlib
import json
import math
import os
import queue
import re
import shutil
import sys
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request
import webbrowser
from email.mime.text import MIMEText
from email.utils import parseaddr

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont, ImageTk
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

APP_NAME = "Gmail Purge Tool"
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
# File dell'app (incluso anche nell'.exe) con l'ID client OAuth del progetto
RESOURCE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False)
                                          else __file__))
# Dati di chi usa il programma: %APPDATA%\GmailPurgeTool
_APPDATA = os.environ.get("APPDATA", os.path.expanduser("~"))
DATA_DIR = os.path.join(_APPDATA, "GmailPurgeTool")
_OLD_DATA_DIR = os.path.join(_APPDATA, "GmailDisiscrizioni")   # nome precedente
if os.path.isdir(_OLD_DATA_DIR) and not os.path.exists(DATA_DIR):
    try:
        shutil.move(_OLD_DATA_DIR, DATA_DIR)   # mantiene gli accessi già fatti
    except OSError:
        pass
def client_file():
    """ID client OAuth da usare. Un app_client.json personale (in %APPDATA%\\GmailPurgeTool
    o accanto al programma) ha la precedenza su quello incluso nell'.exe."""
    for folder in (DATA_DIR, APP_DIR, RESOURCE_DIR):
        path = os.path.join(folder, "app_client.json")
        if os.path.exists(path):
            return path
    return None


ACCOUNTS_FILE = os.path.join(DATA_DIR, "accounts.json")   # ordine di inserimento
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
BATCH_SIZE = 50
DEFAULT_MAX_MAILS = 2000
TOKEN_RE = re.compile(r"token_(.+@.+)\.json")


# -------------------------------------------------------------- Lingue ---

LANG = "en"
STRINGS = {  # chiave: (inglese, italiano)
    "m_one_click": ("Automatic (1 click)", "Automatica (1 clic)"),
    "m_email": ("Automatic (email)", "Automatica (email)"),
    "m_browser": ("Opens browser", "Apre il browser"),
    "r_one_click": ("unsubscribed (1 click)", "disiscritto (1 clic)"),
    "r_email": ("unsubscribe email sent", "email di disiscrizione inviata"),
    "r_browser": ("page opened in the browser: confirm there",
                  "pagina aperta nel browser: conferma lì"),
    "r_none": ("no unsubscribe method found", "nessun metodo di disiscrizione trovato"),
    "r_trash": ("{n} emails moved to Trash", "{n} mail nel Cestino"),
    "r_not_moved": ("{n} not moved: try again", "{n} non spostate: riprova"),
    "r_unsub_fail": ("unsubscribe failed ({e})", "disiscrizione fallita ({e})"),
    "r_del_fail": ("deletion failed ({e}): try again", "eliminazione fallita ({e}): riprova"),
    "wait_quota": ("⏳ Google limit reached: waiting {s} s...",
                   "⏳ Limite di Google: attendo {s} s..."),
    "wait_retry": ("⏳ Google asks to slow down: retrying in {s} s...",
                   "⏳ Google chiede di rallentare: riprovo tra {s} s..."),
    "wait_retry_n": ("⏳ Google asks to slow down: retrying {n} requests in {s} s...",
                     "⏳ Google chiede di rallentare: riprovo {n} richieste tra {s} s..."),
    "expired": ("Access to {email} has expired: please sign in again.",
                "L'accesso a {email} è scaduto: rifai l'accesso."),
    "browser_done": ("Sign-in complete: you can close this tab and go back to Gmail Purge Tool.",
                     "Accesso completato: puoi chiudere questa scheda e tornare a Gmail Purge Tool."),
    "no_client": ("app_client.json not found: see the README to create one.",
                  "app_client.json non trovato: vedi il README per crearlo."),
    "nav_home": ("Home", "Home"),
    "nav_settings": ("Settings", "Impostazioni"),
    "nav_quit": ("Quit", "Chiudi"),
    "home_sub": ("Unsubscribe from newsletters and notifications and clean up your Gmail inbox.",
                 "Disdici newsletter e notifiche e libera la tua casella Gmail."),
    "add_account": ("Add account", "Aggiungi account"),
    "logout": ("Sign out", "Disconnetti"),
    "mails_to_scan": ("Emails to scan", "Mail da scansionare"),
    "reset_tip": ("Reset to default", "Ripristina il valore predefinito"),
    "scan": ("Scan", "Scansiona"),
    "scanning": ("Scanning…", "Scansione…"),
    "no_account_title": ("No account connected", "Nessun account collegato"),
    "no_account_sub": ("Use «Add account» above to sign in with Google.",
                       "Usa «Aggiungi account» qui sopra per accedere con Google."),
    "select_all": ("Select all", "Seleziona tutti"),
    "unsub": ("Unsubscribe", "Disdici"),
    "delete": ("Delete emails", "Elimina mail"),
    "both": ("Unsubscribe & delete", "Disdici ed elimina"),
    "count_lbl": ("{tot} senders  ·  {n} selected", "{tot} mittenti  ·  {n} selezionati"),
    "n_mails": ("{n} emails", "{n} mail"),
    "empty_initial": ("Press «Scan» to find newsletters and notifications.",
                      "Premi «Scansiona» per trovare newsletter e notifiche."),
    "empty_scanned": ("No senders with an unsubscribe link found.",
                      "Nessun mittente con link di disiscrizione trovato."),
    "welcome_acc": ("Welcome! Choose the account and press Scan.",
                    "Benvenuto! Scegli l'account e premi Scansiona."),
    "welcome_noacc": ("Welcome! Click «Add account» to connect your Gmail.",
                      "Benvenuto! Clicca «Aggiungi account» per collegare il tuo Gmail."),
    "settings_sub": ("Customize appearance, language and scanning.",
                     "Personalizza aspetto, lingua e scansione."),
    "appearance": ("Appearance", "Aspetto"),
    "appearance_sub": ("Auto follows the Windows light/dark mode.",
                       "Auto segue la modalità chiara/scura di Windows."),
    "theme_system": ("Auto", "Auto"),
    "theme_light": ("Day", "Giorno"),
    "theme_dark": ("Night", "Notte"),
    "language": ("Language", "Lingua"),
    "language_sub": ("Choose the language of the app.", "Scegli la lingua dell'app."),
    "scan_card": ("Scanning", "Scansione"),
    "scan_card_sub": ("Which emails to analyze when you press «Scan».",
                      "Quali mail analizzare quando premi «Scansiona»."),
    "query_label": ("Gmail search filter", "Filtro di ricerca Gmail"),
    "presets_label": ("Suggested filters (click to use)", "Filtri suggeriti (clicca per usarli)"),
    "p_default": ("Emails from the last 12 months (default).",
                  "Mail degli ultimi 12 mesi (predefinito)."),
    "p_promotions": ("Only the Promotions tab: offers, ads and newsletters.",
                     "Solo la scheda Promozioni: offerte, pubblicità e newsletter."),
    "p_updates": ("Updates and Social tabs: notifications from sites, apps and social networks.",
                  "Schede Aggiornamenti e Social: notifiche di siti, app e social network."),
    "p_unread": ("Unread emails only: the senders you never open.",
                 "Solo mail non lette: i mittenti che non apri mai."),
    "info": ("About", "Informazioni"),
    "info_sub": ("How Gmail Purge Tool works.", "Come funziona Gmail Purge Tool."),
    "info1": ("• Deleted emails go to the Gmail Trash and can be recovered for 30 days.",
              "• Le mail eliminate vanno nel Cestino di Gmail e restano recuperabili per 30 giorni."),
    "info2": ("• The app runs only on your PC and talks directly to Google.",
              "• Il programma gira solo sul tuo PC e comunica direttamente con Google."),
    "info3": ("• You can revoke access at myaccount.google.com/permissions.",
              "• Puoi revocare l'accesso da myaccount.google.com/permissions."),
    "info4": ("• Sign-in data saved in: {path}", "• Dati di accesso salvati in: {path}"),
    "add_title": ("Add Gmail account", "Aggiungi account Gmail"),
    "add_text": ("Your browser will open: choose your Google account and allow access to Gmail.",
                 "Si aprirà il browser: scegli il tuo account Google e consenti l'accesso a Gmail."),
    "add_note": ("If you see «Google hasn't verified this app», click Advanced → Go to Gmail Purge Tool.",
                 "Se compare «Google non ha verificato questa app», clicca Avanzate → Vai a Gmail Purge Tool."),
    "sign_in": ("Sign in with Google", "Accedi con Google"),
    "waiting": ("Waiting…", "In attesa…"),
    "complete_in_browser": ("Complete the sign-in in the browser window…",
                            "Completa l'accesso nella finestra del browser…"),
    "retry": ("Try again", "Riprova"),
    "login_failed": ("Sign-in not completed. Try again.", "Accesso non completato. Riprova."),
    "login_err_log": ("Sign-in not completed: {err}", "Accesso non completato: {err}"),
    "cancel": ("Cancel", "Annulla"),
    "logout_title": ("Sign out account", "Disconnetti account"),
    "logout_text": ("{email} will be disconnected from this app and its access revoked at Google.",
                    "{email} verrà scollegato da questo programma e l'accesso verrà revocato presso Google."),
    "logged_in": ("🔑 Connected to {email} — press Scan.", "🔑 Collegato a {email} — premi Scansiona."),
    "connected": ("🔑 Connected to {email}", "🔑 Collegato a {email}"),
    "selected_acc": ("Account selected: {email}", "Account selezionato: {email}"),
    "signed_out": ("Signed out of {email}.", "Disconnesso da {email}."),
    "busy_title": ("Operation in progress", "Operazione in corso"),
    "busy_text": ("An operation is still running. Close anyway?",
                  "Un'operazione è ancora in corso. Vuoi chiudere comunque?"),
    "close": ("Close", "Chiudi"),
    "bad_count": ("Enter a valid number of emails (1 to 100000).",
                  "Inserisci un numero di mail valido (da 1 a 100000)."),
    "need_account": ("Add an account first.", "Prima aggiungi un account."),
    "searching": ("Searching emails with filter: {q} (max {n})...",
                  "Cerco mail con filtro: {q} (max {n})..."),
    "found": ("Found {n} emails, reading headers...", "Trovate {n} mail, leggo le intestazioni..."),
    "senders_found": ("✅ {n} senders with an unsubscribe link found.",
                      "✅ {n} mittenti con disiscrizione trovati."),
    "what_unsub": ("unsubscribe", "disdire l'iscrizione"),
    "what_delete": ("move all their emails to the Trash", "spostare nel Cestino tutte le loro mail"),
    "and": (" and ", " e "),
    "confirm_q": ("Do you want to {what} for {n} senders?", "Vuoi {what} per {n} mittenti?"),
    "done": ("✅ Done.", "✅ Fatto."),
    "error": ("❌ Error: {e}", "❌ Errore: {e}"),
}


def T(key, **kw):
    en, it = STRINGS[key]
    s = it if LANG == "it" else en
    return s.format(**kw) if kw else s


# ----------------------------------------------------------------- Gmail ---

def token_path(email):
    return os.path.join(DATA_DIR, f"token_{email}.json")


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def saved_accounts():
    """Account Gmail collegati su questo PC, in ordine di inserimento."""
    if not os.path.isdir(DATA_DIR):
        return []
    tokens = {m.group(1) for f in os.listdir(DATA_DIR) if (m := TOKEN_RE.fullmatch(f))}
    order = [e for e in load_json(ACCOUNTS_FILE, []) if e in tokens]
    return order + sorted(tokens - set(order))


def save_token(email, creds):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(token_path(email), "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    order = load_json(ACCOUNTS_FILE, [])
    if email not in order:
        save_json(ACCOUNTS_FILE, order + [email])


def login_new_account():
    """Apre il browser per 'Accedi con Google' e restituisce (service, email)."""
    path = client_file()
    if not path:
        raise FileNotFoundError(T("no_client"))
    flow = InstalledAppFlow.from_client_secrets_file(path, SCOPES)
    # select_account: Google chiede sempre quale account usare
    creds = flow.run_local_server(
        port=0, prompt="select_account consent", timeout_seconds=300,
        success_message=T("browser_done"))
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    email = call(service.users().getProfile(userId="me"), units=1)["emailAddress"].lower()
    save_token(email, creds)
    return service, email


def open_account(email):
    """Riapre un account salvato; se l'accesso è scaduto/revocato rifà il login."""
    creds = Credentials.from_authorized_user_file(token_path(email), SCOPES)
    if not creds.valid:
        try:
            creds.refresh(Request())
            save_token(email, creds)
        except Exception:
            os.remove(token_path(email))
            log_hook(T("expired", email=email))
            return login_new_account()
    return build("gmail", "v1", credentials=creds, cache_discovery=False), email


def logout(email):
    """Revoca l'accesso presso Google e cancella il token locale."""
    path = token_path(email)
    try:
        creds = Credentials.from_authorized_user_file(path, SCOPES)
        tok = creds.refresh_token or creds.token
        req = urllib.request.Request(
            "https://oauth2.googleapis.com/revoke",
            data=urllib.parse.urlencode({"token": tok}).encode(), method="POST")
        urllib.request.urlopen(req, timeout=15).close()
    except Exception:
        pass  # anche se la revoca fallisce, il token locale viene eliminato
    if os.path.exists(path):
        os.remove(path)
    save_json(ACCOUNTS_FILE, [e for e in load_json(ACCOUNTS_FILE, []) if e != email])


# --- Limite di Google: max 15.000 "unità" al minuto per utente.
# list/get/trash costano 5 unità, send 100. Restiamo sotto 12.000/minuto.
UNITS_PER_MINUTE = 12000
MAX_RETRY_ROUNDS = 6
_spent = []          # [(timestamp, unità)]
log_hook = print     # la GUI lo sostituisce per mostrare i messaggi nel log


def spend(units):
    """Aspetta, se serve, per non superare il limite al minuto."""
    while True:
        now = time.monotonic()
        while _spent and now - _spent[0][0] > 60:
            _spent.pop(0)
        used = sum(u for _, u in _spent)
        if used + units <= UNITS_PER_MINUTE:
            _spent.append((now, units))
            return
        wait = 60 - (now - _spent[0][0]) + 0.5
        if wait > 3:
            log_hook(T("wait_quota", s=f"{wait:.0f}"))
        time.sleep(wait)


def is_rate_limit(exc):
    return isinstance(exc, HttpError) and (
        exc.resp.status == 429
        or (exc.resp.status == 403 and "ratelimit" in str(exc).lower().replace(" ", ""))
        or exc.resp.status >= 500)


def call(request, units=5):
    """Esegue una singola richiesta con limite e ritentativi."""
    for attempt in range(MAX_RETRY_ROUNDS):
        spend(units)
        try:
            return request.execute()
        except HttpError as e:
            if not is_rate_limit(e) or attempt == MAX_RETRY_ROUNDS - 1:
                raise
            wait = min(60, 5 * 2 ** attempt)
            log_hook(T("wait_retry", s=wait))
            time.sleep(wait)


def run_batch(service, make_request, ids, on_ok, progress=None, units=5):
    """Esegue make_request(id) per ogni id in batch, ritentando quelli
    bloccati dal limite. Restituisce gli id falliti definitivamente."""
    pending = list(ids)
    failed = []
    done = 0
    for attempt in range(MAX_RETRY_ROUNDS):
        retry = []

        def callback(request_id, response, exception):
            nonlocal done
            if exception is None:
                on_ok(request_id, response)
                done += 1
            elif is_rate_limit(exception):
                retry.append(request_id)
            else:
                failed.append(request_id)
                done += 1

        for i in range(0, len(pending), BATCH_SIZE):
            chunk = pending[i:i + BATCH_SIZE]
            spend(units * len(chunk))
            batch = service.new_batch_http_request(callback=callback)
            for mid in chunk:
                batch.add(make_request(mid), request_id=mid)
            batch.execute()
            if progress:
                progress(done, len(ids))
        if not retry:
            return failed
        pending = retry
        wait = min(60, 10 * 2 ** attempt)
        log_hook(T("wait_retry_n", n=len(retry), s=wait))
        time.sleep(wait)
    return failed + pending


def list_message_ids(service, query, limit):
    ids, token = [], None
    while len(ids) < limit:
        resp = call(service.users().messages().list(
            userId="me", q=query, pageToken=token,
            maxResults=min(500, limit - len(ids)),
        ))
        ids += [m["id"] for m in resp.get("messages", [])]
        token = resp.get("nextPageToken")
        if not token:
            break
    return ids


def fetch_headers(service, ids, progress):
    """Restituisce {id: {header_lower: valore}} usando richieste batch."""
    result = {}

    def on_ok(mid, response):
        hdrs = response.get("payload", {}).get("headers", [])
        result[mid] = {h["name"].lower(): h["value"] for h in hdrs}

    run_batch(service, lambda mid: service.users().messages().get(
        userId="me", id=mid, format="metadata",
        metadataHeaders=["From", "List-Unsubscribe", "List-Unsubscribe-Post"],
    ), ids, on_ok, progress)
    return result


def trash_messages(service, ids):
    failed = run_batch(
        service, lambda mid: service.users().messages().trash(userId="me", id=mid),
        ids, lambda mid, resp: None)
    return len(ids) - len(failed)


# -------------------------------------------------------- Disiscrizione ---

def parse_unsubscribe(header):
    links = re.findall(r"<([^>]+)>", header or "")
    https = [l.strip() for l in links if l.strip().lower().startswith("http")]
    mailto = [l.strip() for l in links if l.strip().lower().startswith("mailto:")]
    return https, mailto


def unsubscribe_method(info):
    https, mailto = parse_unsubscribe(info["unsub"])
    if https and "one-click" in (info["unsub_post"] or "").lower():
        return T("m_one_click")
    if mailto:
        return T("m_email")
    if https:
        return T("m_browser")
    return "-"


def send_unsubscribe_mail(service, mailto_url):
    parsed = urllib.parse.urlparse(mailto_url)
    to = urllib.parse.unquote(parsed.path)
    params = urllib.parse.parse_qs(parsed.query)
    subject = params.get("subject", ["unsubscribe"])[0]
    body = params.get("body", ["unsubscribe"])[0]
    msg = MIMEText(body)
    msg["To"] = to
    msg["Subject"] = subject
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    call(service.users().messages().send(userId="me", body={"raw": raw}), units=100)


def do_unsubscribe(service, info):
    https, mailto = parse_unsubscribe(info["unsub"])
    if https and "one-click" in (info["unsub_post"] or "").lower():
        req = urllib.request.Request(
            https[0],
            data=b"List-Unsubscribe=One-Click",
            headers={"Content-Type": "application/x-www-form-urlencoded",
                     "User-Agent": "Mozilla/5.0"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                if r.status < 400:
                    return T("r_one_click")
        except Exception:
            pass  # proviamo con gli altri metodi
    if mailto:
        send_unsubscribe_mail(service, mailto[0])
        return T("r_email")
    if https:
        webbrowser.open(https[0])
        return T("r_browser")
    return T("r_none")


# -------------------------------------------------------------------- GUI ---

DEFAULT_SETTINGS = {"theme": "system", "language": "en",
                    "query": "newer_than:1y -in:trash", "last_account": ""}
QUERY_PRESETS = [  # (filtro Gmail, descrizione)
    ("newer_than:1y -in:trash", "p_default"),
    ("category:promotions -in:trash", "p_promotions"),
    ("{category:updates category:social} -in:trash", "p_updates"),
    ("is:unread -in:trash", "p_unread"),
]

# Colori: (modalità giorno, modalità notte)
BG = ("#ffffff", "#0b1730")
SIDEBAR = ("#fff8f1", "#0f1f3d")
CARD = ("#ffffff", "#11264a")
BORDER = ("#f1dfcb", "#1f3b69")
TEXT = ("#1d1d1f", "#e4ecff")
MUTED = ("#8a8178", "#8ea6cf")
ACCENT = ("#f57c00", "#3d74e0")
ACCENT_HOVER = ("#de6c00", "#3262c2")
HOVER = ("#fff1e2", "#183160")
SELECTED = ("#ffe6cc", "#1d3a6d")
DANGER = ("#d93025", "#ff8a80")
ICON_DAY, ICON_NIGHT = "#f57c00", "#a9c7ff"
AVATAR_COLORS = ["#e8710a", "#1a73e8", "#188038", "#d93025",
                 "#9334e6", "#007b83", "#c5221f", "#b06000"]
SIDEBAR_WIDTH = 72

# --- Icone disegnate al volo (arancioni di giorno, azzurro chiaro di notte)
_S = 128          # disegno grande e poi rimpicciolito: bordi lisci
_CLEAR = (0, 0, 0, 0)


def _stroke(d, pts, color, w=11):
    d.line(pts, fill=color, width=w, joint="curve")
    r = w / 2
    for x, y in pts:                         # giunture ed estremità arrotondate
        d.ellipse([x - r, y - r, x + r, y + r], fill=color)


def draw_icon(name, c):
    img = Image.new("RGBA", (_S, _S), _CLEAR)
    d = ImageDraw.Draw(img)
    if name == "home":
        _stroke(d, [(18, 62), (64, 22), (110, 62)], c)
        _stroke(d, [(32, 52), (32, 108), (96, 108), (96, 52)], c)
        _stroke(d, [(54, 108), (54, 80), (74, 80), (74, 108)], c)
    elif name == "settings":
        for k in range(8):
            a = k * math.pi / 4
            d.line([(64, 64), (64 + 58 * math.cos(a), 64 + 58 * math.sin(a))], fill=c, width=24)
        d.ellipse([22, 22, 106, 106], fill=c)
        d.ellipse([46, 46, 82, 82], fill=_CLEAR)
    elif name == "power":
        d.arc([20, 24, 108, 112], start=300, end=240, fill=c, width=11)
        _stroke(d, [(64, 14), (64, 62)], c)
    elif name == "plus":
        _stroke(d, [(64, 24), (64, 104)], c, 13)
        _stroke(d, [(24, 64), (104, 64)], c, 13)
    elif name == "logout":
        _stroke(d, [(66, 20), (24, 20), (24, 108), (66, 108)], c)
        _stroke(d, [(50, 64), (108, 64)], c)
        _stroke(d, [(86, 42), (108, 64), (86, 86)], c)
    elif name == "refresh":
        d.arc([22, 22, 106, 106], start=40, end=320, fill=c, width=11)
        a = math.radians(320)
        px, py = 64 + 37 * math.cos(a), 64 + 37 * math.sin(a)
        tx, ty = -math.sin(a), math.cos(a)     # direzione di percorrenza
        nx, ny = math.cos(a), math.sin(a)
        d.polygon([(px + tx * 20, py + ty * 20),
                   (px + nx * 18 - tx * 6, py + ny * 18 - ty * 6),
                   (px - nx * 18 - tx * 6, py - ny * 18 - ty * 6)], fill=c)
    elif name == "chevron_right":
        _stroke(d, [(48, 24), (88, 64), (48, 104)], c, 13)
    elif name == "chevron_down":
        _stroke(d, [(26, 46), (64, 84), (102, 46)], c, 13)
    elif name == "trash":
        _stroke(d, [(20, 34), (108, 34)], c)
        _stroke(d, [(48, 34), (52, 18), (76, 18), (80, 34)], c)
        _stroke(d, [(32, 34), (40, 110), (88, 110), (96, 34)], c)
        _stroke(d, [(56, 54), (56, 90)], c, 9)
        _stroke(d, [(72, 54), (72, 90)], c, 9)
    elif name == "mail":
        d.rounded_rectangle([14, 28, 114, 100], radius=12, outline=c, width=11)
        _stroke(d, [(24, 40), (64, 70), (104, 40)], c)
    elif name == "mail_off":                   # busta sbarrata (sbarra obliqua "/")
        d.rounded_rectangle([14, 28, 114, 100], radius=12, outline=c, width=11)
        _stroke(d, [(24, 40), (64, 70), (104, 40)], c)
        # spazio trasparente attorno alla sbarra, poi la sbarra
        d.line([(16, 116), (112, 12)], fill=_CLEAR, width=30)
        _stroke(d, [(18, 112), (110, 14)], c, 11)
    elif name == "sun":
        d.ellipse([42, 42, 86, 86], fill=c)
        for k in range(8):
            a = k * math.pi / 4
            _stroke(d, [(64 + 36 * math.cos(a), 64 + 36 * math.sin(a)),
                        (64 + 54 * math.cos(a), 64 + 54 * math.sin(a))], c, 10)
    elif name == "moon":
        d.ellipse([16, 16, 112, 112], fill=c)
        d.ellipse([46, 2, 128, 84], fill=_CLEAR)
    elif name == "auto":                       # cerchio metà pieno: segue il sistema
        d.ellipse([18, 18, 110, 110], outline=c, width=11)
        d.pieslice([18, 18, 110, 110], start=90, end=270, fill=c)
    return img


@functools.lru_cache(maxsize=None)
def icon(name, size=22, white=False):
    if white:
        im = draw_icon(name, "#ffffff")
        return ctk.CTkImage(light_image=im, dark_image=im, size=(size, size))
    return ctk.CTkImage(light_image=draw_icon(name, ICON_DAY),
                        dark_image=draw_icon(name, ICON_NIGHT), size=(size, size))


def _combo_image(color):
    """Busta sbarrata + segno più + cestino affiancati."""
    img = Image.new("RGBA", (int(_S * 2.6), _S), _CLEAR)
    img.alpha_composite(draw_icon("mail_off", color), (0, 0))
    plus = draw_icon("plus", color).resize((58, 58), Image.LANCZOS)
    img.alpha_composite(plus, (int(_S * 1.3) - 29, 35))
    img.alpha_composite(draw_icon("trash", color), (int(_S * 1.6), 0))
    return img


@functools.lru_cache(maxsize=None)
def combo_icon(size=18, white=False):
    dims = (int(size * 2.6), size)
    if white:
        im = _combo_image("#ffffff")
        return ctk.CTkImage(light_image=im, dark_image=im, size=dims)
    return ctk.CTkImage(light_image=_combo_image(ICON_DAY),
                        dark_image=_combo_image(ICON_NIGHT), size=dims)


def _font(size):
    for f in ("segoeuib.ttf", "arialbd.ttf", "segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default()


@functools.lru_cache(maxsize=None)
def avatar(key, size=30, letter=None):
    """Cerchio colorato con l'iniziale, come l'icona degli account Google."""
    color = AVATAR_COLORS[int(hashlib.md5(key.encode()).hexdigest(), 16) % len(AVATAR_COLORS)]
    img = Image.new("RGBA", (_S, _S), _CLEAR)
    d = ImageDraw.Draw(img)
    d.ellipse([0, 0, _S - 1, _S - 1], fill=color)
    ch = (letter or key or "?").strip()[:1].upper() or "?"
    d.text((_S / 2, _S / 2 + 2), ch, fill="white", font=_font(66), anchor="mm")
    return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))


def app_icon_image():
    img = Image.new("RGBA", (256, 256), _CLEAR)
    ImageDraw.Draw(img).rounded_rectangle([8, 8, 248, 248], radius=56, fill=ICON_DAY)
    m = draw_icon("mail", "#ffffff").resize((168, 168), Image.LANCZOS)
    img.alpha_composite(m, (44, 44))
    return img


class Tooltip:
    """Mostra un'etichetta accanto al widget dopo `delay` ms di mouse fermo sopra."""

    def __init__(self, widget, text_fn, delay=1000):
        self.widget, self.text_fn, self.delay = widget, text_fn, delay
        self.job = self.tip = None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<Button-1>", self._hide, add="+")

    def _enter(self, _e=None):
        self._hide()
        self.job = self.widget.after(self.delay, self._show)

    def _show(self):
        self.job = None
        w = self.widget
        if not w.winfo_exists():
            return
        dark = ctk.get_appearance_mode() == "Dark"
        bg, fg = ("#1d3a6d", "#e4ecff") if dark else ("#f57c00", "#ffffff")
        self.tip = tk.Toplevel(w)
        self.tip.overrideredirect(True)
        self.tip.attributes("-topmost", True)
        tk.Label(self.tip, text=self.text_fn(), bg=bg, fg=fg, font=("Segoe UI", 10, "bold"),
                 padx=12, pady=6).pack()
        self.tip.update_idletasks()
        x = w.winfo_rootx() + w.winfo_width() + 10
        y = w.winfo_rooty() + (w.winfo_height() - self.tip.winfo_height()) // 2
        self.tip.geometry(f"+{x}+{y}")

    def _hide(self, _e=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


class Modal(ctk.CTkToplevel):
    """Popup senza cornice, bloccato al centro della finestra principale."""

    def __init__(self, app, width, height):
        super().__init__(app, fg_color=CARD)
        self.app, self.w, self.h = app, width, height
        self.overrideredirect(True)
        self.transient(app)
        outer = ctk.CTkFrame(self, fg_color=CARD, border_width=2,
                             border_color=ACCENT, corner_radius=0)
        outer.pack(fill="both", expand=True)
        self.body = ctk.CTkFrame(outer, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=28, pady=24)
        app.modal = self
        self.recenter()
        self.after(80, self._grab)

    def _grab(self):
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
        except tk.TclError:
            pass

    def recenter(self):
        scale = ctk.ScalingTracker.get_window_scaling(self.app)
        w, h = int(self.w * scale), int(self.h * scale)
        x = self.app.winfo_rootx() + (self.app.winfo_width() - w) // 2
        y = self.app.winfo_rooty() + (self.app.winfo_height() - h) // 2
        self.wm_geometry(f"{w}x{h}+{x}+{y}")

    def close(self):
        if self.app.modal is self:
            self.app.modal = None
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


class App(ctk.CTk):
    def __init__(self):
        global LANG, log_hook
        super().__init__()
        saved = load_json(SETTINGS_FILE, {})
        self.settings = {k: saved.get(k, v) for k, v in DEFAULT_SETTINGS.items()}
        if self.settings["theme"] not in ("system", "light", "dark"):
            self.settings["theme"] = "system"
        LANG = "it" if self.settings["language"] == "it" else "en"
        ctk.set_appearance_mode(self.settings["theme"])
        self.title(APP_NAME)
        self.geometry("1180x780")
        self.minsize(980, 660)
        self.configure(fg_color=BG)
        self.F = {
            "h1": ctk.CTkFont("Segoe UI", 30, "bold"),
            "h2": ctk.CTkFont("Segoe UI", 19, "bold"),
            "body": ctk.CTkFont("Segoe UI", 14),
            "bold": ctk.CTkFont("Segoe UI", 14, "bold"),
            "small": ctk.CTkFont("Segoe UI", 12),
            "big": ctk.CTkFont("Segoe UI", 17, "bold"),
        }
        self.service = None
        self.current = self.settings.get("last_account") or None
        self.senders = {}
        self.checkvars = {}
        self.scanned = False
        self.q = queue.Queue()
        self.busy = False
        self.modal = None
        self.dropdown = None
        self.page = "home"

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_ui()
        self._log(T("welcome_acc") if self.current else T("welcome_noacc"))

        log_hook = lambda text: self.q.put(("log", text))
        self.bind("<Configure>", self._on_root_event, add="+")
        self.bind("<Unmap>", self._on_root_event, add="+")
        self.bind("<Map>", self._on_root_event, add="+")
        self.bind_all("<Button-1>", self._global_click, add="+")
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        self._icon_photo = ImageTk.PhotoImage(app_icon_image().resize((64, 64), Image.LANCZOS))
        self.after(300, lambda: self.iconphoto(True, self._icon_photo))
        self.after(100, self._poll)

    def _build_ui(self, count_value=None):
        self._build_sidebar()
        self._build_home(count_value)
        self._build_settings()
        self.show_page(self.page)
        self._update_header()
        self._render_list()

    def _rebuild_ui(self):
        """Ricostruisce l'interfaccia (es. cambio lingua) mantenendo lo stato."""
        self._close_dropdown()
        log_text = self.log_box.get("1.0", "end-1c")
        selected = {e for e, v in self.checkvars.items() if v.get()}
        count_value = self.count_var.get()
        for w in (self.sidebar, self.home, self.settings_page):
            w.destroy()
        self._build_ui(count_value)
        for e in selected:
            if e in self.checkvars:
                self.checkvars[e].set(True)
        self._selection_changed()
        if log_text:
            self._log(log_text)

    # ------------------------------------------------------------ stili ---
    def _primary(self, **kw):
        return {**dict(height=44, corner_radius=14, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                       text_color="#ffffff", font=self.F["bold"]), **kw}

    def _secondary(self, **kw):
        return {**dict(height=44, corner_radius=14, fg_color="transparent", border_width=1,
                       border_color=BORDER, hover_color=HOVER, text_color=TEXT,
                       font=self.F["bold"]), **kw}

    def _cb_style(self):
        return dict(checkbox_width=20, checkbox_height=20, corner_radius=6, border_width=2,
                    fg_color=ACCENT, hover_color=ACCENT_HOVER, border_color=MUTED,
                    checkmark_color="#ffffff")

    # ----------------------------------------------------------- sidebar ---
    def _build_sidebar(self):
        sb = self.sidebar = ctk.CTkFrame(self, width=SIDEBAR_WIDTH, corner_radius=0,
                                         fg_color=SIDEBAR)
        sb.grid(row=0, column=0, sticky="ns")
        sb.pack_propagate(False)
        logo = ctk.CTkImage(light_image=app_icon_image(), dark_image=app_icon_image(),
                            size=(36, 36))
        ctk.CTkLabel(sb, text="", image=logo).pack(pady=(18, 26))
        self.nav = {
            "home": self._nav_button(sb, "home", "nav_home", lambda: self.show_page("home")),
            "settings": self._nav_button(sb, "settings", "nav_settings",
                                         lambda: self.show_page("settings")),
        }
        for b in self.nav.values():
            b.pack(padx=10, pady=4)
        self.power_btn = self._nav_button(sb, "power", "nav_quit", self.quit_app)
        self.power_btn.pack(side="bottom", padx=10, pady=18)

    def _nav_button(self, parent, icon_name, label_key, command):
        b = ctk.CTkButton(parent, text="", image=icon(icon_name, 24), width=50, height=50,
                          corner_radius=14, fg_color="transparent", hover_color=HOVER,
                          command=command)
        Tooltip(b, lambda: T(label_key))
        return b

    def show_page(self, name):
        self._close_dropdown()
        self.page = name
        for key, page in (("home", self.home), ("settings", self.settings_page)):
            if key == name:
                page.grid(row=0, column=1, sticky="nsew")
            else:
                page.grid_forget()
            self.nav[key].configure(fg_color=SELECTED if key == name else "transparent")

    # -------------------------------------------------------------- home ---
    def _build_home(self, count_value=None):
        F = self.F
        p = self.home = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        p.grid_columnconfigure(0, weight=1)
        p.grid_rowconfigure(3, weight=1)
        ctk.CTkLabel(p, text=T("nav_home"), font=F["h1"], text_color=TEXT).grid(
            row=0, column=0, sticky="w", padx=36, pady=(28, 0))
        ctk.CTkLabel(p, text=T("home_sub"), font=F["body"], text_color=MUTED).grid(
            row=1, column=0, sticky="w", padx=36)

        ctrl = ctk.CTkFrame(p, fg_color="transparent")
        ctrl.grid(row=2, column=0, sticky="ew", padx=36, pady=(20, 14))

        # menu a tendina degli account
        h = self.acc_header = ctk.CTkFrame(ctrl, width=420, height=56, corner_radius=18,
                                           fg_color=CARD, border_width=1, border_color=BORDER)
        h.grid(row=0, column=0, sticky="w")
        h.pack_propagate(False)
        self.acc_icon = ctk.CTkLabel(h, text="", width=34)
        self.acc_icon.pack(side="left", padx=(14, 10))
        self.acc_chev = ctk.CTkLabel(h, text="", image=icon("chevron_down", 16), width=20)
        self.acc_text = ctk.CTkLabel(h, text="", font=F["bold"], text_color=TEXT, anchor="w")
        self.acc_text.pack(side="left", fill="x", expand=True)
        for w in (h, self.acc_icon, self.acc_text, self.acc_chev):
            w.bind("<Button-1>", self._on_acc_header_click)
            w.bind("<Enter>", lambda e: None if self.busy else h.configure(fg_color=HOVER))
            w.bind("<Leave>", lambda e: h.configure(fg_color=CARD))

        self.logout_btn = ctk.CTkButton(ctrl, text=T("logout"), image=icon("logout", 18),
                                        compound="left", width=150, command=self.logout,
                                        **self._secondary(height=56, corner_radius=18))
        self.logout_btn.grid(row=0, column=1, padx=(12, 0))

        # numero di mail + reset + scansiona
        sr = self.scan_row = ctk.CTkFrame(ctrl, fg_color="transparent")
        sr.grid(row=1, column=0, columnspan=2, sticky="w", pady=(18, 0))
        ctk.CTkLabel(sr, text=T("mails_to_scan"), font=F["small"], text_color=MUTED,
                     height=18).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        self.count_var = ctk.StringVar(value=count_value or str(DEFAULT_MAX_MAILS))
        self.count_entry = ctk.CTkEntry(sr, textvariable=self.count_var, width=150, height=54,
                                        corner_radius=18, font=F["big"], justify="center",
                                        fg_color=CARD, border_color=BORDER, border_width=1,
                                        text_color=TEXT)
        self.count_entry.grid(row=1, column=0)
        self.count_entry.bind("<Return>", lambda e: self.scan())
        self.reset_btn = ctk.CTkButton(sr, text="", image=icon("refresh", 20), width=54, height=54,
                                       corner_radius=18, fg_color=CARD, border_width=1,
                                       border_color=BORDER, hover_color=HOVER,
                                       command=self.reset_count)
        self.reset_btn.grid(row=1, column=1, padx=(8, 0))
        Tooltip(self.reset_btn, lambda: T("reset_tip"))
        self.scan_btn = ctk.CTkButton(sr, text=T("scan") + "  ",
                                      image=icon("chevron_right", 18, True),
                                      compound="right", width=240, height=54, corner_radius=18,
                                      font=F["big"], fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                      text_color="#ffffff", command=self.scan)
        self.scan_btn.grid(row=1, column=2, padx=(22, 0))

        # messaggio quando non ci sono account
        self.welcome = ctk.CTkFrame(p, corner_radius=20, fg_color=CARD, border_width=1,
                                    border_color=BORDER)
        ctk.CTkLabel(self.welcome, text="", image=icon("mail", 56)).pack(pady=(46, 10))
        ctk.CTkLabel(self.welcome, text=T("no_account_title"), font=F["h2"],
                     text_color=TEXT).pack()
        ctk.CTkLabel(self.welcome, text=T("no_account_sub"), font=F["body"],
                     text_color=MUTED).pack(pady=(4, 46))

        # risultati
        card = self.results_card = ctk.CTkFrame(p, corner_radius=20, fg_color=CARD,
                                                border_width=1, border_color=BORDER)
        card.grid(row=3, column=0, sticky="nsew", padx=36, pady=(0, 12))
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 4))
        self.all_var = ctk.BooleanVar()
        self.all_cb = ctk.CTkCheckBox(head, text=T("select_all"), variable=self.all_var,
                                      command=self._toggle_all, font=F["bold"],
                                      text_color=TEXT, **self._cb_style())
        self.all_cb.pack(side="left")
        self.count_lbl = ctk.CTkLabel(head, text="", font=F["small"], text_color=MUTED)
        self.count_lbl.pack(side="right")
        self.list = ctk.CTkScrollableFrame(card, fg_color="transparent",
                                           scrollbar_button_color=BORDER,
                                           scrollbar_button_hover_color=SELECTED)
        self.list.grid(row=1, column=0, sticky="nsew", padx=8)
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=2, column=0, sticky="ew", padx=18, pady=(8, 16))
        # a riposo la barra è "spenta" (stesso colore dello sfondo della barra)
        self.progress = ctk.CTkProgressBar(actions, height=6, progress_color=BORDER,
                                           fg_color=BORDER)
        self.progress.set(0)
        self.progress.pack(side="left", fill="x", expand=True, padx=(0, 18))
        self.btn_both = ctk.CTkButton(actions, text=T("both"), image=combo_icon(18, True),
                                      compound="left", width=250,
                                      command=lambda: self.run_action(True, True), **self._primary())
        self.btn_both.pack(side="right")
        self.btn_del = ctk.CTkButton(actions, text=T("delete"), image=icon("trash", 18),
                                     compound="left", width=160,
                                     command=lambda: self.run_action(False, True), **self._secondary())
        self.btn_del.pack(side="right", padx=8)
        self.btn_unsub = ctk.CTkButton(actions, text=T("unsub"), image=icon("mail_off", 20),
                                       compound="left", width=150,
                                       command=lambda: self.run_action(True, False), **self._secondary())
        self.btn_unsub.pack(side="right")

        self.log_box = ctk.CTkTextbox(p, height=96, corner_radius=16, fg_color=CARD,
                                      border_width=1, border_color=BORDER, text_color=MUTED,
                                      font=F["small"], state="disabled",
                                      scrollbar_button_color=BORDER)
        self.log_box.grid(row=4, column=0, sticky="ew", padx=36, pady=(0, 22))

    # ---------------------------------------------------------- settings ---
    def _card(self, parent, title, subtitle):
        card = ctk.CTkFrame(parent, corner_radius=20, fg_color=CARD, border_width=1,
                            border_color=BORDER)
        card.pack(fill="x", padx=36, pady=8)
        ctk.CTkLabel(card, text=title, font=self.F["h2"], text_color=TEXT, anchor="w").pack(
            fill="x", padx=24, pady=(18, 0))
        ctk.CTkLabel(card, text=subtitle, font=self.F["body"], text_color=MUTED, anchor="w",
                     justify="left").pack(fill="x", padx=24)
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=24, pady=(12, 20))
        return body

    def _choice_button(self, parent, text, command, image=None, width=150, height=118):
        return ctk.CTkButton(parent, text=text, image=image, compound="top", width=width,
                             height=height, corner_radius=18, fg_color="transparent",
                             hover_color=HOVER, border_width=2, border_color=BORDER,
                             text_color=TEXT, font=self.F["bold"], command=command)

    def _build_settings(self):
        F = self.F
        p = self.settings_page = ctk.CTkScrollableFrame(
            self, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=BORDER, scrollbar_button_hover_color=SELECTED)
        ctk.CTkLabel(p, text=T("nav_settings"), font=F["h1"], text_color=TEXT, anchor="w").pack(
            fill="x", padx=36, pady=(28, 0))
        ctk.CTkLabel(p, text=T("settings_sub"), font=F["body"], text_color=MUTED,
                     anchor="w").pack(fill="x", padx=36, pady=(0, 12))

        body = self._card(p, T("appearance"), T("appearance_sub"))
        self.theme_btns = {}
        for key, ic in (("system", "auto"), ("light", "sun"), ("dark", "moon")):
            b = self._choice_button(body, T("theme_" + key), lambda k=key: self.set_theme(k),
                                    image=icon(ic, 36))
            b.pack(side="left", padx=(0, 14))
            self.theme_btns[key] = b

        body = self._card(p, T("language"), T("language_sub"))
        self.lang_btns = {}
        for key, label in (("en", "English"), ("it", "Italiano")):
            b = self._choice_button(body, label, lambda k=key: self.set_language(k), height=54)
            b.pack(side="left", padx=(0, 14))
            self.lang_btns[key] = b
        self._refresh_choice_btns()

        body = self._card(p, T("scan_card"), T("scan_card_sub"))
        ctk.CTkLabel(body, text=T("query_label"), font=F["bold"], text_color=TEXT,
                     anchor="w").pack(fill="x")
        self.query_var = ctk.StringVar(value=self.settings["query"])
        qrow = ctk.CTkFrame(body, fg_color="transparent")
        qrow.pack(anchor="w", pady=(6, 0))
        ctk.CTkEntry(qrow, textvariable=self.query_var, width=420, height=44, corner_radius=14,
                     font=F["body"], fg_color=CARD, border_color=BORDER, border_width=1,
                     text_color=TEXT).pack(side="left")
        q_reset = ctk.CTkButton(qrow, text="", image=icon("refresh", 18), width=44, height=44,
                                corner_radius=14, fg_color=CARD, border_width=1,
                                border_color=BORDER, hover_color=HOVER,
                                command=lambda: self.query_var.set(DEFAULT_SETTINGS["query"]))
        q_reset.pack(side="left", padx=(8, 0))
        Tooltip(q_reset, lambda: T("reset_tip"))

        # filtri suggeriti: clic per usarli
        ctk.CTkLabel(body, text=T("presets_label"), font=F["bold"], text_color=TEXT,
                     anchor="w").pack(fill="x", pady=(18, 6))
        self.preset_btns = {}
        for query, desc_key in QUERY_PRESETS:
            row = ctk.CTkFrame(body, fg_color="transparent")
            row.pack(fill="x", pady=3)
            b = ctk.CTkButton(row, text=query, width=330, height=38, corner_radius=12,
                              anchor="w", fg_color="transparent", hover_color=HOVER,
                              border_width=1, border_color=BORDER, text_color=TEXT,
                              font=ctk.CTkFont("Consolas", 13),
                              command=lambda q=query: self.query_var.set(q))
            b.pack(side="left")
            ctk.CTkLabel(row, text=T(desc_key), font=F["body"], text_color=MUTED,
                         anchor="w", justify="left", wraplength=420).pack(
                side="left", fill="x", padx=(14, 0))
            self.preset_btns[query] = b
        self.query_var.trace_add("write", lambda *a: self._save_query())
        self._refresh_presets()

        body = self._card(p, T("info"), T("info_sub"))
        for line in (T("info1"), T("info2"), T("info3"), T("info4", path=DATA_DIR)):
            ctk.CTkLabel(body, text=line, font=F["body"], text_color=TEXT, anchor="w",
                         justify="left", wraplength=760).pack(fill="x", pady=2)

    def _refresh_choice_btns(self):
        for group, current in ((self.theme_btns, self.settings["theme"]),
                               (self.lang_btns, self.settings["language"])):
            for key, b in group.items():
                sel = key == current
                b.configure(border_color=ACCENT if sel else BORDER,
                            fg_color=SELECTED if sel else "transparent")

    def _save_settings(self):
        save_json(SETTINGS_FILE, self.settings)

    def set_theme(self, key):
        ctk.set_appearance_mode(key)
        self.settings["theme"] = key
        self._save_settings()
        self._refresh_choice_btns()

    def set_language(self, key):
        global LANG
        if key == self.settings["language"]:
            return
        self.settings["language"] = key
        LANG = key
        self._save_settings()
        self._rebuild_ui()

    def _save_query(self):
        self.settings["query"] = self.query_var.get().strip()
        self._save_settings()
        self._refresh_presets()

    def _refresh_presets(self):
        current = self.query_var.get().strip()
        for query, b in self.preset_btns.items():
            sel = query == current
            b.configure(border_color=ACCENT if sel else BORDER,
                        fg_color=SELECTED if sel else "transparent")

    # ---------------------------------------------------- menu account ---
    def _update_header(self):
        accounts = saved_accounts()
        if self.current not in accounts:
            self.current = accounts[0] if accounts else None
            self.service = None
        if self.current:
            self.acc_icon.configure(image=avatar(self.current, 32))
            self.acc_text.configure(text=self.current)
            self.acc_chev.pack(side="right", padx=(0, 16))
            self.logout_btn.grid()
            self.scan_row.grid()
            self.welcome.grid_forget()
            self.results_card.grid(row=3, column=0, sticky="nsew", padx=36, pady=(0, 12))
        else:
            self.acc_icon.configure(image=icon("plus", 20))
            self.acc_text.configure(text=T("add_account"))
            self.acc_chev.pack_forget()
            self.logout_btn.grid_remove()
            self.scan_row.grid_remove()
            self.results_card.grid_forget()
            self.welcome.grid(row=3, column=0, sticky="new", padx=36, pady=(0, 12))
        if self.settings.get("last_account") != (self.current or ""):
            self.settings["last_account"] = self.current or ""
            self._save_settings()

    def _on_acc_header_click(self, _event=None):
        if self.busy:
            return
        if self.dropdown:
            self._close_dropdown()
        elif not saved_accounts():
            self.open_add_account()
        else:
            self._open_dropdown()

    def _open_dropdown(self):
        dd = self.dropdown = ctk.CTkFrame(self.home, corner_radius=18, fg_color=CARD,
                                          border_width=1, border_color=BORDER)
        for i, email in enumerate(saved_accounts()):
            ctk.CTkButton(dd, text=f"  {email}", image=avatar(email, 28), compound="left",
                          anchor="w", height=46, corner_radius=12,
                          fg_color=SELECTED if email == self.current else "transparent",
                          hover_color=HOVER, text_color=TEXT, font=self.F["bold"],
                          command=lambda e=email: self.select_account(e)).pack(
                fill="x", padx=8, pady=(8 if i == 0 else 2, 0))
        ctk.CTkFrame(dd, height=2, fg_color=BORDER).pack(fill="x", padx=14, pady=8)
        ctk.CTkButton(dd, text="  " + T("add_account"), image=icon("plus", 18), compound="left",
                      anchor="w", height=46, corner_radius=12, fg_color="transparent",
                      hover_color=HOVER, text_color=TEXT, font=self.F["bold"],
                      command=self.open_add_account).pack(fill="x", padx=8, pady=(0, 8))
        dd.place(in_=self.acc_header, relx=0, rely=1, y=6, relwidth=1)
        dd.lift()

    def _close_dropdown(self):
        if self.dropdown:
            self.dropdown.destroy()
            self.dropdown = None

    def _global_click(self, event):
        if not self.dropdown:
            return
        w = str(event.widget)
        if w.startswith(str(self.dropdown)) or w.startswith(str(self.acc_header)):
            return
        self._close_dropdown()

    def select_account(self, email):
        self._close_dropdown()
        if email != self.current:
            self.current, self.service = email, None
            self.senders, self.scanned = {}, False
            self._render_list()
            self._log(T("selected_acc", email=email))
        self._update_header()

    def open_add_account(self):
        self._close_dropdown()
        if self.modal:
            return
        F = self.F
        m = Modal(self, 470, 360)
        ctk.CTkLabel(m.body, text="", image=icon("mail", 44)).pack(anchor="w")
        ctk.CTkLabel(m.body, text=T("add_title"), font=F["h2"], text_color=TEXT,
                     anchor="w").pack(fill="x", pady=(10, 4))
        ctk.CTkLabel(m.body, text=T("add_text"), font=F["body"], text_color=MUTED, anchor="w",
                     justify="left", wraplength=400).pack(fill="x")
        ctk.CTkLabel(m.body, text=T("add_note"), font=F["small"], text_color=MUTED, anchor="w",
                     justify="left", wraplength=400).pack(fill="x", pady=(8, 0))
        status = ctk.CTkLabel(m.body, text="", font=F["small"], text_color=MUTED, anchor="w",
                              height=20)
        status.pack(fill="x", pady=(10, 0))
        bar = ctk.CTkProgressBar(m.body, mode="indeterminate", height=5,
                                 progress_color=ACCENT, fg_color=BORDER)
        row = ctk.CTkFrame(m.body, fg_color="transparent")
        row.pack(side="bottom", fill="x")
        go = ctk.CTkButton(row, text=T("sign_in") + "  ", image=icon("chevron_right", 14, True),
                           compound="right", width=210, **self._primary())
        go.pack(side="right")
        ctk.CTkButton(row, text=T("cancel"), width=110, command=m.close,
                      **self._secondary()).pack(side="right", padx=(0, 10))

        def start():
            go.configure(state="disabled", text=T("waiting") + "  ")
            status.configure(text=T("complete_in_browser"), text_color=MUTED)
            bar.pack(fill="x", pady=(6, 0), before=row)
            bar.start()
            threading.Thread(target=self._login_worker, daemon=True).start()

        go.configure(command=start)
        m.login_widgets = (go, status, bar)

    def _login_worker(self):
        try:
            self.q.put(("logged_in", login_new_account()))
        except Exception as e:
            self.q.put(("login_error", str(e)))

    def logout(self):
        email = self.current
        if not email or self.busy:
            return

        def do():
            logout(email)
            self.current, self.service = None, None
            self.senders, self.scanned = {}, False
            self._render_list()
            self._update_header()
            self._log(T("signed_out", email=email))

        self.confirm(T("logout_title"), T("logout_text", email=email), T("logout"), do)

    def confirm(self, title, text, ok_text, on_ok):
        if self.modal:
            return
        m = Modal(self, 460, 230)
        ctk.CTkLabel(m.body, text=title, font=self.F["h2"], text_color=TEXT, anchor="w").pack(fill="x")
        ctk.CTkLabel(m.body, text=text, font=self.F["body"], text_color=MUTED, anchor="w",
                     justify="left", wraplength=400).pack(fill="x", pady=(8, 0))
        row = ctk.CTkFrame(m.body, fg_color="transparent")
        row.pack(side="bottom", fill="x")
        ctk.CTkButton(row, text=ok_text, width=170, command=lambda: (m.close(), on_ok()),
                      **self._primary()).pack(side="right")
        ctk.CTkButton(row, text=T("cancel"), width=110, command=m.close,
                      **self._secondary()).pack(side="right", padx=(0, 10))

    # --------------------------------------------------------- risultati ---
    def reset_count(self):
        self.count_var.set(str(DEFAULT_MAX_MAILS))

    def _render_list(self):
        for w in self.list.winfo_children():
            w.destroy()
        self.checkvars = {}
        F = self.F
        items = sorted(self.senders.values(), key=lambda s: -len(s["ids"]))
        if not items:
            msg = T("empty_scanned") if self.scanned else T("empty_initial")
            ctk.CTkLabel(self.list, text=msg, font=F["body"], text_color=MUTED).pack(pady=50)
        for s in items:
            row = ctk.CTkFrame(self.list, fg_color="transparent", corner_radius=12)
            row.pack(fill="x", pady=1)
            row.grid_columnconfigure(2, weight=1)
            var = ctk.BooleanVar()
            self.checkvars[s["email"]] = var
            cb = ctk.CTkCheckBox(row, text="", variable=var, width=20,
                                 command=self._selection_changed, **self._cb_style())
            cb.grid(row=0, column=0, rowspan=2, padx=(12, 10), pady=8)
            av = ctk.CTkLabel(row, text="", image=avatar(s["email"], 34, s["name"][:1]))
            av.grid(row=0, column=1, rowspan=2, padx=(0, 12))
            name = s["name"] if len(s["name"]) <= 48 else s["name"][:47] + "…"
            lbl_name = ctk.CTkLabel(row, text=name, font=F["bold"], text_color=TEXT,
                                    anchor="w", height=20)
            lbl_name.grid(row=0, column=2, sticky="ew", pady=(8, 0))
            lbl_mail = ctk.CTkLabel(row, text=s["email"], font=F["small"], text_color=MUTED,
                                    anchor="w", height=18)
            lbl_mail.grid(row=1, column=2, sticky="ew", pady=(0, 8))
            lbl_n = ctk.CTkLabel(row, text=T("n_mails", n=len(s["ids"])), font=F["bold"],
                                 text_color=TEXT, width=90)
            lbl_n.grid(row=0, column=3, rowspan=2)
            lbl_m = ctk.CTkLabel(row, text=unsubscribe_method(s), font=F["small"],
                                 text_color=TEXT, fg_color=SELECTED, corner_radius=10,
                                 width=170, height=28)
            lbl_m.grid(row=0, column=4, rowspan=2, padx=(8, 14))

            def toggle(_e, v=var):
                if not self.busy:
                    v.set(not v.get())
                    self._selection_changed()

            for w in (row, av, lbl_name, lbl_mail, lbl_n, lbl_m):
                w.bind("<Button-1>", toggle)
                w.bind("<Enter>", lambda e, r=row: r.configure(fg_color=HOVER))
                w.bind("<Leave>", lambda e, r=row: r.configure(fg_color="transparent"))
        self._selection_changed()

    def _selected(self):
        return [self.senders[e] for e, v in self.checkvars.items() if v.get() and e in self.senders]

    def _selection_changed(self):
        n, tot = len(self._selected()), len(self.checkvars)
        self.count_lbl.configure(text=T("count_lbl", tot=tot, n=n) if tot else "")
        self.all_var.set(bool(tot) and n == tot)
        state = "normal" if n and not self.busy else "disabled"
        for b in (self.btn_unsub, self.btn_del, self.btn_both):
            b.configure(state=state)

    def _toggle_all(self):
        for v in self.checkvars.values():
            v.set(self.all_var.get())
        self._selection_changed()

    # ------------------------------------------------------------- utilità ---
    def _log(self, text):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _on_root_event(self, event):
        if event.widget is not self or not self.modal:
            return
        if event.type == tk.EventType.Unmap:
            self.modal.withdraw()
        elif event.type == tk.EventType.Map:
            self.modal.deiconify()
            self.modal.recenter()
            self.modal._grab()
        else:
            self.modal.recenter()

    def _poll(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "log":
                    self._log(data)
                elif kind == "progress":
                    done, total = data
                    self.progress.set(done / max(total, 1))
                elif kind == "senders":
                    self.senders, self.scanned = data, True
                    self._render_list()
                elif kind == "done":
                    self._set_busy(False)
                elif kind == "removed":
                    for email in data:
                        self.senders.pop(email, None)
                    self._render_list()
                elif kind == "accounts_changed":
                    self.current = data
                    self._update_header()
                elif kind == "logged_in":
                    service, email = data
                    if self.modal and hasattr(self.modal, "login_widgets"):
                        self.modal.close()
                    self.current, self.service = email, service
                    self.senders, self.scanned = {}, False
                    self._render_list()
                    self._update_header()
                    self._log(T("logged_in", email=email))
                elif kind == "login_error":
                    self._log(T("login_err_log", err=data))
                    if self.modal and hasattr(self.modal, "login_widgets"):
                        go, status, bar = self.modal.login_widgets
                        bar.stop()
                        bar.pack_forget()
                        go.configure(state="normal", text=T("retry") + "  ")
                        status.configure(text=T("login_failed"), text_color=DANGER)
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _set_busy(self, busy):
        self.busy = busy
        if busy:
            self.progress.configure(progress_color=ACCENT)
        state = "disabled" if busy else "normal"
        for w in (self.scan_btn, self.reset_btn, self.logout_btn, self.count_entry, self.all_cb):
            w.configure(state=state)
        self.scan_btn.configure(text=(T("scanning") if busy else T("scan")) + "  ")
        self._close_dropdown()
        self._selection_changed()

    def _ensure_service(self):
        if self.service is None:
            if not self.current:
                raise RuntimeError(T("need_account"))
            service, email = open_account(self.current)
            self.service = service
            if email != self.current:
                self.q.put(("accounts_changed", email))
            self.q.put(("log", T("connected", email=email)))

    def _thread(self, target):
        def wrapper():
            try:
                target()
            except Exception as e:
                self.q.put(("log", T("error", e=e)))
            finally:
                self.q.put(("done", None))
        self._set_busy(True)
        threading.Thread(target=wrapper, daemon=True).start()

    def quit_app(self):
        if self.busy:
            self.confirm(T("busy_title"), T("busy_text"), T("close"), self.destroy)
        else:
            self.destroy()

    # ------------------------------------------------------------ azioni ---
    def scan(self):
        if self.busy or not self.current:
            return
        try:
            limit = int(self.count_var.get().strip())
            if not 1 <= limit <= 100000:
                raise ValueError
        except ValueError:
            self.count_entry.configure(border_color=DANGER)
            self.after(1500, lambda: self.count_entry.configure(border_color=BORDER))
            self._log(T("bad_count"))
            return
        query = self.settings["query"] or DEFAULT_SETTINGS["query"]
        self.progress.set(0)

        def work():
            self._ensure_service()
            self.q.put(("log", T("searching", q=repr(query), n=limit)))
            ids = list_message_ids(self.service, query, limit)
            self.q.put(("log", T("found", n=len(ids))))
            headers = fetch_headers(self.service, ids,
                                    lambda d, t: self.q.put(("progress", (d, t))))
            senders = {}
            for mid in ids:  # dalla più recente
                h = headers.get(mid)
                if not h or "list-unsubscribe" not in h:
                    continue
                name, email = parseaddr(h.get("from", ""))
                email = email.lower()
                if not email:
                    continue
                s = senders.setdefault(email, {
                    "email": email, "name": name or email, "ids": [],
                    "unsub": h["list-unsubscribe"],
                    "unsub_post": h.get("list-unsubscribe-post", ""),
                })
                s["ids"].append(mid)
            self.q.put(("senders", senders))
            self.q.put(("log", T("senders_found", n=len(senders))))

        self._thread(work)

    def run_action(self, unsubscribe, delete):
        chosen = self._selected()
        if not chosen or self.busy:
            return
        what = []
        if unsubscribe:
            what.append(T("what_unsub"))
        if delete:
            what.append(T("what_delete"))
        title = T({(True, False): "unsub", (False, True): "delete",
                   (True, True): "both"}[(unsubscribe, delete)])
        self.confirm(title, T("confirm_q", what=T("and").join(what), n=len(chosen)),
                     title, lambda: self._do_action(chosen, unsubscribe, delete))

    def _do_action(self, chosen, unsubscribe, delete):
        self.progress.set(0)

        def work():
            self._ensure_service()
            removed = []
            for i, s in enumerate(chosen, 1):
                self.q.put(("progress", (i - 1, len(chosen))))
                parts = []
                if unsubscribe:
                    try:
                        parts.append(do_unsubscribe(self.service, s))
                    except Exception as e:
                        parts.append(T("r_unsub_fail", e=e))
                if delete:
                    try:
                        # tutte le mail del mittente, non solo quelle scansionate
                        ids = list_message_ids(self.service, f"from:{s['email']} -in:trash", 100000)
                        n = trash_messages(self.service, ids)
                        parts.append(T("r_trash", n=n))
                        if n == len(ids):
                            removed.append(s["email"])
                        else:
                            parts.append(T("r_not_moved", n=len(ids) - n))
                    except Exception as e:
                        parts.append(T("r_del_fail", e=e))
                self.q.put(("log", f"• {s['name']} <{s['email']}>: " + ", ".join(parts)))
            self.q.put(("progress", (len(chosen), len(chosen))))
            if removed:
                self.q.put(("removed", removed))
            self.q.put(("log", T("done")))

        self._thread(work)


if __name__ == "__main__":
    App().mainloop()
