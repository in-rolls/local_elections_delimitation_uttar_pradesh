#!/usr/bin/env python3
"""Discover and download Uttar Pradesh Extraordinary Gazette Gram Panchayat
reorganization (संशोधित स्थिति / पुनर्गठन / Amendment) notifications from
archive.org (Directorate of Panchayati Raj, 2020-2025).
"""

import csv
import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = REPO_ROOT / "data" / "raw" / "gazettes"
MANIFEST_CSV = RAW_DIR / "acquisition_manifest.csv"

QUERY = (
    "identifier:in.gazette.uttarpradesh.* AND "
    '("Directorate of Panchayati Raj" OR "Panchayati Raj")'
)


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())


def discover_items() -> list[dict]:
    url = (
        "https://archive.org/advancedsearch.php?q="
        + urllib.parse.quote(QUERY)
        + "&fl[]=identifier,date,title,description&sort[]=date+asc&rows=500&output=json"
    )
    docs = fetch_json(url).get("response", {}).get("docs", [])
    items = []
    for doc in docs:
        desc = doc.get("description", "")
        if isinstance(desc, list):
            desc = " ".join(desc)
        low = desc.lower()
        # Exclude generic service rules.
        if any(
            k in low
            for k in (
                "संशोधित स्थिति",
                "पुनर्गठन",
                "amendment in the notification",
                "amendment in the previous status",
                "gram panchayats of",
                "ग्राम पंचायतों की",
            )
        ):
            items.append(
                {
                    "identifier": doc["identifier"],
                    "date": (doc.get("date") or "")[:10],
                    "title": (doc.get("title") or "").strip(),
                    "description": " ".join(desc.split())[:500],
                }
            )
    return items


def download_one(item: dict) -> dict:
    ident = item["identifier"]
    meta = fetch_json(f"https://archive.org/metadata/{ident}/files")
    pdfs = [
        f["name"] for f in meta.get("result", []) if f["name"].lower().endswith(".pdf")
    ]
    if not pdfs:
        return {
            **item,
            "pdf_filename": "",
            "pdf_url": "",
            "bytes": 0,
            "status": "no_pdf",
        }
    pdf_name = pdfs[0]
    local_name = f"{ident}.pdf"
    dest = RAW_DIR / local_name
    pdf_url = f"https://archive.org/download/{ident}/{urllib.parse.quote(pdf_name)}"
    if not dest.exists() or dest.stat().st_size == 0:
        req = urllib.request.Request(pdf_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=45) as r:
            dest.write_bytes(r.read())
    return {
        **item,
        "pdf_filename": local_name,
        "pdf_url": pdf_url,
        "bytes": dest.stat().st_size,
        "status": "ok",
    }


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    items = discover_items()
    print(
        f"Discovered {len(items)} UP Gram Panchayat reorganization Gazettes", flush=True
    )

    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(download_one, it): it["identifier"] for it in items}
        for i, fut in enumerate(as_completed(futs), 1):
            res = fut.result()
            rows.append(res)
            if i % 15 == 0 or i == len(items):
                kb = res["bytes"] // 1024
                print(
                    f"  [{i}/{len(items)}] {res['date']} {res['identifier']} ({kb} KB)",
                    flush=True,
                )

    rows.sort(key=lambda x: (x["date"], x["identifier"]))
    fields = [
        "date",
        "identifier",
        "pdf_filename",
        "bytes",
        "status",
        "pdf_url",
        "title",
        "description",
    ]
    with MANIFEST_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    ok = sum(1 for r in rows if r["status"] == "ok")
    tot_mb = sum(r["bytes"] for r in rows) / 1e6
    print(
        f"\nDownloaded {ok}/{len(rows)} PDFs ({tot_mb:.1f} MB) -> {MANIFEST_CSV}",
        flush=True,
    )


if __name__ == "__main__":
    main()
