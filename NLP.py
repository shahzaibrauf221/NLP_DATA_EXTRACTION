#!/usr/bin/env python3
# -*- coding: utf-8 -*-



import os
import re
import sys
import json
import time
import hashlib
import logging
import argparse
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional, Tuple
from collections import defaultdict

import requests
from bs4 import BeautifulSoup
from tqdm import tqdm

# --- PDF processing ---
import pdfplumber  # text extraction & page count
from PyPDF2 import PdfReader  # fallback page count if needed


import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# OCR fallback for scanned PDFs
try:
    from pdf2image import convert_from_path
    import pytesseract
    OCR_AVAILABLE = True
except Exception:
    OCR_AVAILABLE = False


# -------------------- Configuration --------------------

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/121.0.0.0 Safari/537.36"
}

REQUEST_TIMEOUT = 25  # seconds
MAX_RETRIES = 3
SLEEP_BETWEEN = 1.0  # polite delay
CHUNK_SIZE = 1024 * 256

# Target counts per category (set to high numbers to download all available PDFs)
TARGET_COUNTS = {
    "Rules/Codes": 9999,
    "Acts/Ordinances": 9999,
    "Orders/Instructions": 9999,
}

# Page ranges per category
PAGE_RULES = {
    "Rules/Codes": (8, 100),
    "Acts/Ordinances": (4, 10),
    "Orders/Instructions": (150, 300),  # ~200 with tolerance
}

# Exclude obvious non-law docs
BAD_KEYWORDS = ("telephone", "tender", "procurement", "directory", "annual plan")

# You MAY leave these blank and pass --reported/--leading via CLI
DEFAULT_JUDGEMENTS_INDEX_URL = ""
DEFAULT_LEADING_JUDGEMENTS_URL = ""

# CSS selectors (keep generic but adjustable)
SELECTORS = {
    "laws_list_item": "a[href$='.pdf'], a[href*='.pdf?']",  # clickable <a> that points to a PDF
    "judgement_row": "table tr",                            # judgement rows
    "leading_list_item": "a[href$='.pdf'], a[href*='.pdf?']",

    # Judgement table columns (adjust if needed)
    "case_no": "td:nth-of-type(1)",
    "case_title": "td:nth-of-type(2)",
    "subject": "td:nth-of-type(3)",
    "author": "td:nth-of-type(4)",
    "judgment_date": "td:nth-of-type(5)",
    "citations": "td:nth-of-type(6)",
    "download_link": "a[href$='.pdf'], a[href*='.pdf?']",
}


# -------------------- Data Models --------------------

@dataclass
class LawRecord:
    title: str
    category: str  # "Rules/Codes" | "Acts/Ordinances" | "Orders/Instructions"
    source_url: str
    pdf_url: str
    local_path: str
    pages: Optional[int] = None
    text_sample: Optional[str] = None
    is_scanned: Optional[bool] = None
    sha256: Optional[str] = None
    extra: Optional[Dict] = None  # bonus/metadata


@dataclass
class JudgementRecord:
    case_no: str
    case_title: str
    subject: Optional[str]
    author_judge: Optional[str]
    judgment_date: Optional[str]
    citations: Optional[str]
    download_link: Optional[str]
    source_url: str
    pages: Optional[int] = None
    sha256: Optional[str] = None
    extra: Optional[Dict] = None


# -------------------- Utilities --------------------

# Creates directory if it doesn't exist
def ensure_dir(p: str):
    os.makedirs(p, exist_ok=True)

# Converts filename to safe format by removing special characters
def safe_filename(name: str) -> str:
    name = re.sub(r"[^\w\-. ]", "_", name).strip()
    return re.sub(r"\s+", "_", name)

# Cleans text by removing extra whitespace
def clean_text(txt: str) -> str:
    return re.sub(r"\s+", " ", txt or "").strip()

# Converts relative URL to absolute URL
def absolute_url(base: str, href: str) -> str:
    if href.startswith("http://") or href.startswith("https://"):
        return href
    return requests.compat.urljoin(base, href)

