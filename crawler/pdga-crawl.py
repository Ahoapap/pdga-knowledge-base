#!/usr/bin/env python3
"""
PDGA Knowledge Base Crawler

Crawls publicly available PDGA documents across 18 categories,
extracts text to frontmatter-enriched markdown, and optionally
uploads to a LightRAG instance for knowledge graph indexing.

Usage:
  python pdga-crawl.py                    # Full crawl
  python pdga-crawl.py --category finance # Single category
  python pdga-crawl.py --upload-only      # Upload existing files to LightRAG
  python pdga-crawl.py --dry-run          # Preview without downloading

Requirements:
  pip install PyPDF2 requests
  pip install pytesseract pdf2image  # Optional: OCR for scanned PDFs
  brew install tesseract              # Optional: macOS OCR engine
"""

import argparse
import json
import os
import random
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

try:
    import PyPDF2
except ImportError:
    print("ERROR: PyPDF2 required. Install with: pip install PyPDF2")
    sys.exit(1)

# === Configuration ===

BASE_DIR = Path(__file__).parent.parent / "data" / "extracted"
MANIFEST_PATH = BASE_DIR.parent.parent / "manifest.json"
LIGHTRAG_URL = "http://localhost:9621"
LIGHTRAG_INPUT_DIR = Path.home() / "lightrag" / "data" / "inputs"

UA_LIST = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:134.0) Gecko/20100101 Firefox/134.0",
]

CATEGORIES = {
    "bod-minutes": {
        "index_urls": [
            f"https://www.pdga.com/pdga-documents/bod/bod-minutes/bod-minutes-{y}" for y in range(2003, 2026)
        ] + [
            f"https://www.pdga.com/bod-minutes-{y}" for y in range(2026, datetime.now().year + 1)
        ],
        "doc_type": "pdf",
        "committee": "Board of Directors",
    },
    "europe-minutes": {
        "index_urls": ["https://www.pdga.com/documents/europe/meeting-minutes"],
        "paginated": True,
        "doc_type": "pdf",
        "committee": "PDGA Europe Board",
    },
    "finance": {
        "index_urls": ["https://www.pdga.com/pdga-documents/association/association-finance"],
        "doc_type": "pdf",
        "committee": "Association Finance",
    },
    "rules": {
        "index_urls": [
            "https://www.pdga.com/rules/official-rules-disc-golf",
            "https://www.pdga.com/rules/competition-manual-disc-golf-events",
            "https://www.pdga.com/pdga-documents/rules",
        ],
        "doc_type": "mixed",
        "committee": "Rules Committee",
    },
    "tour-standards": {
        "index_urls": [
            "https://www.pdga.com/pdga-documents/tour-documents",
            "https://www.pdga.com/pdga-documents/tour-documents/pdga-tour-standards",
            "https://www.pdga.com/pdga-documents/tour-documents/divisions-ratings-and-points-factors",
        ],
        "doc_type": "pdf",
        "committee": "Competition Committee",
    },
    "technical-standards": {
        "index_urls": ["https://www.pdga.com/pdga-documents/technical-standards"],
        "doc_type": "pdf",
        "committee": "Technical Standards Working Group",
    },
    "elections": {
        "index_urls": ["https://www.pdga.com/pdga-documents/elections"],
        "doc_type": "pdf",
        "committee": "Nominating Committee",
    },
    "discipline": {
        "index_urls": [
            "https://www.pdga.com/pdga-documents/discipline",
            "https://www.pdga.com/documents/disciplinary-process",
        ],
        "doc_type": "mixed",
        "committee": "Disciplinary Committee",
    },
    "media": {
        "index_urls": ["https://www.pdga.com/pdga-documents/media"],
        "doc_type": "pdf",
        "committee": "PDGA Media",
    },
    "course-design": {
        "index_urls": ["https://www.pdga.com/pdga-documents/course-design"],
        "doc_type": "pdf",
        "committee": "Course Design",
    },
    "course-development": {
        "index_urls": ["https://www.pdga.com/pdga-documents/course-development"],
        "doc_type": "pdf",
        "committee": "Course Development",
    },
    "tournament-resources": {
        "index_urls": ["https://www.pdga.com/pdga-documents/tournament-resources"],
        "doc_type": "pdf",
        "committee": "Event Support",
    },
    "international": {
        "index_urls": ["https://www.pdga.com/pdga-documents/international"],
        "doc_type": "pdf",
        "committee": "International Program",
    },
    "europe-documents": {
        "index_urls": ["https://www.pdga.com/europe/documents"],
        "doc_type": "pdf",
        "committee": "PDGA Europe",
    },
    "association": {
        "index_urls": [
            "https://www.pdga.com/pdga-documents/association",
            "https://www.pdga.com/documents/pdga-bylaws",
        ],
        "doc_type": "mixed",
        "committee": "PDGA Association",
    },
    "faq": {
        "index_urls": [
            "https://www.pdga.com/faq/ratings",
            "https://www.pdga.com/faq/leagues",
            "https://www.pdga.com/faq/membership",
            "https://www.pdga.com/faq/pdga-tour",
        ],
        "doc_type": "html",
        "committee": "PDGA",
    },
    "youth-education": {
        "index_urls": [
            "https://www.pdga.com/youth-and-education",
            "https://www.pdga.com/edge-tcp-program",
        ],
        "doc_type": "html",
        "committee": "Youth & Education",
    },
    "league-club": {
        "index_urls": [
            "https://www.pdga.com/faq/leagues",
            "https://www.pdga.com/ready-set-leagues",
            "https://www.pdga.com/affiliate-club",
        ],
        "doc_type": "html",
        "committee": "Leagues & Clubs",
    },
}

