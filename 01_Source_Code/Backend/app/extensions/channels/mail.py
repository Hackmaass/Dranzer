"""Mail that citizens write. Gmail is read over IMAP and answered over SMTP, in the same conversation.

Only mail to the address in EMAIL_INTAKE_TO is opened, so a private inbox stays private. Nothing is marked as read, moved or
deleted. Mail from machines (newsletters, "out of office", our own) is never answered, or two machines would write for ever.
"""

from __future__ import annotations

import base64
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr
from html import unescape
import imaplib
import logging
import re
import threading

from app.config import Settings
from app.db import DatabaseRepository
from app.extensions import messages, store
from app.extensions.channels import Message, receive

logger = logging.getLogger(__name__)
PLACE = "channel_mail"  # Kind in the store: how far the inbox was read.
EVERY = 20.0  # Seconds.
_BIGGEST = 15_000_000
_QUOTE = re.compile(
    r"^\s*(?:>|-{2,}\s*(?:Original|Forwarded) |On\b.{0,300}\bwrote:\s*$|From:\s.+@|.{0,200}<[^>\s]+@[^>\s]+>.{0,60}:\s*$)", re.IGNORECASE)
_MACHINE = re.compile(r"^(?:no-?reply|do-?not-?reply|mailer-daemon|postmaster|bounces?|notifications?)\b", re.IGNORECASE)


def words_of(mail: EmailMessage) -> str:
    """What the person wrote now, without the older mails below it."""
    part = mail.get_body(preferencelist=("plain", "html"))
    text = part.get_content() if part else ""
    if part and part.get_content_subtype() == "html":
        text = re.sub(r"(?is)<(style|script|blockquote)\b.*?</\1>", " ", text)
        text = unescape(re.sub(r"<[^<>]{0,2000}>", " ", re.sub(r"(?i)<(?:br|/p|/div)\b[^<>]{0,200}>", "\n", text)))
    text = re.sub(r"(?m)^(On\b.{0,200})\n(.{0,80}\bwrote:[ \t]*)$", r"\1 \2", text.replace("\r", ""))  # Gmail breaks this line in two.
    kept: list[str] = []
    for line in text.split("\n"):
        if _QUOTE.match(line) or line.rstrip() == "--":
            break
        kept.append(line)
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
    subject = " ".join(str(mail.get("Subject", "")).split())
    if subject and not re.match(r"(?i)(re|fwd?)\s*:", subject) and subject.lower() not in text.lower():
        text = f"{subject}. {text}".strip()
    return text[:4000]


def is_for_us(cfg: Settings, mail: EmailMessage) -> bool:
    wanted = cfg.email_intake_to.strip().lower()
    headers = [str(value) for name in ("To", "Cc", "Delivered-To") for value in mail.get_all(name, [])]
    return wanted in {address.lower() for _, address in getaddresses(headers)}


def is_from_a_person(cfg: Settings, mail: EmailMessage) -> bool:
    sender = parseaddr(str(mail.get("From", "")))[1].lower()
    if "@" not in sender or _MACHINE.match(sender):
        return False
    ours = {cfg.gmail_address, cfg.email_intake_to, cfg.work_order_email_to, *messages._listed(cfg.supervisor_emails)}
    if sender in {address.strip().lower() for address in ours}:
        return False
    if str(mail.get("Auto-Submitted", "no")).strip().lower() != "no" or str(mail.get("Return-Path", "")).strip() == "<>":
        return False
    if mail.get("List-Id") or mail.get("List-Unsubscribe") or str(mail.get("Precedence", "")).strip().lower() in ("bulk", "list", "junk"):
        return False
    checked = str(next(iter(mail.get_all("Authentication-Results", [])), ""))  # The first one is Gmail's own.
    return "dmarc=fail" not in checked.lower()