# Makes HTTP GET request with retry logic
def http_get(url: str, session: Optional[requests.Session] = None) -> requests.Response:
    sess = session or requests.Session()
    for i in range(MAX_RETRIES):
        try:
            r = sess.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT, allow_redirects=True, verify=False)
            if r.status_code >= 500:
                time.sleep(SLEEP_BETWEEN * (i + 1))
                continue
            r.raise_for_status()
            return r
        except Exception:
            if i == MAX_RETRIES - 1:
                raise
            time.sleep(SLEEP_BETWEEN * (i + 1))
    raise RuntimeError("Unreachable")

# Downloads file from URL and returns path, SHA256 hash, and size
def download_file(url: str, out_path: str) -> Tuple[str, str, int]:
    ensure_dir(os.path.dirname(out_path))
    h = hashlib.sha256()
    size = 0
    with requests.get(url, headers=HEADERS, stream=True, timeout=REQUEST_TIMEOUT, verify=False) as r:
        r.raise_for_status()
        with open(out_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=CHUNK_SIZE):
                if chunk:
                    f.write(chunk)
                    h.update(chunk)
                    size += len(chunk)
    return out_path, h.hexdigest(), size

# Extracts page count from PDF file
def guess_pages(pdf_path: str) -> Optional[int]:
    try:
        with pdfplumber.open(pdf_path) as pdf:
            return len(pdf.pages)
    except Exception:
        try:
            reader = PdfReader(pdf_path)
            return len(reader.pages)
        except Exception:
            return None

# Extracts text from first 5 pages of PDF with OCR fallback for scanned PDFs
def extract_text_pdf(pdf_path: str, max_chars: int = 1600) -> Tuple[Optional[str], bool]:
    text_out = []
    is_scanned = False
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages[:5]:
                t = page.extract_text() or ""
                if t.strip():
                    text_out.append(t.strip())
                if sum(len(x) for x in text_out) >= max_chars:
                    break
    except Exception:
        pass

    joined = "\n".join(text_out).strip()
    if not joined and OCR_AVAILABLE:
        try:
            images = convert_from_path(pdf_path, first_page=1, last_page=1, dpi=200)
            if images:
                ocr_text = pytesseract.image_to_string(images[0]) or ""
                if ocr_text.strip():
                    is_scanned = True
                    joined = ocr_text.strip()
        except Exception:
            pass

    if joined:
        return joined[:max_chars], is_scanned
    return None, is_scanned


# -------------------- Categorization helpers --------------------

# Determines document category from URL path patterns
def categorize_by_url(pdf_url: str) -> Optional[str]:
    if not pdf_url:
        return None
    u = pdf_url.lower().replace("%20", " ")
    # Common patterns on FSC site
    if "laws/acts" in u or "acts & ordinance" in u or "acts & ordinances" in u or "acts-ordinances" in u:
        return "Acts/Ordinances"
    if "laws/orders" in u or "orders & instructions" in u or "orders-instructions" in u:
        return "Orders/Instructions"
    if "laws/rules" in u or "rules & code" in u or "rules-codes" in u or "rules" in u:
        # Be careful: a generic "rules" folder might appear; prefer exact subpath when possible
        return "Rules/Codes"
    return None

# Checks if document should be excluded based on keywords
def is_bad_doc(title: str, url: str) -> bool:
    t = (title or "").lower()
    u = (url or "").lower()
    return any(k in t or k in u for k in BAD_KEYWORDS)

# Validates if page count falls within acceptable range for category
def in_page_range(cat: str, pages: Optional[int]) -> bool:
    if pages is None:
        return False
    lo, hi = PAGE_RULES.get(cat, (None, None))
    if lo is None:
        return True
    return lo <= pages <= hi


# -------------------- Parsing Routines --------------------

# Scrapes and returns list of PDF links from laws index page for specific category
def parse_laws_from_index(index_url: str,
                          category_label: str,
                          session: Optional[requests.Session] = None) -> List[Tuple[str, str]]:
    r = http_get(index_url, session=session)
    soup = BeautifulSoup(r.text, "html.parser")

    items = []
    for a in soup.select(SELECTORS["laws_list_item"]):
        href = a.get("href") or ""
        if not href:
            continue
        title = clean_text(a.get_text()) or os.path.basename(href)
        pdf_url = absolute_url(index_url, href)

        # Category must match the bucket we're collecting for
        suggested = categorize_by_url(pdf_url)
        if suggested != category_label:
            continue

        # Exclude obvious non-law docs
        if is_bad_doc(title, pdf_url):
            continue

        items.append((title, pdf_url))

    logging.info(f"[{category_label}] candidate PDFs on {index_url}: {len(items)}")
    return items


