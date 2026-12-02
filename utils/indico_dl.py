#!/usr/bin/env python3
"""Download attachments from an Indico category via the export API."""
import os, re, sys, time, pathlib, requests

BASE = "https://indico.cern.ch"
CATEG = sys.argv[1] if len(sys.argv) > 1 else "1732"
FROM, TO = (sys.argv[2], sys.argv[3]) if len(sys.argv) > 3 else ("2024-01-01", "2026-12-31")
EXTS = {".pdf" }          # set to None to grab everything
OUT = pathlib.Path("indico_downloads")

s = requests.Session()
s.headers["Authorization"] = f"Bearer {os.environ['INDICO_TOKEN']}"

def safe(name): return re.sub(r'[^\w.\- ]+', '_', name)[:120].strip()

def attachments(obj):
    for folder in obj.get("folders", []):
        for a in folder.get("attachments", []):
            if a.get("type") == "file" and a.get("download_url"):
                yield a

r = s.get(f"{BASE}/export/categ/{CATEG}.json",
          params={"from": FROM, "to": TO, "detail": "subcontributions"}, timeout=120)
r.raise_for_status()
events = r.json()["results"]
print(f"{len(events)} events")

for ev in events:
    evdir = OUT / f"{ev['startDate']['date']}_{ev['id']}_{safe(ev['title'])}"
    items = [(None, a) for a in attachments(ev)]
    for c in ev.get("contributions", []):
        items += [(c, a) for a in attachments(c)]
        for sc in c.get("subContributions", []):
            items += [(sc, a) for a in attachments(sc)]
    for owner, a in items:
        fn = a["filename"]
        if EXTS and pathlib.Path(fn).suffix.lower() not in EXTS:
            continue
        prefix = safe(owner["title"])[:60] + "__" if owner else ""
        dest = evdir / (prefix + safe(fn))
        if dest.exists():
            continue                                # makes reruns resumable
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = a["download_url"]
        url = url if url.startswith("http") else BASE + url
        with s.get(url, stream=True, timeout=300) as resp:
            if resp.status_code != 200:
                print("SKIP", resp.status_code, url); continue
            with open(dest, "wb") as f:
                for chunk in resp.iter_content(1 << 20): f.write(chunk)
        print("OK", dest)
        time.sleep(0.5)                             # be polite to CERN's servers
        