# === Rate Limiting ===

request_count = 0

def jitter_delay(base_seconds):
    """Sleep with random jitter to avoid looking like a bot."""
    delay = base_seconds + random.uniform(0.5, 2.5)
    time.sleep(delay)

def rate_limit():
    """Track requests and add cooling pauses."""
    global request_count
    request_count += 1
    if request_count % 20 == 0:
        print(f"  [cooling pause — {request_count} requests so far]")
        time.sleep(15)

def fetch_url(url):
    """Fetch a URL with rate limiting and UA rotation."""
    ua = random.choice(UA_LIST)
    rate_limit()
    result = subprocess.run(
        ["curl", "-sL", "-A", ua, "-w", "\n%{http_code}", url],
        capture_output=True, text=True, timeout=60
    )
    lines = result.stdout.rsplit("\n", 1)
    body = lines[0] if len(lines) > 1 else result.stdout
    status = int(lines[-1]) if len(lines) > 1 and lines[-1].isdigit() else 0

    if status == 429 or status == 403:
        print(f"  [rate limited ({status}), backing off 30s...]")
        time.sleep(30)
        rate_limit()
        result = subprocess.run(
            ["curl", "-sL", "-A", random.choice(UA_LIST), "-w", "\n%{http_code}", url],
            capture_output=True, text=True, timeout=60
        )
        lines = result.stdout.rsplit("\n", 1)
        body = lines[0] if len(lines) > 1 else result.stdout
        status = int(lines[-1]) if len(lines) > 1 and lines[-1].isdigit() else 0

    return body, status

def download_pdf(url, dest):
    """Download a PDF file with validation."""
    ua = random.choice(UA_LIST)
    rate_limit()
    subprocess.run(
        ["curl", "-sL", "-A", ua, "-o", str(dest), url],
        timeout=120
    )
    # Validate PDF header
    with open(dest, "rb") as f:
        header = f.read(4)
    if header != b"%PDF":
        os.remove(dest)
        return False
    return True

# === Extraction ===

def extract_pdf_to_markdown(pdf_path, category, committee, source_url):
    """Extract PDF text and wrap in frontmatter markdown."""
    try:
        reader = PyPDF2.PdfReader(str(pdf_path))
        text = ""
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n\n"
    except Exception:
        text = ""

    method = "pypdf2"

    # OCR fallback for scanned PDFs
    if len(text.strip()) < 50:
        try:
            from pdf2image import convert_from_path
            import pytesseract
            images = convert_from_path(str(pdf_path), dpi=300)
            text = ""
            for img in images:
                text += pytesseract.image_to_string(img) + "\n\n"
            method = "ocr"
        except ImportError:
            return None, "ocr_deps_missing"
        except Exception:
            return None, "ocr_failed"

    if len(text.strip()) < 10:
        return None, "no_text"

    # Clean up
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r'  +', ' ', text)
    text = re.sub(r'(\w)-\n(\w)', r'\1\2', text)

    # Extract date from content
    date_match = re.search(
        r'((?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4})',
        text[:500]
    )
    doc_date = date_match.group(1) if date_match else "unknown"

    # Extract title
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    title = lines[0][:120] if lines else pdf_path.stem

    frontmatter = f"""---
source: {source_url}
category: {category}
committee: {committee}
date: {doc_date}
extracted: {datetime.now().strftime('%Y-%m-%d')}
extraction_method: {method}
filename: {pdf_path.name}
---"""

    return f"{frontmatter}\n\n# {title}\n\n{text}", method