# Parses reported judgements table across all pages and returns metadata
def parse_judgements_from_table(index_url: str,
                                session: Optional[requests.Session] = None) -> List[Dict]:
    results = []
    next_url = index_url
    seen_pages = set()

    while next_url and next_url not in seen_pages:
        seen_pages.add(next_url)
        r = http_get(next_url, session=session)
        soup = BeautifulSoup(r.text, "html.parser")

        for tr in soup.select(SELECTORS["judgement_row"]):
            tds = tr.find_all("td")
            if len(tds) < 2:  # skip header/blank rows
                continue

            def sel(td_css, default=""):
                node = tr.select_one(td_css)
                return clean_text(node.get_text()) if node else default

            case_no = sel(SELECTORS["case_no"], "")
            case_title = sel(SELECTORS["case_title"], "")
            subject = sel(SELECTORS["subject"], "") or None
            author = sel(SELECTORS["author"], "") or None
            judgment_date = sel(SELECTORS["judgment_date"], "") or None
            citations = sel(SELECTORS["citations"], "") or None
            link_el = tr.select_one(SELECTORS["download_link"])
            dlink = absolute_url(next_url, link_el.get("href")) if link_el and link_el.get("href") else None

            if case_no or case_title or dlink:
                results.append({
                    "row_type": "reported",
                    "case_no": case_no,
                    "case_title": case_title,
                    "subject": subject,
                    "author_judge": author,
                    "judgment_date": judgment_date,
                    "citations": citations,
                    "download_link": dlink,
                    "source_url": next_url
                })

        # Pagination: look for "Next", "»", rel=next
        next_link = soup.find("a", attrs={"rel": "next"}) \
                    or soup.find("a", string=re.compile(r"Next|Older|»|>>", re.I))
        next_url = absolute_url(next_url, next_link.get("href")) if next_link and next_link.get("href") else None

        time.sleep(SLEEP_BETWEEN)

    logging.info(f"[Reported Judgements] total parsed rows: {len(results)}")
    return results


# Scrapes leading judgements page and returns list of PDF links
def parse_leading_judgements(index_url: str,
                             session: Optional[requests.Session] = None) -> List[Dict]:
    r = http_get(index_url, session=session)
    soup = BeautifulSoup(r.text, "html.parser")

    out = []
    for a in soup.select(SELECTORS["leading_list_item"]):
        href = a.get("href")
        if not href:
            continue
        title = clean_text(a.get_text()) or os.path.basename(href)
        out.append({
            "row_type": "leading",
            "case_no": "",  # often not present
            "case_title": title,
            "subject": None,
            "author_judge": None,
            "judgment_date": None,
            "citations": None,
            "download_link": absolute_url(index_url, href),
            "source_url": index_url
        })
    logging.info(f"[Leading Judgements] found {len(out)} PDFs")
    return out


# -------------------- Main Workflows --------------------

