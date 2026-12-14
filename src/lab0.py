"""Lab0 watch: read job posts for signs an oracle implementation is starting,
stuck, or short of people.

Same idea as match.py (logic here, words in config/lab0_rule.json), but it
reads the job DESCRIPTION too, not just the title, because the useful words
("coordinate with the system integrator", "e-invoicing") live in the body.

Signals, per posting:
  si_delivery_hire   an SI is hiring an implementation person for the platform
  client_manages_si  a company (not a consultancy) is hiring someone to manage
                     its SI or go-live -> a project is live right now
  einvoicing_rush    an e-invoicing + oracle role, "high" if it says immediate

And per board:
  si_hiring_surge    an SI has 3+ of those delivery roles open at once
                     -> more projects than people

Who is an SI and who is a client comes from the `kind` column in the boards
file. I set it by hand, same as I match sec companies by hand. If kind is
missing, a client_manages_si match goes to review instead of a hit.
"""
import html
import json
import re
from pathlib import Path

from src.match import _has, _norm_text

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config" / "lab0_rule.json"

HIT, REVIEW = "hit", "review"


def load_rule(path=DEFAULT_CONFIG):
    with open(path, encoding="utf-8") as fh:
        rule = json.load(fh)
    # clean the phrases the same way as the text, so "e-invoicing" == "e invoicing"
    for key, value in rule.items():
        if isinstance(value, list):
            rule[key] = [_norm_text(v) for v in value]
    return rule


def plain_text(raw):
    """Job board html (sometimes escaped twice) -> plain text with sentence breaks kept."""
    text = html.unescape(html.unescape(raw or ""))
    text = re.sub(r"(?i)<\s*(br|/p|/li|/div|/h[1-6])\s*/?>", ". ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _found(text, terms):
    return [t for t in terms if _has(text, t)]


def _snippet(raw_text, phrase, width=180):
    """The sentence the phrase sits in, so a person can check it in 5 seconds."""
    pattern = r"[\s\-]*".join(re.escape(w) for w in phrase.split())
    for sentence in re.split(r"(?<=[.!?;])\s+|\s*\.\s+", raw_text or ""):
        if re.search(pattern, sentence, re.I):
            sentence = sentence.strip()
            return sentence if len(sentence) <= width else sentence[: width - 3].rstrip() + "..."
    return ""


def classify_posting(posting, kind, rule):
    """Return a list of signal dicts for one posting (often empty).

    posting: {"title", "text", "source_url", ...}; kind: "si", "client" or "".
    """
    title = _norm_text(posting.get("title"))
    raw = posting.get("text") or ""
    body = _norm_text(posting.get("title", "") + " " + raw)
    kind = (kind or "").strip().lower()

    platforms = _found(body, rule["platform_terms"])
    if not platforms:
        return []  # every lab0 signal is about the platform, so nothing else counts

    signals = []

    def add(signal, label, matched, priority="medium"):
        quote_from = next((m for m in matched if m not in platforms), matched[0])
        signals.append({
            "signal": signal,
            "label": label,
            "priority": priority,
            "matched": matched,
            "snippet": _snippet(raw, quote_from) or _snippet(posting.get("title", ""), quote_from),
        })

    roles = _found(title, rule["delivery_role_terms"])
    not_delivery = _found(title, rule["not_delivery_title_words"])
    if kind == "si" and roles and not not_delivery:
        add("si_delivery_hire", HIT, platforms[:2] + roles[:1])

    manages = _found(body, rule["client_manages_si_terms"])
    if manages and kind != "si":
        add("client_manages_si", HIT if kind == "client" else REVIEW, platforms[:2] + manages)

    einv = _found(body, rule["einvoicing_terms"])
    if einv:
        details = _found(body, rule["einvoicing_detail_terms"])
        urgent = _found(body, rule["urgency_terms"])
        add("einvoicing_rush", HIT, platforms[:2] + einv + details + urgent,
            priority="high" if urgent else "medium")

    return signals


def classify_board(postings, kind, rule):
    """Signals for one board: every posting's signals, plus a surge if an SI has
    surge_min_roles or more delivery roles open at once."""
    found = []
    delivery = 0
    for p in postings:
        for s in classify_posting(p, kind, rule):
            found.append({**s, "title": p.get("title", ""), "source_url": p.get("source_url", "")})
            if s["signal"] == "si_delivery_hire":
                delivery += 1
    if (kind or "").strip().lower() == "si" and delivery >= int(rule.get("surge_min_roles", 3)):
        found.append({
            "signal": "si_hiring_surge", "label": HIT, "priority": "high",
            "matched": [f"{delivery} open delivery roles"], "snippet": "",
            "title": f"{delivery} oracle implementation roles open", "source_url": "",
        })
    return found
