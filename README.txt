================================================================================
        FEDERAL SHARIAT COURT - DATA CURATION PIPELINE
================================================================================

OVERVIEW
--------
A Python-based web scraping and data curation pipeline for collecting and 
processing legal documents from the Federal Shariat Court website.

This pipeline automates the collection of:
  * Laws: Rules/Codes, Acts/Ordinances, and Orders/Instructions
  * Judgements: Reported Judgements (metadata) and Leading Judgements (PDFs)

The system handles PDF downloads, text extraction, metadata extraction, and 
generates structured JSON outputs.


FEATURES
--------
  ✓ Smart Category Classification - Automatically categorizes by URL path
  ✓ PDF Processing - Downloads, extracts text, and counts pages
  ✓ OCR Support - Fallback OCR for scanned PDFs using Tesseract
  ✓ Deduplication - Removes duplicates by URL and SHA256 hash
  ✓ Page Range Filtering - Enforces page count requirements per category
  ✓ Metadata Extraction - Parses structured data from judgement tables
  ✓ Pagination Handling - Automatically follows multi-page listings
  ✓ Retry Logic - Robust error handling with automatic retries
  ✓ Progress Tracking - Real-time progress bars using tqdm
  ✓ JSON Output - Structured data export in JSON format


REQUIREMENTS
------------

Python Version:
  * Python 3.7 or higher

Required Dependencies:
  pip install requests beautifulsoup4 tqdm pdfplumber PyPDF2 pdf2image pytesseract pillow

Package Breakdown:
  * requests          - HTTP requests and downloads
  * beautifulsoup4    - HTML parsing and scraping
  * tqdm              - Progress bars
  * pdfplumber        - PDF text extraction
  * PyPDF2            - PDF page counting (fallback)
  * pdf2image         - Convert PDF pages to images (OCR)
  * pytesseract       - OCR engine for scanned PDFs
  * pillow            - Image processing

Optional: Tesseract OCR
  For scanned PDF support, install Tesseract:
  
  Ubuntu/Debian:
    sudo apt-get install tesseract-ocr
  
  macOS:
    brew install tesseract
  
  Windows:
    Download from: https://github.com/UB-Mannheim/tesseract/wiki



COMMAND-LINE ARGUMENTS
----------------------

Argument                    Required    Description
--------------------------------------------------------------------------------
--roll                      Yes        22i-8220
--laws                      Yes         Space-separated category-URL pairs
                                        Format: "Category::URL"
--reported                  No          URL for Reported Judgements index
--leading                   No          URL for Leading Judgements index
--download-reported-pdfs    No          Download PDFs for reported judgements
                                        (WARNING: large download)
--outdir                    No          Output directory (default: output)
--verbose                   No          Enable verbose logging


EXAMPLE COMMANDS
----------------

1. Standard Usage:
   python NLP.py --roll 22i-8220 \
     --laws "Rules/Codes::https://fsc.gov.pk/en/laws/" \
            "Acts/Ordinances::https://fsc.gov.pk/en/laws/" \
            "Orders/Instructions::https://fsc.gov.pk/en/laws/" \
     --reported "https://fsc.gov.pk/en/reported-judgements/" \
     --leading "https://fsc.gov.pk/en/leading-judgements/"

2. With Verbose Logging:
   python NLP.py --roll 22i-8220 \
     --laws "Rules/Codes::https://fsc.gov.pk/en/laws/" \
     --verbose

3. Download All PDFs (Including Reported Judgements):
   python NLP.py --roll 22i-8220 \
     --laws "Rules/Codes::https://fsc.gov.pk/en/laws/" \
     --download-reported-pdfs


OUTPUT STRUCTURE
----------------

output/
├── PDFs_22i-8220/                      [Downloaded PDF files]
│   ├── LAWS__document1.pdf
│   ├── LAWS__document2.pdf
│   └── JUDG__case1.pdf
├── ShariahLaw_22i-8220.json            [Laws metadata]
├── ShariahJudgements_22i-8220.json     [Judgements metadata]
└── README.txt                          [Auto-generated summary]


JSON OUTPUT FORMAT
------------------

Laws (ShariahLaw_*.json):
{
  "title": "Qanun-e-Shahadat Order 1984",
  "category": "Acts/Ordinances",
  "source_url": "https://fsc.gov.pk/en/laws/",
  "pdf_url": "https://fsc.gov.pk/files/document.pdf",
  "local_path": "output/PDFs_22i-8220/LAWS__Qanun_e_Shahadat.pdf",
  "pages": 8,
  "text_sample": "First 600 characters of extracted text...",
  "is_scanned": false,
  "sha256": "abc123...",
  "extra": {
    "file_size_bytes": 524288
  }
}