# Downloads and processes law PDFs with filtering, deduplication, and metadata extraction
def curate_laws(law_index_urls: List[Tuple[str, str]],
                pdf_root: str,
                session: Optional[requests.Session] = None) -> List[LawRecord]:
    out: List[LawRecord] = []
    per_cat_counts = defaultdict(int)
    seen_url = {"Rules/Codes": set(), "Acts/Ordinances": set(), "Orders/Instructions": set()}
    seen_sha = {"Rules/Codes": set(), "Acts/Ordinances": set(), "Orders/Instructions": set()}

    for category_label, idx_url in law_index_urls:
        target = TARGET_COUNTS.get(category_label, 9999)
        if per_cat_counts[category_label] >= target:
            continue

        pairs = parse_laws_from_index(idx_url, category_label, session=session)
        for title, pdf_url in tqdm(pairs, desc=f"Downloading {category_label}"):
            if per_cat_counts[category_label] >= target:
                break

            # Skip URLs already included for this category
            if pdf_url in seen_url[category_label]:
                continue

            # Build a safe filename (avoid .pdf.pdf)
            base = safe_filename(f"{category_label}__{title}")
            rootname, ext = os.path.splitext(base)
            fname = rootname + ".pdf"
            local_path = os.path.join(pdf_root, fname)

            # Download or compute sha
            try:
                if not os.path.exists(local_path):
                    _, sha, size = download_file(pdf_url, local_path)
                else:
                    with open(local_path, "rb") as f:
                        blob = f.read()
                    sha = hashlib.sha256(blob).hexdigest()
                    size = len(blob)
            except Exception as e:
                logging.warning(f"Skip (download error): {title} | {e}")
                continue

            # De-duplicate by sha within category
            if sha in seen_sha[category_label]:
                continue

            # Page count & range filter
            pages = guess_pages(local_path)
            if not in_page_range(category_label, pages):
                # keep folder clean: optionally unlink tiny/irrelevant files
                # os.remove(local_path)
                continue

            # Text sample (bonus) & scanned detection
            text_sample, is_scanned = extract_text_pdf(local_path)

            # All good → save
            rec = LawRecord(
                title=title,
                category=category_label,
                source_url=idx_url,
                pdf_url=pdf_url,
                local_path=local_path,
                pages=pages,
                text_sample=(text_sample[:600] if text_sample else None),
                is_scanned=is_scanned,
                sha256=sha,
                extra={
                    "file_size_bytes": size
                }
            )
            out.append(rec)
            per_cat_counts[category_label] += 1
            seen_url[category_label].add(pdf_url)
            seen_sha[category_label].add(sha)

            time.sleep(SLEEP_BETWEEN)

        logging.info(f"[{category_label}] collected {per_cat_counts[category_label]} documents")

    return out


# Processes judgements: downloads leading PDFs and collects metadata for reported judgements
def curate_judgements(reported_index_url: str,
                      leading_index_url: str,
                      pdf_root: str,
                      download_reported_pdfs: bool = False,
                      session: Optional[requests.Session] = None) -> List[JudgementRecord]:
    all_rows: List[Dict] = []
    if reported_index_url:
        all_rows.extend(parse_judgements_from_table(reported_index_url, session=session))
    if leading_index_url:
        all_rows.extend(parse_leading_judgements(leading_index_url, session=session))

    out: List[JudgementRecord] = []
    for row in tqdm(all_rows, desc="Processing judgements"):
        dlink = row.get("download_link")
        sha = None
        pages = None

        want_download = (row.get("row_type") == "leading") or download_reported_pdfs

        if dlink and want_download:
            try:
                fname = safe_filename(f"JUDG__{row.get('case_no') or row.get('case_title')}")
                rootname, _ = os.path.splitext(fname)
                local_path = os.path.join(pdf_root, rootname + ".pdf")
                if not os.path.exists(local_path):
                    _, sha, _ = download_file(dlink, local_path)
                else:
                    with open(local_path, "rb") as f:
                        sha = hashlib.sha256(f.read()).hexdigest()
                pages = guess_pages(local_path)
            except Exception:
                logging.warning(f"Could not download/parse PDF for: {row.get('case_title')}")

        out.append(JudgementRecord(
            case_no=row.get("case_no", ""),
            case_title=row.get("case_title", ""),
            subject=row.get("subject"),
            author_judge=row.get("author_judge"),
            judgment_date=row.get("judgment_date"),
            citations=row.get("citations"),
            download_link=dlink,
            source_url=row.get("source_url", ""),
            pages=pages,
            sha256=sha,
            extra=None
        ))
        time.sleep(SLEEP_BETWEEN/3)
    return out


