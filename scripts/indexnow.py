#!/usr/bin/env python3
"""IndexNow: submit only changed canonical, already deployed public HTML URLs.

Dry run is the default. Explicit --submit performs a live ownership and content
verification before sending one IndexNow request. No credentials, private URLs,
Markdown duplicate representations, or automatic daily resubmissions.
"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
HOST = "www.lambertgroup.net"
ORIGIN = "https://" + HOST
ENDPOINT = "https://api.indexnow.org/indexnow"
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
KEY_PATH = "3799d45b6338458eb24c0d0d6973d31a.txt"

def read_key() -> str:
    key = (ROOT / KEY_PATH).read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[a-f0-9]{32}", key) or KEY_PATH != key + ".txt":
        raise ValueError("Invalid IndexNow public ownership key")
    return key

def canonical_urls():
    return {e.text for e in ET.parse(ROOT / "sitemap.xml").findall(".//" + NS + "loc")}

def make_payload(urls):
    allowed = canonical_urls()
    unique = list(dict.fromkeys(urls))
    if not unique or any(u not in allowed or urlsplit(u).netloc != HOST or urlsplit(u).scheme != "https" for u in unique):
        raise ValueError("Only exact canonical HTML URLs from the public sitemap may be submitted.")
    key = read_key()
    return {"host": HOST, "key": key, "keyLocation": ORIGIN + "/" + KEY_PATH, "urlList": unique}

def fetch_live(url):
    request = Request(url, headers={"User-Agent": "Lambert-Group-Release-Verification/1.0"})
    with urlopen(request, timeout=20) as response:
        if response.status != 200 or response.geturl() != url:
            raise ValueError(f"Expected HTTP 200 at exact live canonical URL: {url}")
        return response.read()

def local_path(url):
    path = urlsplit(url).path.lstrip("/")
    if not path or path.endswith("/"):
        path += "index.html"
    return ROOT / path

def verify_deployed(payload):
    key = fetch_live(payload["keyLocation"]).decode("utf-8").strip()
    if key != payload["key"]:
        raise ValueError("IndexNow ownership file is not live or differs from candidate.")
    for url in payload["urlList"]:
        if fetch_live(url) != local_path(url).read_bytes():
            raise ValueError(f"Live page is not byte-identical to verified local source: {url}")

def submit(payload):
    verify_deployed(payload)
    request = Request(ENDPOINT, data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json; charset=utf-8",
                               "User-Agent": "Lambert-Group-IndexNow/1.0"}, method="POST")
    try:
        with urlopen(request, timeout=30) as response:
            if response.status not in (200, 202):
                raise ValueError(f"Unexpected IndexNow response: {response.status}")
            print(f"IndexNow HTTP {response.status}: received (not proof of indexing).")
    except HTTPError as exc:
        raise SystemExit(f"IndexNow HTTP {exc.code}: submission not confirmed; review before retrying.") from exc

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("urls", nargs="*", help="Only genuinely changed canonical public HTML URLs.")
    ap.add_argument("--submit", action="store_true", help="Send after deployed content and ownership checks.")
    ap.add_argument("--check", action="store_true", help="Offline config check; no submission.")
    args = ap.parse_args()
    if args.check:
        if args.submit or args.urls:
            ap.error("--check must be used on its own")
        payload = make_payload(sorted(canonical_urls()))
        assert len(payload["urlList"]) > 0
        try:
            make_payload([ORIGIN + "/private.md"])
        except ValueError:
            pass
        else:
            raise AssertionError("Noncanonical URL was accepted")
        print("PASS: IndexNow key, canonical URL allowlist and rejection check; offline only.")
        return
    if not args.urls:
        ap.error("Provide changed canonical HTML URLs; no blanket submission.")
    payload = make_payload(args.urls)
    if args.submit:
        submit(payload)
    else:
        print("DRY RUN: no request sent. Would submit only:")
        print("\n".join(payload["urlList"]))

if __name__ == "__main__":
    main()