def extract_html_to_markdown(html, url, category, committee):
    """Convert HTML page content to frontmatter markdown."""
    # Strip script/style
    html = re.sub(r'<(script|style)[^>]*>.*?</\1>', '', html, flags=re.DOTALL)
    # Convert headers
    for i in range(1, 7):
        html = re.sub(f'<h{i}[^>]*>(.*?)</h{i}>', f'{"#" * i} \\1', html, flags=re.DOTALL)
    # Convert paragraphs and lists
    html = re.sub(r'<p[^>]*>(.*?)</p>', r'\1\n\n', html, flags=re.DOTALL)
    html = re.sub(r'<li[^>]*>(.*?)</li>', r'- \1', html, flags=re.DOTALL)
    html = re.sub(r'<a[^>]*href="([^"]*)"[^>]*>(.*?)</a>', r'[\2](\1)', html, flags=re.DOTALL)
    # Strip remaining tags
    text = re.sub(r'<[^>]+>', '', html)
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r'  +', ' ', text)

    frontmatter = f"""---
source: {url}
category: {category}
committee: {committee}
date: {datetime.now().strftime('%Y-%m-%d')}
type: html-extract
---"""

    return f"{frontmatter}\n\n{text}"

# === Main Crawl Logic ===

def find_pdf_links(html, base_url):
    """Extract PDF links from an HTML page."""
    links = re.findall(r'href="([^"]*\.pdf[^"]*)"', html)
    urls = set()
    for link in links:
        if any(x in link for x in ['/css/', '/js/', '/themes/', '/modules/']):
            continue
        if link.startswith('/'):
            link = f"https://www.pdga.com{link}"
        elif not link.startswith('http'):
            link = urljoin(base_url, link)
        urls.add(link)
    return sorted(urls)

def load_manifest():
    """Load or create the manifest."""
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text())
    return {"last_crawl": None, "categories": {}, "files": {}}

def save_manifest(manifest):
    """Save the manifest."""
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, default=str))

def crawl_category(name, config, manifest, dry_run=False, max_downloads=50):
    """Crawl a single category."""
    print(f"\n{'='*60}")
    print(f"Category: {name}")
    print(f"Committee: {config['committee']}")
    print(f"{'='*60}")

    category_dir = BASE_DIR / name
    category_dir.mkdir(parents=True, exist_ok=True)

    new_downloads = 0
    new_extractions = 0
    all_pdf_urls = []

    # Fetch index pages
    for index_url in config["index_urls"]:
        if config.get("doc_type") == "html":
            # HTML content pages — extract the page itself
            print(f"  Fetching: {index_url}")
            body, status = fetch_url(index_url)
            if status != 200:
                print(f"  [skip — HTTP {status}]")
                jitter_delay(3)
                continue

            slug = re.sub(r'[^a-z0-9]+', '-', index_url.split('.com/')[-1].lower()).strip('-')
            md_path = category_dir / f"{slug}.md"

            if not dry_run:
                md_content = extract_html_to_markdown(body, index_url, name, config["committee"])
                md_path.write_text(md_content)
                manifest["files"][str(md_path)] = {
                    "source_url": index_url,
                    "downloaded": datetime.now().isoformat(),
                    "extracted": True,
                    "uploaded_to_lightrag": False,
                }
                new_extractions += 1
                print(f"  Extracted: {md_path.name}")

            jitter_delay(5)
            continue

        # PDF index pages
        if config.get("paginated"):
            page = 0
            while page < 20:  # Safety limit
                paginated_url = f"{index_url}?page={page}"
                print(f"  Fetching page {page}: {paginated_url}")
                body, status = fetch_url(paginated_url)
                if status != 200:
                    break
                links = find_pdf_links(body, paginated_url)
                if not links:
                    break
                new_links = [l for l in links if l not in all_pdf_urls]
                if not new_links:
                    break
                all_pdf_urls.extend(new_links)
                page += 1
                jitter_delay(4)
        else:
            print(f"  Fetching: {index_url}")
            body, status = fetch_url(index_url)
            if status == 200:
                links = find_pdf_links(body, index_url)
                all_pdf_urls.extend([l for l in links if l not in all_pdf_urls])
            else:
                print(f"  [skip — HTTP {status}]")

        jitter_delay(5)

    # Download PDFs
    if all_pdf_urls:
        print(f"\n  Found {len(all_pdf_urls)} PDF links")
        for pdf_url in all_pdf_urls:
            if new_downloads >= max_downloads:
                remaining = len(all_pdf_urls) - all_pdf_urls.index(pdf_url)
                print(f"\n  [budget cap: {max_downloads} downloads. {remaining} queued for next run]")
                break

            filename = pdf_url.split("/")[-1].split("?")[0]
            pdf_path = category_dir / filename
            md_path = category_dir / f"{Path(filename).stem}.md"

            # Skip if already downloaded
            if pdf_path.exists() and md_path.exists():
                continue

            if dry_run:
                print(f"  [dry run] Would download: {filename}")
                continue

            print(f"  Downloading: {filename}")
            if not pdf_path.exists():
                if download_pdf(pdf_url, pdf_path):
                    new_downloads += 1
                else:
                    print(f"  [invalid PDF, skipped]")
                    continue

            # Extract
            if not md_path.exists():
                result, method = extract_pdf_to_markdown(pdf_path, name, config["committee"], pdf_url)
                if result:
                    md_path.write_text(result)
                    new_extractions += 1
                    print(f"  Extracted ({method}): {md_path.name}")
                else:
                    print(f"  [extraction failed: {method}]")

            manifest["files"][str(md_path)] = {
                "source_url": pdf_url,
                "downloaded": datetime.now().isoformat(),
                "extracted": md_path.exists(),
                "uploaded_to_lightrag": False,
            }

            jitter_delay(3)

    manifest["categories"][name] = {
        "last_crawl": datetime.now().isoformat(),
        "file_count": len(list(category_dir.glob("*.md"))),
    }

    print(f"\n  Summary: {new_downloads} downloaded, {new_extractions} extracted")
    return new_downloads, new_extractions