# Saves data to JSON file with proper formatting
def save_json(data: List[dict], out_path: str):
    ensure_dir(os.path.dirname(out_path))
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# Main entry point: parses arguments and orchestrates the entire scraping pipeline
def main():
    parser = argparse.ArgumentParser(description="Federal Shariat Court – NLP Data Curation (Updated)")
    parser.add_argument("--roll", required=True, help="Your roll number (e.g., 22i-8220)")
    parser.add_argument("--laws", nargs="*", default=[],
                        help="Pairs of 'CategoryLabel::IndexURL' (space-separated). "
                             "Example: \"Rules/Codes::http://.../en/laws/\" "
                                      "\"Acts/Ordinances::http://.../en/laws/\" "
                                      "\"Orders/Instructions::http://.../en/laws/\"")
    parser.add_argument("--reported", default="", help="Reported Judgements index URL")
    parser.add_argument("--leading", default="", help="Leading Judgements index URL")
    parser.add_argument("--download-reported-pdfs", action="store_true",
                        help="Also download PDFs for reported judgements (huge download). Default: False")
    parser.add_argument("--outdir", default="output", help="Output root folder")
    parser.add_argument("--verbose", action="store_true", help="Verbose logging")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s: %(message)s"
    )

    roll = args.roll
    out_root = os.path.abspath(args.outdir)
    pdf_dir = os.path.join(out_root, f"PDFs_{roll}")
    ensure_dir(pdf_dir)

    # Build laws index list
    law_index_pairs: List[Tuple[str, str]] = []
    if args.laws:
        for token in args.laws:
            if "::" not in token:
                logging.error(f"Bad --laws token (expected 'Label::URL'): {token}")
                sys.exit(2)
            label, url = token.split("::", 1)
            label = label.strip()
            url = url.strip()
            if label not in TARGET_COUNTS:
                logging.error(f"Unknown category label: {label}")
                sys.exit(2)
            law_index_pairs.append((label, url))
    else:
        logging.error("You must pass --laws with three tokens: Rules/Codes, Acts/Ordinances, Orders/Instructions")
        sys.exit(2)

    # --- Laws ---
    session = requests.Session()
    laws_records = curate_laws(law_index_pairs, pdf_dir, session=session)
    laws_json = [asdict(x) for x in laws_records]
    laws_out = os.path.join(out_root, f"ShariahLaw_{roll}.json")
    save_json(laws_json, laws_out)
    logging.info(f"Wrote laws JSON: {laws_out} (records={len(laws_json)})")

    # --- Judgements ---
    reported_url = args.reported or DEFAULT_JUDGEMENTS_INDEX_URL
    leading_url = args.leading or DEFAULT_LEADING_JUDGEMENTS_URL
    judg_records = curate_judgements(reported_url, leading_url, pdf_dir,
                                     download_reported_pdfs=args.download_reported_pdfs,
                                     session=session)
    judg_json = [asdict(x) for x in judg_records]
    judg_out = os.path.join(out_root, f"ShariahJudgements_{roll}.json")
    save_json(judg_json, judg_out)
    logging.info(f"Wrote judgements JSON: {judg_out} (records={len(judg_json)})")

    # --- README scaffold ---
    readme_path = os.path.join(out_root, "README.txt")
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write(
            f"""NLP Data Curation – Federal Shariat Court (Updated)
Roll No: {roll}

Folders:
- PDFs_{roll}/  (all downloaded PDFs)

Files:
- ShariahLaw_{roll}.json
- ShariahJudgements_{roll}.json
- nlp.py (this script)

Tools Used:
- requests, BeautifulSoup, pdfplumber, PyPDF2, tqdm
- (optional) pdf2image + pytesseract for OCR

Steps Followed:
1) Scraped the Laws page; filtered PDF links by URL path to assign categories.
2) Excluded non-law documents (tenders/telephone/etc.).
3) Downloaded all available PDFs that match category criteria.
4) Filtered by page ranges per category.
5) Extracted page counts + small text samples (OCR fallback for scanned PDFs).
6) For judgements: parsed Reported (metadata only) with pagination; downloaded Leading judgements PDFs.
7) Built JSON outputs following sample structures.

Issues Faced:
- Site forces HTTPS with invalid cert chain; used verify=False.
- Some PDFs are scanned (OCR fallback).
- Pagination differs across sections; handled generic 'Next/Older/rel=next'.

Notes:
- Use --verbose for detailed logs.
- To download PDFs for reported judgements too, pass --download-reported-pdfs.
- Script downloads ALL available PDFs that meet the criteria (no hardcoded limits).
"""
        )
    logging.info(f"Wrote README: {readme_path}")


if __name__ == "__main__":
    main()