# Intelligent Teaser Construction Studio

## Scope and control model

In a mandate's Teaser Studio, choose or drop a mixed set of up to 50 files and 20 MB total and select
**Upload and create a review draft**. The browser queues only the new files for scanning and local processing, one at a
time. You can add another batch to the same mandate later. Each completed file keeps its results if the
browser closes. Use **Process pending files** to resume. Without JavaScript, use the individual scan buttons.
Previously cleared files keep their scan state and duplicate extraction results are skipped.

Automatic classification uses text and OCR after local malware clearance. It identifies supported tax forms,
financial statements and recognisable licence, ownership and payroll material. Review an inconclusive type
manually in the document list. For licences, ownership and other qualitative evidence, record verified
anonymous disclosures in the profile editor. A failed scan leaves that document unavailable.

After processing, the browser opens an internal review draft. It shows financial bands from available
evidence, labels unconfirmed figures and withholds disputed amounts. Missing values are marked as missing.
The view has no export, approval or circulation controls and creates no saved teaser.
Use **Open the review draft** for files already processed, or **Upload and identify** to receive files
without opening the preview.

Select **Review figures and original sources**, confirm, correct or reject individual values, and then select **Draft both editions**.
The latest source year needs confirmed revenue and net profit. Repeating the action with identical
inputs reuses the latest draft in each language. Each saved draft offers two PDF previews and downloads: a brief and an institutional edition.
The institutional edition separates the investment, financial and business overview from the
transaction structure and buyer profile. It uses the saved anonymised snapshot and known transaction
labels. It omits exact figures, unknown terms and private authoring evidence.
Claim-level evidence review, re-identification checks and seller approval still govern release.

The studio extends the existing seller-document workflow; it does not bypass it. Every file is format-validated,
stored with mode `0600` under quarantine, scanned by the configured local ClamAV service, integrity-checked before
use, and audit-logged. A failed, unavailable or stale scanner leaves the file unusable. No confidential document
is sent to an external AI provider. Extraction is deterministic and local.

Proposed figures do not update the mandate. A deal manager must confirm or correct each figure. Only confirmed
latest-year revenue and net profit can seed a teaser. Teasers remain drafts and continue through claim-level evidence
review, re-identification checks, deal-manager approval and seller approval. Nothing is published automatically.

## Supported inputs

- Text PDF via `pypdf`; scanned PDF pages are rasterised locally with `pdftoppm` and passed to local OCR.
- PNG/JPEG via local Tesseract `chi_sim+eng` where installed, macOS Vision when available, or the bundled
  RapidOCR/ONNX Chinese model fallback. No OCR path calls a network service.
- XLSX and DOCX via bounded, read-only OOXML parsing after macro, embedding, external-link and zip-bomb checks.
- UTF-8/GB18030 CSV and TXT.

Parser work runs in the existing child process with CPU, memory, time and output bounds. OCR images use temporary
local files that are removed by the operating system temporary-directory context.

## Tax and financial mapping

The A100000/A105000 extraction recognises annual revenue, accounting profit, net profit, taxable income and income
tax as different concepts. Financial-statement fields also include gross profit, assets, liabilities and cash. Values
are normalised to RMB millions while retaining the printed unit. Three-year reconciliation groups values by fiscal
year and concept; a difference greater than 1% (minimum RMB 0.01m) is shown as a source conflict.

Automated questions cover missing three-year fields, conflicting source values, large accounting-to-tax adjustments,
unusual tax rates and the existing financial/commercial/legal anomaly rules. Questions do not resolve findings or
create facts.

## Fictional acceptance packages

- `project-orchid`: stable profitable precision-equipment business; steadily rising revenue and taxable-income
  adjustments above accounting profit.
- `project-ember`: industrial-services business with a sharp revenue decline, loss year, recovery and a material
  accounting-to-tax reconciliation.

Each package includes three A100000 PDFs, an A105000 DOCX and scanned PNG, a three-year XLSX and fictional licence/ownership DOCX.
The ZIPs are for upload convenience. Regenerate them with:

```bash
uv run python scripts/build_fictional_packages.py
```


## Multiple fiscal years in one tax document

A single uploaded tax document can contain consecutive A100000/A105000 forms or explicitly
year-labelled comparison columns. The parser uses the year and amount unit for the relevant
form or column, and preserves source pages and units for each proposed amount. It leaves
unlabelled years, ambiguous columns and rows without a reliable unit for manual review.
Confirm each amount in the Studio to write it into its own fiscal year without replacing other
years. Taxable income, accounting profit and net profit remain separate measures.

## Expanded institutional profile

Three consecutive fiscal years appear when year-by-year revenue and net profit have been confirmed
from security-cleared tax returns or financial statements. Accounting profit appears where confirmed.
Unresolved source conflicts keep the affected measure out. The PDF discloses only ranges, while
the internal reconciliation retains exact values, source pages and document evidence.

A deal manager can save anonymised Chinese and English business and customer descriptions, operating
history, local competition, licence and ownership summaries, and confirmed outstanding-debt status
and creditor classes. Use only verified evidence. Licence and ownership summaries require a cleared
registration or ownership document. Use the existing claim review to bind the text to the relevant
document before release. The export excludes original records and exact identifiers. Transaction
sections use the saved sale reason, stake structure and agreed founder handover terms.

## Verification

```bash
MAMATCH_LLM=off uv run pytest
MAMATCH_LLM=off uv run pytest tests/test_teaser_studio.py
```

The focused suite verifies exact, different outputs for both companies, source/page/text/confidence retention,
idempotent extraction, confirmation gating, anonymisation and valid PDF generation.

## Limitations

The standard Docker image installs AR PL UMing and embeds its Chinese font subset in teaser PDFs.
Outside Docker, the exporter uses the same font at its Debian package path or the system Songti font on macOS.
On other installs, the legacy Chinese PDF fallback depends on the viewer's CJK fonts.

- For handwriting or unclear scans, open the security-cleared original and use the studio transcription form.
  Enter the printed amount and unit, fiscal year, page and source wording. Confirm the proposal in the
  mandate document review table. Automatic Chinese handwriting recognition remains unverified.
- For a password-protected file, the authorised holder can save an unencrypted copy in a trusted local
  desktop app or request a copy from the issuer. Retain the original in the approved record store and
  upload the copy through normal quarantine. Easy Deal does not collect document passwords.
- OCR rasterises the first 12 PDF pages. For later pages, use a smaller source export with a recorded
  page mapping or transcribe from the cleared original.
- The parser distinguishes income after tax adjustments, taxable income, assessed income tax and actual
  tax payable. Ambiguous rows and unclear reporting units or periods require analyst review.
  Official references: [A100000](https://12366.chinatax.gov.cn/bzds/056/056.html) and
  [A105000](https://12366.chinatax.gov.cn/bzds/053/053.html).
- The PDF is a professional draft, not a fairness opinion, audit report or automatically releasable document.
- The Docker image includes Poppler and the ClamAV command-line scanner. Configure the existing
  MAMATCH_CLAMD_SOCKET for a locally maintained daemon or set MAMATCH_CLAMSCAN_PATH to /usr/bin/clamscan
  and mount a current signature database at the scanner's default database location. Without current
  signatures, uploads remain quarantined.
