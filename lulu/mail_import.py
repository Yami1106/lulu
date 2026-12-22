"""Import mail exported from Outlook (.pst) into Lulu's style data, with protected work removed.

  lulu style import-pst "mail data/sent.pst" "mail data/inbox.pst"

What happens (nothing is printed or sent anywhere; only counts are reported):
  - Mail the owner SENT becomes examples of their voice (label "mine").
  - Other people's mail (received, or quoted inside a conversation) becomes general human tone
    (label "human": trained under its own instruction, never used as the owner's voice). Newsletters, notifications and no-reply mail are dropped.
  - Protected work is removed in three layers, deliberately over-inclusive:
      1. keyword: protected keywords anywhere in subject, folder, people, or body;
      2. people:  everyone (except the owner) on a matching email is a protected contact, and so is
                  their organisation's domain unless it's a common one; all their mail is dropped;
      3. thread:  every message in the same conversation as a dropped one is dropped.
  - Quoted messages are cut out of the mail around them and each goes to whoever wrote it
    (split_quoted): the owner's become "mine", everyone else's "human".
  - Email addresses and phone numbers in the text are replaced by [email] / [phone].
  - Everything imported is local-only: it is never sent to an outside AI service (only to the
    owner's own local model), and it is stored only in data/style (git-ignored) and the vault.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from . import confidential, persona, style

SOURCE = "mail-pst"
SENT = style.STYLE_DIR / "sent_mail.jsonl"        # the mail items alone (mine + human): what the vault carries to the server
REPORT = style.STYLE_DIR / "mail_import_report.json"
COMMON_DOMAINS = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com",
                  "yahoo.com", "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com", "msn.com"}
SKIP_FOLDERS = re.compile(r"deleted|junk|spam|trash|drafts|outbox|calendar|contacts|tasks|notes|journal|rss|"
                          r"sync issues|conversation history|conflicts|local failures|server failures", re.I)
NOREPLY = re.compile(r"no-?reply|do-?not-?reply|notifications?@|mailer-daemon|postmaster|bounce|newsletter|"
                     r"news@|updates?@|alerts?@|marketing|digest@|info@|support@|hello@|team@", re.I)
BULK_HEADERS = re.compile(r"^(list-unsubscribe|list-id|precedence:\s*(bulk|list|junk)|auto-submitted:\s*auto|"
                          r"x-auto-response-suppress|x-campaign|x-mailchimp|feedback-id)", re.I | re.M)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
PHONE = re.compile(r"(?<!\d)(\+?\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
SMTP = re.compile(r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")


# ---------------------------------------------------------------- reading the .pst (pypff)
def _props(record_set) -> dict[int, str]:
    out = {}
    for i in range(record_set.number_of_entries):
        e = record_set.get_entry(i)
        try:
            v = e.data_as_string
        except Exception:
            continue
        if v:
            out[e.entry_type] = v
    return out


def _addr(p: dict[int, str], *keys: int) -> str:
    for k in keys:
        v = (p.get(k) or "").strip().lower()
        if SMTP.match(v):
            return v
    return ""


def _fields(m, folder: str) -> dict:
    p = _props(m.get_record_set(0)) if m.number_of_record_sets else {}
    sender = _addr(p, 0x5D01, 0x0C1F, 0x0065, 0x5D02)
    recips = []
    try:
        rs = m.recipients                       # one record set per recipient
        for i in range(rs.number_of_record_sets):
            a = _addr(_props(rs.get_record_set(i)), 0x39FE, 0x5FE5, 0x3003, 0x5FF7)
            if a:
                recips.append(a)
    except Exception:
        pass
    def part(name):                    # some messages raise instead of returning None for a missing body
        try:
            return getattr(m, name) or b""
        except Exception:
            return b""
    body = ""
    if (plain := part("plain_text_body")):
        try:
            body = plain.decode("utf-8")
        except UnicodeDecodeError:
            body = plain.decode("cp1252", "replace")
    elif (html_b := part("html_body")):
        body = style._html_to_text(html_b.decode("utf-8", "replace"))
    elif (rtf := part("rtf_body")):
        try:
            from striprtf.striprtf import rtf_to_text
            body = rtf_to_text(rtf.decode("latin-1", "replace"))
        except Exception:
            body = ""
    ci = m.conversation_index or b""
    return {"folder": folder, "subject": m.subject or "", "topic": (m.conversation_topic or "").strip().lower(),
            "thread": ci[:22].hex() if len(ci) >= 22 else "", "sender": sender,
            "sender_name": m.sender_name or "", "recipients": recips,
            "names": " ".join(filter(None, [p.get(0x0E04), p.get(0x0E03)])),
            "headers": m.transport_headers or "",
            "date": (m.client_submit_time or m.delivery_time).date().isoformat()
                    if (m.client_submit_time or m.delivery_time) else "",
            "body": body[:40000]}


def read_pst(path: Path) -> tuple[list[dict], Counter]:
    try:
        import pypff
    except ImportError:
        raise SystemExit("Reading .pst files needs: pip install libpff-python")
    f = pypff.file()
    try:
        f.open(str(path))
    except OSError as e:
        if "locked" in str(e) or "another process" in str(e):
            raise SystemExit(f"{path.name} is open in another program (probably Outlook). "
                             "Close Outlook (or remove this data file from it) and try again.")
        raise
    msgs, skipped = [], Counter()

    def walk(folder, trail):
        name = folder.name or ""
        here = f"{trail}/{name}" if name else trail
        if name and SKIP_FOLDERS.search(name):
            skipped["skipped folder (deleted/junk/drafts/calendar...)"] += folder.number_of_sub_messages
            return
        for i in range(folder.number_of_sub_messages):
            try:
                msgs.append(_fields(folder.get_sub_message(i), here))
            except Exception:
                skipped["unreadable message"] += 1
        for i in range(folder.number_of_sub_folders):
            walk(folder.get_sub_folder(i), here)
    walk(f.get_root_folder(), "")
    f.close()
    return msgs, skipped


# ---------------------------------------------------------------- deciding what to keep (pure; tested)
def _domain(a: str) -> str:
    return a.rsplit("@", 1)[-1] if "@" in a else ""


def _people(m: dict, mine: set[str]) -> set[str]:
    return {a for a in [m["sender"], *m["recipients"]] if a and a not in mine}


def protected_people(msgs: list[dict], hit: list[bool], mine: set[str]) -> set[str]:
    return set().union(*[_people(m, mine) for m, h in zip(msgs, hit) if h]) if any(hit) else set()


def protected_filter(msgs: list[dict], mine: set[str]) -> tuple[list[bool], Counter]:
    """Which messages are protected work: keyword hits, then their people/domains, then their threads."""
    why = Counter()
    hit = [confidential.is_confidential(" ".join([m["folder"], m["subject"], m["topic"], m["sender"],
                                                  m["sender_name"], " ".join(m["recipients"]), m["names"],
                                                  m["body"]])) for m in msgs]
    why["protected: keyword"] = sum(hit)
    people = protected_people(msgs, hit, mine)
    common = COMMON_DOMAINS | {d.lower() for d in persona._load().get("style", {}).get("common_domains", [])}
    domains = {_domain(a) for a in people} - common - {""}
    threads = {m["thread"] for m, h in zip(msgs, hit) if h and m["thread"]}
    topics = {m["topic"] for m, h in zip(msgs, hit) if h and m["topic"]}
    for i, m in enumerate(msgs):                       # layer 2: people and their organisations
        if not hit[i] and (_people(m, mine) & people or {_domain(a) for a in _people(m, mine)} & domains):
            hit[i] = True
            why["protected: same people/organisation"] += 1
            threads.add(m["thread"]) if m["thread"] else None
            topics.add(m["topic"]) if m["topic"] else None
    for i, m in enumerate(msgs):                       # layer 3: whole conversations
        if not hit[i] and ((m["thread"] and m["thread"] in threads) or (m["topic"] and m["topic"] in topics)):
            hit[i] = True
            why["protected: same conversation"] += 1
    return hit, why


def redact(text: str) -> str:
    return PHONE.sub("[phone]", EMAIL.sub("[email]", text))


# "From: X <a@b> / Sent: ... / To: ... / Subject: ..." above a quoted message, with or without blank lines between
QUOTE_HEAD = re.compile(r"^[ \t]*\*?From:.+\n\s*\*?(?:Sent|Date):.+(?:\n\s*\*?(?:To|Cc|Bcc|Subject|Importance|Attachments?):.*)*", re.M)
SUBJECT = re.compile(r"^\s*\*?Subject:\*?\s*(.+)$", re.M)


def _key(text: str) -> str:
    return re.sub(r"\W+", "", text.lower())[:80]


def split_quoted(msgs: list[dict], protected: list[bool], mine: set[str]) -> list[dict]:
    """Messages found quoted inside conversations, each with its real writer. Skips any whose quoted
    header names someone from a protected message, or someone at a protected organisation."""
    people, out = protected_people(msgs, protected, mine) - mine, []
    common = COMMON_DOMAINS | {d.lower() for d in persona._load().get("style", {}).get("common_domains", [])}
    # Everyone on a dropped message counts here; the owner's own domain is shared, so it isn't an organisation.
    domains = {_domain(a) for a in people} - common - {_domain(a) for a in mine} - {""}
    for m, prot in zip(msgs, protected):
        if prot:
            continue
        heads = list(QUOTE_HEAD.finditer(m["body"].replace("\r\n", "\n")))
        body = m["body"].replace("\r\n", "\n")
        for h, nxt in zip(heads, [*heads[1:], None]):
            head = h.group(0)
            addrs = [a.group(0).lower() for a in EMAIL.finditer(head)]
            first = EMAIL.search(head.strip().split("\n")[0])
            if not first or set(addrs) & people or {_domain(a) for a in addrs} & domains:
                continue
            subj = SUBJECT.search(head)
            out.append({**m, "sender": first.group(0).lower(), "recipients": [a for a in addrs if a not in mine],
                        "headers": "", "subject": subj.group(1).strip() if subj else m["subject"],
                        "body": body[h.end():nxt.start() if nxt else None]})
    return out


def build_items(msgs: list[dict], protected: list[bool], mine: set[str]) -> tuple[list[dict], Counter]:
    items, why = [], Counter()
    for m, prot in zip(msgs, protected):
        if prot:
            continue
        own = m["sender"] in mine or (not m["sender"] and "sent" in m["folder"].lower())
        if not own and (NOREPLY.search(m["sender"]) or BULK_HEADERS.search(m["headers"]) or not m["sender"]):
            why["newsletter / automated / no-reply"] += 1
            continue
        text = redact(style.clean_email_body(m["body"]))
        text = re.sub(r"(?<=\w)\ufffd(?=\w)", "'", text)          # characters Outlook lost: don?t, and odd spaces
        text = re.sub(r"[ \t]*\ufffd+[ \t]*", " ", text)
        words = len(text.split())
        if words < (5 if own else 12) or words > 1500:
            why["too short / too long"] += 1
            continue
        if confidential.is_confidential(text):          # belt and braces after cleanup
            why["protected: keyword after cleanup"] += 1
            continue
        to = ", ".join(m["recipients"])
        items.append({"id": hashlib.sha256(text.encode()).hexdigest()[:16], "source": SOURCE, "kind": "email",
                      "label": "mine" if own else "human", "local_only": True,
                      "audience": style._audience(to, text), "subject": redact(m["subject"]),
                      "to_domain": _domain(m["recipients"][0]) if m["recipients"] else "",
                      "thread": hashlib.sha256(m["thread"].encode()).hexdigest()[:12] if m["thread"] else "",
                      "date": m["date"], "words": words, "text": text})
    return items, why


def import_pst(paths: list[str | Path]) -> dict:
    mine = set(style._settings()["my_addresses"])
    if not mine:
        raise SystemExit("Add your email addresses under style.my_addresses in data/private.yaml first.")
    msgs, why = [], Counter()
    for p in paths:
        got, skipped = read_pst(Path(p))
        msgs += got
        why.update(skipped)
    protected, pwhy = protected_filter(msgs, mine)
    why.update(pwhy)
    new, bwhy = build_items(msgs, protected, mine)
    why.update(bwhy)
    have = {_key(i["text"]) for i in new}
    quoted, _ = build_items(got := split_quoted(msgs, protected, mine), [False] * len(got), mine)
    recovered = []
    for i in quoted:
        if _key(i["text"]) not in have:
            have.add(_key(i["text"]))
            recovered.append(i)
    new += recovered
    items = [i for i in style._load_corpus() if i.get("source") != SOURCE]     # rebuilt each time
    before = len(items)
    style._add(items, new)
    style._save_corpus(items)
    sent = [i for i in style._load_corpus() if i["source"] == SOURCE]
    SENT.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in sent), encoding="utf-8")
    result = {"mail_file": len(sent), "quoted_blocks_found": len(got),
              "added_from_quotes": dict(Counter(i["label"] for i in recovered)), "messages_read": len(msgs), "kept_your_writing": sum(i["label"] == "mine" for i in new),
              "kept_human_tone": sum(i["label"] == "human" for i in new),
              "duplicates": len(new) - (len(items) - before), "dropped": dict(why)}
    style.STYLE_DIR.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(result, indent=2), encoding="utf-8")      # counts only, no content
    return result
# Cups_Y1106