def answer(repo: DatabaseRepository, cfg: Settings, mail: EmailMessage) -> bool:
    """Read one mail and write back. False: it is none of ours."""
    if not (is_for_us(cfg, mail) and is_from_a_person(cfg, mail)):
        return False
    name, sender = parseaddr(str(mail["From"]))
    id = str(mail.get("Message-ID", "")).strip() or f"{sender}|{mail.get('Date', '')}"
    photo, sound, sound_type = b"", "", ""
    for part in mail.walk():
        kind, data = part.get_content_maintype(), None
        if kind == "image" and not photo and (data := part.get_payload(decode=True)) and len(data) > 10_000:  # Not a small logo.
            photo = data
        elif kind == "audio" and not sound and (data := part.get_payload(decode=True)):
            sound, sound_type = base64.b64encode(data).decode(), part.get_content_type()
    text = words_of(mail)
    if sound and len(sound) > 8_000_000 or text or photo:
        sound = ""
    reply = receive(repo, cfg, Message(
        way="email", sender=sender, id=id, text=text, name=name, photo=photo, audio=sound, audio_type=sound_type))
    if not reply:
        return True
    subject = " ".join(str(mail.get("Subject", "")).split()) or "Takrarsathi"
    before = " ".join(str(mail.get("References", "")).split())
    outcome = messages._mail(
        cfg, sender, subject if subject.lower().startswith("re:") else f"Re: {subject}"[:200], reply.text, f"reply-{id}",
        headers={"In-Reply-To": id, "References": f"{before} {id}".strip()[-900:], "Auto-Submitted": "auto-replied",
                 "Reply-To": cfg.email_intake_to.strip()},
    )
    if outcome != messages.SENT:
        logger.error("The answer to a mail did not go out (%s)", outcome)
    return True


def read_new(repo: DatabaseRepository, cfg: Settings) -> int:
    """Every mail since the last look, oldest first. The first look only notes where the inbox ends."""
    count = 0
    with imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=30) as gmail:
        gmail.login(cfg.gmail_address.strip(), cfg.gmail_app_password.replace(" ", ""))
        gmail.select("INBOX", readonly=True)
        valid = str((gmail.response("UIDVALIDITY")[1] or [b""])[0])
        key, row = cfg.email_intake_to.strip().lower(), None
        row = store.get(repo, PLACE, key)
        found = [int(uid) for uid in (gmail.uid("SEARCH", None, "ALL" if not row else f"UID {row['data']['uid'] + 1}:*")[1][0] or b"").split()]
        if not row or row["data"]["valid"] != valid:
            everything = found if not row else [int(uid) for uid in (gmail.uid("SEARCH", None, "ALL")[1][0] or b"").split()]
            store.put(repo, PLACE, key, {"valid": valid, "uid": max(everything, default=0)})
            return 0
        for uid in sorted(uid for uid in found if uid > row["data"]["uid"]):  # "9:*" also gives the last one when it is 8.
            try:
                count += _open(repo, cfg, gmail, uid)
            except (imaplib.IMAP4.abort, OSError):
                raise  # The line is down. This mail is read at the next look.
            except Exception as exc:
                logger.error("A mail could not be read (%s)", type(exc).__name__)
            store.put(repo, PLACE, key, {"valid": valid, "uid": uid})
    return count


def _open(repo: DatabaseRepository, cfg: Settings, gmail: imaplib.IMAP4_SSL, uid: int) -> bool:
    def fetch(what: str) -> tuple[bytes, bytes]:
        parts = gmail.uid("FETCH", str(uid), what)[1]
        return next((part for part in parts if isinstance(part, tuple)), (b"", b""))

    size, head = fetch("(RFC822.SIZE BODY.PEEK[HEADER])")
    letter = message_from_bytes(head, policy=policy.default)
    if not (is_for_us(cfg, letter) and is_from_a_person(cfg, letter)):
        return False  # Its text is never fetched.
    bytes_in_all = re.search(rb"RFC822\.SIZE (\d+)", size)
    if bytes_in_all and int(bytes_in_all[1]) > _BIGGEST:
        logger.warning("A mail was too large to read.")
        return False
    return answer(repo, cfg, message_from_bytes(fetch("(BODY.PEEK[])")[1], policy=policy.default))


def watch(repo: DatabaseRepository, cfg: Settings, stop: threading.Event) -> threading.Thread:
    def look() -> None:
        pause = EVERY
        while not stop.wait(pause):
            try:
                read_new(repo, cfg)
                pause = EVERY
            except Exception as exc:
                pause = min(pause * 2, 600)  # A wrong password must not knock at Gmail's door three times a minute.
                logger.error("The inbox could not be read (%s). Next try in %d seconds.", type(exc).__name__, pause)

    thread = threading.Thread(target=look, name="mail", daemon=True)
    thread.start()
    return thread
