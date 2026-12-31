#!/usr/bin/env python3
"""IndexNow & Search Engine Instant Indexing CLI.

Submits all published sitemap URLs to IndexNow (Bing, Yandex, Seznam, Naver)
for immediate indexing.

Usage:
    python scripts/ping_indexnow.py [--dry-run] [--limit N] [--endpoint api.indexnow.org|bing]
"""

from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

INDEXNOW_KEY = os.environ.get("INDEXNOW_KEY", "4f8a2c1e9b7d5f3a0c6e8b1d4f2a7c9e")
SITE_URL = os.environ.get("SITE_URL", "https://invoicerepair.com").rstrip("/")
HOST = SITE_URL.replace("https://", "").replace("http://", "").split("/")[0]

ENDPOINTS = [
    "https://api.indexnow.org/indexnow",
    "https://www.bing.com/indexnow",
]


def get_all_sitemap_urls(sitemap_url: str | None = None) -> list[str]:
    """Retrieves all URLs from the live sitemap or falls back to database entries."""
    target_url = sitemap_url or f"{SITE_URL}/sitemap.xml"
    print(f"Fetching sitemap URLs from: {target_url}...")

    ctx = ssl._create_unverified_context()
    try:
        req = urllib.request.Request(
            target_url,
            headers={"User-Agent": "IndexNow-Submitter/1.0 (InvoiceRepair)"},
        )
        with urllib.request.urlopen(req, context=ctx, timeout=15) as resp:
            content = resp.read()
            root = ET.fromstring(content)
            ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
            loc_elements = root.findall(".//sm:loc", namespaces=ns)
            if not loc_elements:
                loc_elements = root.findall(".//loc")
            urls = [el.text.strip() for el in loc_elements if el.text and el.text.strip()]
            if urls:
                print(f"Successfully extracted {len(urls)} URLs from live sitemap.")
                return sorted(urls)
    except Exception as exc:
        print(f"Warning: Could not fetch live sitemap ({exc}). Falling back to local database / rules...")

    from app.db import list_published_sitemap_entries, list_standards_with_counts

    urls = [f"{SITE_URL}/errors"]
    for std in list_standards_with_counts():
        urls.append(f"{SITE_URL}/errors/{std['slug']}")
    for entry in list_published_sitemap_entries():
        urls.append(f"{SITE_URL}{entry['url_path']}")

    return sorted(list(dict.fromkeys(urls)))


def submit_indexnow_batch(
    urls: list[str],
    endpoint: str = "https://api.indexnow.org/indexnow",
    dry_run: bool = False,
) -> dict:
    """Submits a list of URLs (max 10,000) to an IndexNow endpoint."""
    key_location = f"{SITE_URL}/{INDEXNOW_KEY}.txt"

    payload = {
        "host": HOST,
        "key": INDEXNOW_KEY,
        "keyLocation": key_location,
        "urlList": urls,
    }

    if dry_run:
        print(f"[DRY-RUN] Target: {endpoint}")
        print(f"[DRY-RUN] Host: {HOST}")
        print(f"[DRY-RUN] Key: {INDEXNOW_KEY}")
        print(f"[DRY-RUN] KeyLocation: {key_location}")
        print(f"[DRY-RUN] Total URLs in batch: {len(urls)}")
        print(f"[DRY-RUN] Sample URLs: {urls[:3]} ... {urls[-1:]}")
        return {"status": 200, "message": "Dry run completed successfully."}

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=data,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "InvoiceRepair-IndexNow/1.0",
        },
        method="POST",
    )

    ctx = ssl._create_unverified_context()
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=30) as resp:
            latency = (time.time() - t0) * 1000
            status = resp.status
            body = resp.read().decode("utf-8", errors="replace")
            print(f"-> {endpoint}: HTTP {status} (Accepted/OK) [{latency:.1f}ms]")
            return {"status": status, "body": body}
    except urllib.error.HTTPError as err:
        latency = (time.time() - t0) * 1000
        body = err.read().decode("utf-8", errors="replace")
        print(f"-> {endpoint}: HTTP {err.code} ({err.reason}) [{latency:.1f}ms]")
        if body:
            print(f"   Response Body: {body}")
        return {"status": err.code, "error": err.reason, "body": body}
    except Exception as exc:
        print(f"-> {endpoint}: Network Error: {exc}")
        return {"status": 0, "error": str(exc)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Submit sitemap URLs to IndexNow for instant search engine indexing.")
    parser.add_argument("--dry-run", action="store_true", help="Print payload without sending HTTP requests")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of URLs to submit")
    parser.add_argument("--sitemap", type=str, default=None, help="Custom sitemap URL to fetch")
    parser.add_argument("--endpoint", type=str, choices=["all", "indexnow", "bing"], default="all", help="Target API endpoint")

    args = parser.parse_args()

    print("=" * 65)
    print("  InvoiceRepair — Instant Search Engine Indexing (IndexNow)")
    print("=" * 65)
    print(f"Site URL:     {SITE_URL}")
    print(f"Host:         {HOST}")
    print(f"Key:          {INDEXNOW_KEY}")
    print(f"Verification: {SITE_URL}/{INDEXNOW_KEY}.txt")
    print("-" * 65)

    urls = get_all_sitemap_urls(args.sitemap)
    if args.limit and args.limit > 0:
        urls = urls[:args.limit]
        print(f"Limited submission to {len(urls)} URLs.")

    print(f"\nTotal indexable URLs queued: {len(urls):,}")

    batch_size = 10000
    batches = [urls[i : i + batch_size] for i in range(0, len(urls), batch_size)]

    endpoints = []
    if args.endpoint in ("all", "indexnow"):
        endpoints.append("https://api.indexnow.org/indexnow")
    if args.endpoint in ("all", "bing"):
        endpoints.append("https://www.bing.com/indexnow")

    for b_idx, batch in enumerate(batches, start=1):
        print(f"\n--- Submitting Batch {b_idx}/{len(batches)} ({len(batch):,} URLs) ---")
        for ep in endpoints:
            submit_indexnow_batch(batch, endpoint=ep, dry_run=args.dry_run)

    print("\n" + "=" * 65)
    if args.dry_run:
        print("Dry run completed. Run without --dry-run to broadcast URLs to search engines.")
    else:
        print("SUCCESS: URLs submitted to IndexNow crawl queues.")
        print("Participating search engines (Bing, Yandex, Seznam, Naver) will")
        print("verify key and begin crawling queued URLs.")
    print("=" * 65)


if __name__ == "__main__":
    main()