Judgements (ShariahJudgements_*.json):
{
  "case_no": "1/I of 1980",
  "case_title": "Allah Rakha vs The State",
  "subject": "Zina Ordinance",
  "author_judge": "Justice Muhammad Afzal Cheema",
  "judgment_date": "15.01.1981",
  "citations": "[1981] FSC 1",
  "download_link": "https://fsc.gov.pk/files/judgement.pdf",
  "source_url": "https://fsc.gov.pk/en/reported-judgements/",
  "pages": 25,
  "sha256": "def456...",
  "extra": null
}


HOW IT WORKS
------------

1. Web Scraping
   * Fetches HTML pages using requests library
   * Parses content with BeautifulSoup
   * Extracts PDF links and metadata
   * Handles pagination automatically

2. Category Classification
   * Analyzes URL paths to determine document category
   * Excludes non-law documents (tenders, directories, etc.)
   * Maps documents to predefined categories

3. PDF Processing
   * Downloads PDFs with retry logic
   * Extracts text using pdfplumber
   * Falls back to OCR for scanned documents
   * Counts pages and calculates SHA256 hash

4. Filtering & Validation
   * Enforces page range requirements
   * Deduplicates by URL and hash
   * Caps collection to target counts
   * Validates document relevance

5. Data Export
   * Converts records to structured JSON
   * Generates human-readable README
   * Preserves file hierarchy


CONFIGURATION
-------------

Target Counts:
  Rules/Codes: 9 documents
  Acts/Ordinances: 4 documents
  Orders/Instructions: 3 documents

Page Ranges:
  Rules/Codes: 8-100 pages
  Acts/Ordinances: 4-10 pages
  Orders/Instructions: 150-300 pages

Request Settings:
  Timeout: 25 seconds
  Max Retries: 3 attempts
  Sleep Between Requests: 1.0 seconds
  Download Chunk Size: 256 KB

Exclusion Keywords:
  * telephone
  * tender
  * procurement
  * directory
  * annual plan


TROUBLESHOOTING
---------------

1. SSL Certificate Errors
   The script disables SSL verification (verify=False) due to certificate 
   chain issues on the FSC website. This is intentional and necessary.

2. OCR Not Available
   If OCR fails:
   - Install Tesseract OCR (see Requirements section)
   - Ensure pytesseract and pdf2image are installed
   - Set Tesseract path if needed in the script

3. Insufficient Documents Collected
   If fewer documents than target are collected:
   - Adjust page range filters in the script
   - Check exclusion keywords
   - Use --verbose to see what's being filtered out
   - Manually verify source URLs contain enough documents

4. Download Timeouts
   If downloads fail frequently:
   - Increase REQUEST_TIMEOUT value in script
   - Increase MAX_RETRIES count
   - Check your internet connection
   - Try running at different times (server load varies)

5. Memory Issues
   For large collections:
   - Process in smaller batches
   - Don't use --download-reported-pdfs flag
   - Clear PDF folder between runs


KEY FEATURES EXPLAINED
----------------------

Deduplication Strategy:
  1. URL-based tracking per category
  2. SHA256 hash calculation for each PDF
  3. Prevents same document counted multiple times

Smart Filename Handling:
  * Removes special characters
  * Prevents .pdf.pdf extensions
  * Creates safe filesystem names
  * Handles Unicode properly

Error Recovery:
  * Retries failed requests automatically
  * Continues on individual failures
  * Logs warnings for skipped items
  * Graceful degradation (no OCR → text extraction only)

Pagination Support:
  Handles multiple pagination styles:
  - "Next" buttons
  - "Older" links
  - rel="next" attributes
  - Numeric page links


SECURITY & ETHICS
-----------------

  ✓ Rate Limiting: Built-in delays between requests
  ✓ Respectful Scraping: Follows polite scraping practices
  ✓ User Agent: Identifies as standard browser
  ✓ No Authentication Bypass: Only accesses public pages
  ✓ Legal Compliance: Respects robots.txt (when available)


IMPORTANT NOTES
---------------

1. SSL Verification Disabled
   The FSC website has certificate issues; verify=False is intentional
   and necessary for the script to work.

2. Large Downloads
   Reported Judgements PDFs are huge (potentially GBs); they are disabled 
   by default. Use --download-reported-pdfs only if you need them.

3. Scanned PDFs
   Some documents are scanned images and require OCR. Text quality varies
   depending on scan quality.

4. Dynamic Content
   Page structure may change over time. If scraping fails, selectors in
   the script may need updating.

5. Rate Limits
   Be patient with the script. Excessive requests may be blocked by the
   server. Built-in delays help prevent this.


WORKFLOW SUMMARY
----------------

Step 1: Scrape Laws Page
  * Filter PDF links by URL path
  * Assign categories based on path analysis
  * Exclude non-law documents

