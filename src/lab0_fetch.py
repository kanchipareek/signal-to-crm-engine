"""Job postings WITH their description text, for the lab0 watch.

fetch.py only keeps titles, which is all the gtm-hire rule needs. The lab0
signals live in the job body, so this asks the same public apis for the
description too. The parse_* functions take the api's json, so the tests
run them on saved files with no network.

Descriptions come from greenhouse (?content=true), ashby (descriptionPlain)
and lever (descriptionPlain + lists). Workable and careers pages fall back to
the title only, so their body-based signals won't fire yet.
"""
import json
from pathlib import Path

from src.fetch import API, ASHBY_API, LEVER_API, FetchError, _get, _web, fetch_postings
from src.lab0 import plain_text


def parse_greenhouse(data):
    return [{
        "external_id": str(job["id"]),
        "title": job.get("title", ""),
        "source_url": job.get("absolute_url", ""),
        "text": plain_text(job.get("content", "")),
    } for job in data.get("jobs", [])]


def parse_ashby(data):
    return [{
        "external_id": str(job["id"]),
        "title": (job.get("title") or "").strip(),
        "source_url": job.get("jobUrl", ""),
        "text": job.get("descriptionPlain") or plain_text(job.get("descriptionHtml", "")),
    } for job in data.get("jobs", []) if job.get("isListed") is not False]


def parse_lever(data):
    out = []
    for job in data:
        parts = [job.get("descriptionPlain") or ""]
        for block in job.get("lists") or []:
            parts.append((block.get("text") or "") + ". " + plain_text(block.get("content", "")))
        parts.append(job.get("additionalPlain") or "")
        out.append({
            "external_id": str(job["id"]),
            "title": (job.get("text") or "").strip(),
            "source_url": job.get("hostedUrl", ""),
            "text": " ".join(p for p in parts if p).strip(),
        })
    return out


PARSERS = {"greenhouse": parse_greenhouse, "ashby": parse_ashby, "lever": parse_lever}


def fetch_with_text(source, token):
    """Live fetch. Same sources as fetch.py; text is '' where I can't get the body."""
    if source == "greenhouse":
        return parse_greenhouse(json.loads(_get(API.format(token=token) + "?content=true")))
    if source == "ashby":
        return parse_ashby(json.loads(_get(ASHBY_API.format(token=token)).decode("utf-8")))
    if source == "lever":
        status, _, text = _web(LEVER_API.format(token=token), limit=50_000_000)
        if status != 200:
            raise FetchError(f"lever board {token}: http {status}")
        return parse_lever(json.loads(text or "[]"))
    return [{**p, "text": ""} for p in fetch_postings(source, token)]


def load_fixture(folder, source, token):
    """Offline: read <folder>/<source>-<token>.json, saved in the api's own shape."""
    path = Path(folder) / f"{source}-{token}.json"
    if source not in PARSERS:
        raise FetchError(f"no offline parser for {source}")
    return PARSERS[source](json.loads(path.read_text(encoding="utf-8")))
