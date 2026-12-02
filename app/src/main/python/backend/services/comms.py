"""
Communication: Email (IMAP read/search, SMTP send) and SMS/Contacts via native Android APIs.

Email setup (Gmail): enable 2-Step Verification, create an "App Password"
(https://myaccount.google.com/apppasswords) and put it into .env as EMAIL_APP_PASSWORD.
Sending email/SMS always requires the user's confirmation in the app.
"""
import email
import imaplib
import smtplib
import ssl
from email.header import decode_header
from email.message import EmailMessage
from email.utils import parsedate_to_datetime

from ..config import env
from . import android_native


class CommsError(Exception):
    pass


def _cfg():
    addr, pw = env("EMAIL_ADDRESS"), env("EMAIL_APP_PASSWORD")
    if not addr or not pw:
        raise CommsError(".env ফাইলে EMAIL_ADDRESS এবং EMAIL_APP_PASSWORD দিন (README দেখুন)")
    return addr, pw


def _dec(value):
    if not value:
        return ""
    parts = []
    for text, enc in decode_header(value):
        if isinstance(text, bytes):
            parts.append(text.decode(enc or "utf-8", errors="replace"))
        else:
            parts.append(text)
    return "".join(parts)


def _body(msg):
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition")):
                return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="replace")
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                import re
                html = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", errors="replace")
                return re.sub(r"<[^>]+>", " ", html)
        return ""
    return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", errors="replace")


def list_emails(query: str = None, limit: int = 15, folder: str = "INBOX"):
    addr, pw = _cfg()
    try:
        M = imaplib.IMAP4_SSL(env("EMAIL_IMAP_HOST", "imap.gmail.com"))
        M.login(addr, pw)
    except (imaplib.IMAP4.error, OSError) as e:
        raise CommsError(f"ইমেইল লগইন ব্যর্থ: {e}")
    try:
        M.select(folder, readonly=True)
        if query:
            typ, data = M.search("UTF-8", "TEXT", f'"{query}"'.encode()) if any(ord(c) > 127 for c in query) \
                else M.search(None, "TEXT", f'"{query}"')
        else:
            typ, data = M.search(None, "ALL")
        ids = data[0].split()[-limit:][::-1]
        out = []
        for i in ids:
            typ, msgdata = M.fetch(i, "(RFC822)")
            msg = email.message_from_bytes(msgdata[0][1])
            try:
                date = parsedate_to_datetime(msg.get("Date")).isoformat()
            except Exception:
                date = msg.get("Date", "")
            out.append({"id": i.decode(), "from": _dec(msg.get("From")), "subject": _dec(msg.get("Subject")),
                        "date": date, "body": _body(msg)[:4000]})
        return out
    finally:
        try:
            M.logout()
        except Exception:
            pass


def send_email(to: str, subject: str, body: str):
    addr, pw = _cfg()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = addr, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL(env("EMAIL_SMTP_HOST", "smtp.gmail.com"), int(env("EMAIL_SMTP_PORT", "465")),
                              context=ssl.create_default_context(), timeout=30) as s:
            s.login(addr, pw)
            s.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        raise CommsError(f"ইমেইল পাঠানো যায়নি: {e}")
    return f"{to} ঠিকানায় ইমেইল পাঠানো হয়েছে"


# ---------- SMS / Contacts (Android native APIs) ----------
def sms_list(limit=20):
    return android_native.sms_list(limit) or []


def sms_send(number: str, text: str):
    android_native.sms_send(number, text)
    return f"{number} নম্বরে SMS পাঠানো হয়েছে"


def contact_search(q: str):
    q = (q or "").lower()
    items = android_native.contacts() or []
    return [c for c in items if q in (c.get("name", "").lower() + " " + c.get("number", ""))][:30]