Step 2: Download and Validate
  * Download candidate PDFs
  * Filter by page ranges per category
  * Cap to target counts (9/4/3)

Step 3: Extract Metadata
  * Count pages in each PDF
  * Extract text samples (first 5 pages)
  * Use OCR fallback for scanned PDFs
  * Calculate SHA256 hash

Step 4: Process Judgements
  * Parse Reported Judgements (metadata only by default)
  * Download Leading Judgements PDFs
  * Extract case information from tables

Step 5: Generate Outputs
  * Build JSON files with structured data
  * Generate README with summary
  * Organize PDFs in designated folder


CUSTOMIZATION
-------------

To customize for your needs:

1. Adjust Selectors
   Modify the SELECTORS dictionary in the script for different page 
   structures

2. Change Targets
   Update TARGET_COUNTS and PAGE_RULES dictionaries

3. Add Categories
   Extend category classification logic in curate_laws()

4. Enhance Extraction
   Improve text extraction or metadata parsing functions


DATA MODELS
-----------

LawRecord:
  - title: Document title
  - category: Rules/Codes | Acts/Ordinances | Orders/Instructions
  - source_url: Source page URL
  - pdf_url: Direct PDF download URL
  - local_path: Path to downloaded PDF
  - pages: Number of pages in PDF
  - text_sample: First 600 characters of text
  - is_scanned: Whether PDF is scanned (requires OCR)
  - sha256: SHA256 hash of PDF file
  - extra: Additional metadata (file size, etc.)

JudgementRecord:
  - case_no: Case number
  - case_title: Full case title
  - subject: Subject matter
  - author_judge: Authoring judge name
  - judgment_date: Date of judgement
  - citations: Legal citations
  - download_link: PDF download link (if available)
  - source_url: Source page URL
  - pages: Number of pages (if PDF downloaded)
  - sha256: SHA256 hash (if PDF downloaded)
  - extra: Additional metadata


TECHNICAL DETAILS
-----------------

Core Functions:

1. ensure_dir(path)
   Creates directory if it doesn't exist

2. safe_filename(name)
   Converts filename to safe format

3. clean_text(text)
   Removes extra whitespace

4. absolute_url(base, href)
   Converts relative URL to absolute

5. http_get(url, session)
   Makes HTTP GET request with retry logic

6. download_file(url, path)
   Downloads file and returns path, SHA256, size

7. guess_pages(pdf_path)
   Extracts page count from PDF

8. extract_text_pdf(pdf_path)
   Extracts text with OCR fallback

9. parse_judgements_from_table(url)
   Parses judgement metadata from HTML table

10. curate_laws(law_pairs, pdf_root)
    Main laws collection function

11. curate_judgements(reported_url, leading_url, pdf_root)
    Main judgements collection function


LOGGING
-------

The script provides detailed logging:

INFO Level (default):
  * Major steps and progress
  * Files written
  * Record counts
  * Warnings for skipped items

DEBUG Level (--verbose):
  * Every HTTP request
  * PDF processing details
  * Filtering decisions
  * Detailed error messages


PERFORMANCE
-----------

Typical Runtime:
  * Laws (16 documents): 5-15 minutes
  * Judgements (metadata only): 10-30 minutes
  * Leading Judgements PDFs: 5-10 minutes
  * Total: ~20-55 minutes (without reported PDFs)

With --download-reported-pdfs:
  * Can take several hours depending on collection size
  * May download 100+ MB to several GB of data


LICENSE
-------

This is an educational project for NLP coursework. Ensure you comply with 
the Federal Shariat Court's terms of service when using this tool.


AUTHOR
------

Created for NLP Assignment - Federal Shariat Court Data Curation


ACKNOWLEDGMENTS
---------------

* Federal Shariat Court - For providing public access to legal documents
* Libraries: requests, BeautifulSoup, pdfplumber, PyPDF2, tqdm
* OCR: Tesseract OCR engine
* Python Community - For excellent documentation and tools


SUPPORT
-------

For issues or questions:
1. Check the Troubleshooting section above
2. Use --verbose flag for detailed logs
3. Verify all dependencies are installed correctly
4. Check that URLs are accessible in your browser
5. Ensure you have sufficient disk space


VERSION HISTORY
---------------

Version 2.0 (Current)
  * Improved category filtering by URL path
  * Enhanced deduplication (URL + SHA256)
  * Fixed .pdf.pdf filename issues
  * Better page range enforcement
  * Separate handling for reported vs leading judgements
  * SSL verification bypass for certificate issues

Version 1.0
  * Initial release
  * Basic scraping and PDF download
  * Simple metadata extraction


LAST UPDATED: 2024

================================================================================
                            END OF README
================================================================================