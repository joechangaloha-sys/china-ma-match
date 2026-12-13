# Intelligent Teaser Construction Studio

## Scope and control model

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

## Verification

```bash
MAMATCH_LLM=off uv run pytest
MAMATCH_LLM=off uv run pytest tests/test_teaser_studio.py
```

The focused suite verifies exact, different outputs for both companies, source/page/text/confidence retention,
idempotent extraction, confirmation gating, anonymisation and valid PDF generation.

## Limitations

- OCR accuracy depends on scan quality. Low-confidence text must be checked against the rendered original.
- Complex merged spreadsheets, handwritten returns and password-protected files are not supported.
- A100000 and common supporting schedules are recognised by labels; this is not a tax-opinion engine.
- The PDF is a professional draft, not a fairness opinion, audit report or automatically releasable document.
- Scanner installation remains an operator responsibility; the application fails closed if it is unavailable.