def upload_to_lightrag(manifest):
    """Upload un-uploaded markdown files to LightRAG."""
    import shutil

    input_dir = LIGHTRAG_INPUT_DIR
    if not input_dir.exists():
        input_dir.mkdir(parents=True, exist_ok=True)

    uploaded = 0
    for category_dir in sorted(BASE_DIR.iterdir()):
        if not category_dir.is_dir():
            continue
        for md_file in sorted(category_dir.glob("*.md")):
            file_key = str(md_file)
            entry = manifest["files"].get(file_key, {})
            if entry.get("uploaded_to_lightrag"):
                continue
            shutil.copy2(md_file, input_dir / md_file.name)
            if file_key in manifest["files"]:
                manifest["files"][file_key]["uploaded_to_lightrag"] = True
            uploaded += 1

    if uploaded > 0:
        print(f"\nCopied {uploaded} files to LightRAG inputs")
        try:
            result = subprocess.run(
                ["curl", "-s", "-X", "POST", f"{LIGHTRAG_URL}/documents/scan"],
                capture_output=True, text=True, timeout=10
            )
            print(f"Scan triggered: {result.stdout[:200]}")
        except Exception as e:
            print(f"LightRAG scan failed (is it running?): {e}")
    else:
        print("\nNo new files to upload to LightRAG")

    return uploaded

def main():
    parser = argparse.ArgumentParser(description="PDGA Knowledge Base Crawler")
    parser.add_argument("--category", help="Crawl only this category")
    parser.add_argument("--upload-only", action="store_true", help="Skip crawling, just upload to LightRAG")
    parser.add_argument("--dry-run", action="store_true", help="Preview without downloading")
    parser.add_argument("--no-limit", action="store_true", help="Remove 50-download-per-run cap")
    parser.add_argument("--no-upload", action="store_true", help="Skip LightRAG upload")
    args = parser.parse_args()

    manifest = load_manifest()
    max_downloads = 999 if args.no_limit else 50

    if args.upload_only:
        uploaded = upload_to_lightrag(manifest)
        save_manifest(manifest)
        print(f"\nDone. {uploaded} files uploaded.")
        return

    categories = CATEGORIES
    if args.category:
        if args.category not in CATEGORIES:
            print(f"Unknown category: {args.category}")
            print(f"Available: {', '.join(sorted(CATEGORIES.keys()))}")
            sys.exit(1)
        categories = {args.category: CATEGORIES[args.category]}

    total_downloads = 0
    total_extractions = 0

    for name, config in categories.items():
        try:
            dl, ex = crawl_category(name, config, manifest, args.dry_run, max_downloads)
            total_downloads += dl
            total_extractions += ex
            save_manifest(manifest)
            jitter_delay(10)  # Delay between categories
        except Exception as e:
            print(f"  [ERROR in {name}: {e}]")
            save_manifest(manifest)
            continue

    # Upload to LightRAG
    if not args.dry_run and not args.no_upload:
        upload_to_lightrag(manifest)

    manifest["last_crawl"] = datetime.now().isoformat()
    save_manifest(manifest)

    print(f"\n{'='*60}")
    print(f"PDGA Knowledge Base Crawl Complete")
    print(f"  Downloaded:  {total_downloads}")
    print(f"  Extracted:   {total_extractions}")
    print(f"  Categories:  {len(categories)}")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()
