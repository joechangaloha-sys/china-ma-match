"""Seller documents: upload, text extraction, and proposed financial fields for analyst review.

Uploaded files are untrusted data and all extraction stays local. Each proposed figure keeps its
source document, page, quote, unit and confidence until an analyst confirms it.
"""

import hashlib
import math
import os
import re
import subprocess
import sys
import uuid
import zipfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

from sqlalchemy.orm import Session

from . import auth, config, upload_security
from .datacheck import FIN_FIELDS, years
from .models import Document, ExtractedField, Target, User

AUTO_KIND = "auto"
PROFILE_SOURCE_KINDS = frozenset({"license", "ownership", "staff"})
CHECKLIST = {
    "financials": "近三年财务报表 Financial statements, last 3 years",
    "tax": "纳税申报表 Tax returns",
    "invoices": "开票汇总 VAT invoice summary",
    "license": "营业执照 Business licence",
    "ownership": "股权结构与章程 Ownership and articles",
    "contracts": "主要客户/供应商合同 Key customer and supplier contracts",
    "permits": "资质与许可 Permits and licences",
    "property": "土地/房产/租约 Land, property, lease",
    "staff": "员工花名册与社保 Staff list and social insurance",
    "other": "其他 Other",
    AUTO_KIND: "待识别 Awaiting classification",
}
REQUIRED = ("financials", "tax", "license", "ownership")
ALLOWED = {".pdf": "application/pdf", ".csv": "text/csv", ".txt": "text/plain", ".jpg": "image/jpeg",
           ".jpeg": "image/jpeg", ".png": "image/png", ".xlsx":
           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".docx":
           "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
MAX_BYTES = 20 * 1024 * 1024

LABELS = {
    # Keep the tax concepts before their shorter overlapping labels.  A100000
    # reports all three and they must never be collapsed into "net profit".
    "taxable_income": ["应纳税所得额", "纳税调整后所得", "taxable income"],
    "income_tax": ["实际应纳所得税额", "应纳所得税额", "corporate income tax"],
    "accounting_profit": ["利润总额", "会计利润", "accounting profit", "profit before tax"],
    "revenue": ["营业总收入", "营业收入", "主营业务收入", "revenue"],
    "gross_profit": ["毛利", "gross profit"],
    "net_profit": ["净利润", "net profit", "net income"],
    "total_assets": ["资产总计", "总资产", "total assets"],
    "total_liabilities": ["负债合计", "总负债", "total liabilities"],
    "cash": ["货币资金", "cash"],
}
_NUM = re.compile(r"-?\d[\d,]*\.?\d*")
_YEAR = re.compile(r"(20\d{2})")


def upload_dir() -> Path:
    return Path(config.UPLOAD_DIR)


def save(session: Session, target: Target, user: User | None, kind: str, filename: str, data: bytes,
         content_type: str = "") -> Document:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED:
        raise ValueError("仅支持 PDF、Excel、Word、CSV、TXT、JPG、PNG Unsupported file type.")
    if not data:
        raise ValueError("文件为空 The file is empty.")
    if len(data) > MAX_BYTES:
        raise ValueError("文件超过20MB File is larger than 20 MB.")
    upload_security.validate(ext, data)
    if kind not in CHECKLIST:
        kind = "other"
    folder = upload_dir() / "quarantine" / str(target.id)
    folder.mkdir(parents=True, exist_ok=True)
    stored = folder / f"{uuid.uuid4().hex}{ext}"
    with stored.open("xb") as stream:
        stream.write(data)
    stored.chmod(0o600)
    safe_name = re.sub(r"[^\w.\-（）()一-鿿 ]", "_", Path(filename).name)[:200]
    doc = Document(target_id=target.id, uploaded_by=user.id if user else None, kind=kind, filename=safe_name,
                   stored_path=str(stored), content_type=ALLOWED[ext], size=len(data),
                   sha256=hashlib.sha256(data).hexdigest(), text="", security_status="quarantined")
    target.documents.append(doc)
    session.flush()
    auth.log(session, user, "document_upload", target_id=target.id, document_id=doc.id, filename=safe_name)
    return doc


def scan(session, doc, user):
    if user.role != 'deal_manager' or not user.active:
        raise ValueError('Only an active deal manager may scan files.')
    doc.text = ''
    doc.in_data_room = False
    doc.security_status = 'quarantined'
    doc.scanned_sha256 = ''
    try:
        doc.security_status = upload_security.scan(doc)
    except (ValueError, OSError):
        doc.security_status = 'error'
    doc.scanned_at = datetime.now(timezone.utc)
    if doc.security_status == 'clean':
        doc.scanned_sha256 = doc.sha256
        doc.text = read_text(Path(doc.stored_path))[:200000]
        if doc.kind == AUTO_KIND and (kind := classify(doc.text)):
            doc.kind = kind
            auth.log(session, user, "document_classified", target_id=doc.target_id, document_id=doc.id,
                     kind=kind, method="local_rules")
    auth.log(session, user, 'document_scan', target_id=doc.target_id, document_id=doc.id,
             status=doc.security_status, sha256=doc.sha256)
    return doc.security_status


def read_text(path: Path) -> str:
    # Parsers run outside the web process with bounded CPU, address space and output.
    try:
        result = subprocess.run([sys.executable, '-m', 'mamatch.extract_worker', str(path)],
                                capture_output=True, timeout=60, check=False,
                                env={**os.environ, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'})
        return result.stdout.decode('utf-8')[:200000] if result.returncode == 0 else ''
    except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError):
        return ''


def _read_text_untrusted(path: Path) -> str:
    ext = path.suffix.lower()
    try:
        if ext == ".pdf":
            from pypdf import PdfReader

            pages = PdfReader(str(path)).pages
            text_pages = [(p.extract_text() or '').strip() for p in pages[:100]]
            if any(len(text) >= 20 for text in text_pages):
                ocr_pages = _ocr_pdf_pages(path, len(text_pages)) if any(len(text) < 20 for text in text_pages) else []
                blocks = []
                for i, text in enumerate(text_pages, 1):
                    if len(text) >= 20:
                        blocks.append(f"[page {i} confidence=0.98 source=pdf-text]\n{text}")
                    else:
                        ocr_text, confidence, engine = ocr_pages[i - 1] if i <= len(ocr_pages) else ("", 0.0, "ocr-unavailable")
                        blocks.append(f"[page {i} confidence={confidence:.2f} source={engine}]\n{ocr_text}")
                return "\n".join(blocks)
            return _ocr_pdf(path, len(text_pages))
        if ext in (".jpg", ".jpeg", ".png"):
            text, confidence, engine = _ocr_image(path)
            return f"[page 1 confidence={confidence:.2f} source={engine}]\n{text}" if text else ""
        if ext == ".docx":
            return _read_docx(path)
        if ext == ".xlsx":
            return _read_xlsx(path)
        if ext in (".csv", ".txt"):
            raw = path.read_bytes()
            for enc in ("utf-8-sig", "gb18030"):
                try:
                    return "[page 1]\n" + raw.decode(enc)
                except UnicodeDecodeError:
                    continue
    except Exception:  # a malformed upload must not break the request; the analyst reads it by hand
        return ""
    return ""


def _read_docx(path: Path) -> str:
    """Read paragraph/table text from a validated macro-free OOXML package."""
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    lines = []
    for paragraph in root.iter(ns + "p"):
        text = "".join(node.text or "" for node in paragraph.iter(ns + "t")).strip()
        if text:
            lines.append(text)
    return "[page 1 confidence=0.99 source=docx-text]\n" + "\n".join(lines)


def _read_xlsx(path: Path) -> str:
    """Read displayed cell values without formulas, macros, or external links."""
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            shared = ["".join(node.itertext()) for node in root.findall(f"{{{main}}}si")]
        pages = []
        sheets = sorted(n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))[:50]
        for page, name in enumerate(sheets, 1):
            root = ET.fromstring(archive.read(name))
            rows = []
            for row in root.iter(f"{{{main}}}row"):
                cells = []
                for cell in row.findall(f"{{{main}}}c"):
                    value = cell.find(f"{{{main}}}v")
                    inline = cell.find(f"{{{main}}}is")
                    raw = value.text if value is not None and value.text is not None else (
                        "".join(inline.itertext()) if inline is not None else "")
                    if cell.get("t") == "s" and raw.isdigit() and int(raw) < len(shared):
                        raw = shared[int(raw)]
                    cells.append(raw)
                if any(cells):
                    rows.append("\t".join(cells))
            pages.append(f"[page {page} confidence=0.99 source=xlsx-cell]\n" + "\n".join(rows))
    return "\n".join(pages)


def _ocr_image(path: Path) -> tuple[str, float, str]:
    """Local OCR only: Tesseract when configured, otherwise macOS Vision."""
    tesseract = next((p for p in ("/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract", "/usr/bin/tesseract")
                      if Path(p).is_file()), "")
    if tesseract:
        result = subprocess.run([tesseract, str(path), "stdout", "-l", "chi_sim+eng", "--psm", "6", "tsv"],
                                capture_output=True, timeout=30, check=False)
        if result.returncode == 0:
            lines, confidences = {}, []
            for line in result.stdout.decode("utf-8", "replace").splitlines()[1:]:
                cols = line.split("\t")
                if len(cols) == 12 and cols[11].strip():
                    lines.setdefault(tuple(cols[1:5]), []).append(cols[11].strip())
                    try:
                        if float(cols[10]) >= 0:
                            confidences.append(float(cols[10]) / 100)
                    except ValueError:
                        pass
            if lines:
                return "\n".join(" ".join(words) for words in lines.values()), sum(confidences) / len(confidences) if confidences else 0.5, "tesseract-local"
    runner = Path(__file__).resolve().parents[2] / "scripts" / "local_ocr.swift"
    if sys.platform == "darwin" and runner.is_file():
        result = subprocess.run(["/usr/bin/swift", str(runner), str(path)], capture_output=True, timeout=45, check=False)
        if result.returncode == 0:
            lines = result.stdout.decode("utf-8", "replace").splitlines()
            if lines:
                try:
                    confidence = float(lines[0].removeprefix("CONFIDENCE="))
                except ValueError:
                    confidence = 0.5
                return "\n".join(lines[1:]), confidence, "apple-vision-local"
    try:
        import onnxruntime as ort
        from rapidocr_onnxruntime import RapidOCR
        ort.disable_telemetry_events()
        from PIL import Image, ImageOps
        import numpy as np

        with Image.open(path) as original:
            if original.width * original.height > 16_000_000:
                return "", 0.0, "ocr-unavailable"
            image = ImageOps.exif_transpose(original).convert("RGB")
        engine = RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)
        result, _ = engine(np.asarray(image)[:, :, ::-1].copy())
        if not result or sum(float(row[2]) for row in result) / len(result) < .8:
            adjusted = ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=1).convert("RGB")
            retry, _ = engine(np.asarray(adjusted))
            if retry and sum(float(row[2]) for row in retry) > sum(float(row[2]) for row in result or []):
                result = retry
        if result:
            lines = [str(row[1]).strip() for row in result if len(row) >= 3 and str(row[1]).strip()]
            confidences = [float(row[2]) for row in result if len(row) >= 3]
            if lines:
                return "\n".join(lines), sum(confidences) / len(confidences), "rapidocr-local"
    except Exception:
        pass
    return "", 0.0, "ocr-unavailable"


def _ocr_pdf_pages(path: Path, page_count: int) -> list[tuple[str, float, str]]:
    """Rasterise PDF pages locally and return OCR text/confidence/engine per page."""
    import tempfile
    pages = []
    with tempfile.TemporaryDirectory(prefix="mamatch-ocr-") as folder:
        prefix = Path(folder) / "page"
        try:
            result = subprocess.run(["pdftoppm", "-png", "-scale-to", "2200", "-f", "1", "-l", str(min(page_count, 12)),
                                     str(path), str(prefix)], capture_output=True, timeout=20, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return []
        if result.returncode:
            return []
        for image in sorted(Path(folder).glob("page-*.png")):
            pages.append(_ocr_image(image))
    return pages


def _ocr_pdf(path: Path, page_count: int) -> str:
    """Rasterise scanned PDF pages locally and OCR each page; no network calls."""
    return "\n".join(f"[page {page} confidence={confidence:.2f} source={engine}]\n{text}"
                     for page, (text, confidence, engine) in enumerate(_ocr_pdf_pages(path, page_count), 1))


def missing_kinds(target: Target) -> list[str]:
    have = {d.kind for d in target.documents if upload_security.usable(d)}
    return [k for k in REQUIRED if k not in have]


def _to_rmb_m(value: float, unit: str) -> float:
    return {"元": value / 1_000_000, "万元": value / 100, "百万元": value, "千元": value / 1000}.get(unit, value)


def _doc_unit(text: str) -> str:
    m = re.search(r"单位[:：\s]*(人民币)?\s*(百万元|千元|万元|元)", text)
    if m:
        return m.group(2)
    if re.search(r"RMB\s*(m|million)", text, re.I):
        return "百万元"
    return ""


def extract_rules(doc: Document) -> list[dict]:
    """Label + year-column heuristics for simple statements and CSV exports."""
    if doc.kind == AUTO_KIND or doc.kind in PROFILE_SOURCE_KINDS:
        return []
    text = doc.text or ""
    if doc.kind == "tax" or re.search(r"(?<![A-Z0-9])A(?:100000|105000)(?![A-Z0-9])",
                                      unicodedata.normalize("NFKC", text), re.I):
        return _extract_tax_form(text, implicit_form=doc.kind == "tax")
    unit = _doc_unit(text)
    out, page, cols, page_confidence, current_year = [], 1, [], 1.0, years()[-1]
    for line in text.splitlines():
        if m := re.match(r"\[page (\d+)(?: confidence=([0-9.]+))?", line):
            page = int(m.group(1))
            page_confidence = float(m.group(2) or 1.0)
            continue
        found_years = _YEAR.findall(line)
        if len(found_years) == 1:
            current_year = found_years[0]
        low = line.lower()
        label = next((f for f, words in LABELS.items() if any(w in low for w in words)), None)
        if label is None:
            if len(found_years) >= 2:
                cols = found_years  # a header row such as "项目, 2023, 2024, 2025"
            continue
        if label == "gross_profit" and "率" in line:
            continue
        rest = line
        for w in LABELS[label]:
            rest = re.sub(re.escape(w), " ", rest, flags=re.I)
        # Split CSV/tab cells, but keep thousands separators ("1,260" stays one number; "10400,11800" is two).
        cells = re.split(r"[\t;|]|,(?!\d{3}(?:\D|$))", rest)
        nums = [n for c in cells for n in _NUM.findall(c) if not _YEAR.fullmatch(n.replace(",", ""))]
        values = [float(n.replace(",", "")) for n in nums if n.strip("-,.")]
        if not values:
            continue
        if cols and len(cols) >= len(values):
            periods = cols[-len(values):]
        elif len(found_years) == 1:
            periods = found_years  # "2025年营业收入 1,260万元"
        else:
            periods = [current_year]
        for period, v in zip(periods, values[-len(periods):]):
            u = unit or ("元" if abs(v) >= 1_000_000 else "万元")
            out.append({"period": period, "field": label, "value": round(_to_rmb_m(v, u), 3), "unit_in_source": u,
                        "page": page, "quote": line.strip()[:300],
                        "confidence": min(page_confidence, 0.88 if cols else 0.72)})
    return out


_TAX_LABELS = {
    "营业收入": "revenue",
    "利润总额": "accounting_profit",
    "净利润": "net_profit",
    "纳税调整后所得": "post_adjustment_income",
    "应纳税所得额": "taxable_income",
    "应纳所得税额": "income_tax",
    "实际应纳所得税额": "actual_income_tax",
    "纳税调整增加额": "tax_adjustment_increase",
    "纳税调整减少额": "tax_adjustment_decrease",
}
_TAX_ROW = re.compile(
    r"^(?:\d{1,3}[.、\s]+)?(?:[一二三四五六七八九十]+、)?(?:加[:：]|减[:：]|其中[:：])?\s*"
    r"(" + "|".join(sorted(_TAX_LABELS, key=len, reverse=True)) + r")"
    r"\s*(?:\(.*?\))?\s*[:：]?(?:\s+|(?=\|))(.+)$"
)
_TAX_AMOUNT = re.compile(r"(-?[\d,]+(?:\.\d+)?|\([\d,]+(?:\.\d+)?\))\s*(百万元|万元|千元|元)?")
_TAX_FORM = re.compile(
    r"^(?:(?:20\d{2}\s*年度\s*)?(?:附表|表)?\s*([AB]\d{6})(?!\d)"
    r"|(?:20\d{2}\s*年度\s*)?(?:中华人民共和国)?"
    r"(?:企业所得税.*申报(?:主表|表)|纳税调整项目明细表).*?([AB]\d{6})(?!\d))", re.I
)


def classify(text: str) -> str | None:
    """Identify supported sources from their cleared text, never their filename."""
    normalized = unicodedata.normalize("NFKC", text)
    lines = [line.strip() for line in normalized.splitlines() if line.strip() and not line.startswith("[page ")]
    opening = lines[:16]
    header = "\n".join(opening)
    if any((match := _TAX_FORM.match(line)) and (match[1] or match[2]).upper() in {"A100000", "A105000"}
           for line in opening):
        return "tax"
    if re.search(r"^(?:中华人民共和国)?企业所得税.{0,16}纳税申报|^纳税调整项目明细表|^corporate income tax return",
                 header, re.I | re.M):
        return "tax"
    if re.search(r"^\s*(?:营业执照|business licen[cs]e)\b|^\s*营业执照\s*(?:\(|$)", header, re.I | re.M):
        return "license"
    if re.search(r"^\s*(?:股权结构|股东名册|shareholder register|ownership structure)\s*[:(]|"
                 r"^\s*(?:股权结构|股东名册|公司章程)\s*$", header, re.I | re.M):
        return "ownership"
    if re.search(r"^\s*(?:员工花名册|员工名册|工资表|employee roster|payroll register)(?:\s*[:(]|\s*$)",
                 header, re.I | re.M):
        return "staff"
    if not _doc_unit(normalized):
        return None
    if re.search(r"^(?:(?:20\d{2}\s*年(?:度)?|三年)\s*)?"
                 r"(?:财务报表|资产负债表|利润表|现金流量表|income statement|balance sheet|cash flow statement)",
                 header, re.I | re.M) and _YEAR.search(header):
        return "financials"
    year_header = any(len(set(_YEAR.findall(line))) >= 2 and re.match(r"^(?:项目|科目|年度|year|metric)\b", line, re.I)
                      for line in opening)
    financial_rows = sum(bool(re.match(r"^(?:营业收入|营业成本|利润总额|净利润|资产总计|负债合计|revenue|net profit)"
                                       r"(?:\s|[|,:])", line, re.I)) for line in lines)
    if year_header and financial_rows >= 2:
        return "financials"
    return None
_TAX_PERIOD_LINE = re.compile(r"(?:(?:申报年度|所属年度|纳税年度|税款所属期(?:间)?)\s*[:：]?\s*"
                              r"(20\d{2})\s*(?:年度|年)?|(20\d{2})\s*年(?:度)?)$")
_TAX_DATE_RANGE = re.compile(r"^自?\s*20\d{2}(?:[-/.]\d{1,2}[-/.]\d{1,2}|年\d{1,2}月\d{1,2}日)"
                             r"\s*(?:至|到|—|~)\s*20\d{2}"
                             r"(?:[-/.]\d{1,2}[-/.]\d{1,2}|年\d{1,2}月\d{1,2}日)$")
_TAX_PERIOD_LABEL = re.compile(r"^税款所属期(?:间)?\s*[:：]?")
_TAX_UNIT_LINE = re.compile(r"^\s*\(?(?:金额单位|计量单位|单位)\s*[:：]?\s*"
                            r"(?:人民币\s*)?(百万元|万元|千元|元)\s*\)?"
                            r"(?:\s*\(列至角分\))?"
                            r"(?:\s*币种\s*[:：]?\s*人民币)?\s*$")
_TAX_YEAR_CELL = re.compile(r"(20\d{2})\s*(?:年度|年)?$")
_TAX_PAGE = re.compile(r"\[page (\d+)(?: confidence=([0-9.]+) source=[\w-]+)?\]")


def _tax_periods(line, awaiting_period=False):
    if match := _TAX_PERIOD_LINE.fullmatch(line):
        return (match[1] or match[2],)
    if _TAX_PERIOD_LABEL.match(line) or (awaiting_period and _TAX_DATE_RANGE.fullmatch(line)):
        return tuple(dict.fromkeys(_YEAR.findall(line)))
    return ()


def _tax_year_columns(line):
    line = line.strip("| ")
    cells = (re.split(r"\s*[|\t]\s*", line) if "|" in line or "\t" in line
             else re.split(r"\s+", re.sub(r"(20\d{2})\s+(年(?:度)?)", r"\1\2", line)))
    if cells and cells[0] == "行次":
        cells = cells[1:]
    if not cells or cells[0] not in ("项目", "科目", "年度", "金额"):
        return ()
    years = [_TAX_YEAR_CELL.fullmatch(cell) for cell in cells[1:]]
    if len(years) >= 2 and all(years) and len({match[1] for match in years}) == len(years):
        return tuple(match[1] for match in years)
    return ()


def _tax_amounts(text, count):
    # Preserve explicit empty cells instead of shifting their neighbour into the wrong year.
    if "|" in text or "\t" in text:
        cells = re.split(r"[|\t]", text.removeprefix("|"))
        if text.endswith("|"):
            cells.pop()
        return [_TAX_AMOUNT.fullmatch(cell.strip()) for cell in cells] if len(cells) == count else []
    if count == 1:
        return [_TAX_AMOUNT.fullmatch(text)]
    matches = list(_TAX_AMOUNT.finditer(text))
    if (len(matches) == count and not text[:matches[0].start()].strip()
            and not text[matches[-1].end():].strip()
            and all(text[left.end():right.start()].isspace() for left, right in zip(matches, matches[1:]))):
        return matches
    return []


def _extract_tax_form(text, *, implicit_form=False):
    """Extract separate annual returns or columns headed by distinct fiscal years."""
    rows, page, confidence = [], 1, .72
    has_heading = any(_TAX_FORM.match(unicodedata.normalize("NFKC", line).strip()) for line in text.splitlines())
    active, period, unit, columns, schedule_columns = implicit_form and not has_heading, None, "", (), False
    leading_period, leading_unit, awaiting_period = None, "", False

    def add(field, year, value, amount_unit, original):
        if math.isfinite(value):
            rows.append({"period": year, "field": field, "value": _to_rmb_m(value, amount_unit),
                         "unit_in_source": amount_unit, "page": page, "quote": original.strip()[:300],
                         "confidence": confidence})

    for original in text.splitlines():
        line = unicodedata.normalize("NFKC", original).strip()
        if marker := _TAX_PAGE.fullmatch(line):
            page, confidence = int(marker[1]), min(float(marker[2] or 1), .72)
            continue
        if not line:
            continue
        if heading := _TAX_FORM.match(line):
            active = (heading[1] or heading[2]).upper() in {"A100000", "A105000"}
            heading_year = re.search(r"(20\d{2})\s*年度", line)
            period = (heading_year[1] if heading_year else leading_period) if active else None
            unit = leading_unit if active else ""
            columns, schedule_columns = (), False
            leading_period, leading_unit, awaiting_period = None, "", False
            continue
        if periods := _tax_periods(line, awaiting_period):
            next_period = periods[0] if len(periods) == 1 else None
            if period is not None and next_period != period:
                unit, schedule_columns = "", False
            period, columns, leading_period = next_period, (), next_period
            awaiting_period = False
            if next_period and (specified_unit := _doc_unit(line)):
                unit = leading_unit = specified_unit
            continue
        awaiting_period = bool(_TAX_PERIOD_LABEL.fullmatch(line))
        if _TAX_PERIOD_LABEL.match(line):
            period, columns, unit, schedule_columns = None, (), "", False
            leading_period, leading_unit = None, ""
            continue
        if unit_match := _TAX_UNIT_LINE.fullmatch(line):
            unit = leading_unit = unit_match[1]
            continue
        leading_period, leading_unit = None, ""
        if not active:
            continue
        # An unsupported comparison header ends the preceding column association.
        if new_columns := _tax_year_columns(line):
            columns, schedule_columns = new_columns, False
            continue
        if re.search(r"账载金额\s+税收金额\s+调增金额\s+调减金额", line):
            columns, schedule_columns = (), True
            continue
        if len(_YEAR.findall(line)) >= 2 and re.match(r"(?:行次|项目|科目|年度|金额)\b", line):
            columns, period = (), None
            continue
        if schedule_columns:
            if period and unit and (total := re.fullmatch(
                r"(?:\d{1,3}\s+)?合计(?:\([^)]*\))?\s+\*\s+\*\s+(\d[\d,]*(?:\.\d+)?)\s+(\d[\d,]*(?:\.\d+)?)",
                line,
            )):
                for field, amount in zip(("tax_adjustment_increase", "tax_adjustment_decrease"), total.groups()):
                    add(field, period, float(amount.replace(",", "")), unit, original)
            continue
        # OCR sometimes removes the space immediately before an amount.
        line = re.sub(r"(?<=[额入润得])(?=[-\d(])", " ", line)
        match = _TAX_ROW.fullmatch(line)
        row_years = columns or ((period,) if period else ())
        if not match or not row_years:
            continue
        for year, amount_match in zip(row_years, _tax_amounts(match[2], len(row_years))):
            if not amount_match or not (amount_unit := amount_match[2] or unit):
                continue
            amount = amount_match[1].replace(",", "")
            value = -float(amount[1:-1]) if amount.startswith("(") else float(amount)
            add(_TAX_LABELS[match[1]], year, value, amount_unit, original)
    return rows


def extract(session: Session, doc: Document, user: User | None = None, use_llm: bool = False) -> list[ExtractedField]:
    """Extract locally, including when older callers still pass use_llm."""
    if not upload_security.usable(doc):
        raise ValueError("文件尚未通过安全检查 File has not passed security checks.")
    rows, method = extract_rules(doc), "rules"
    out = []
    existing = {(f.period, f.field, round(f.value, 6), f.page, f.quote) for f in doc.target.fields
                if f.document_id == doc.id}
    for r in rows:
        if r["field"] not in FIN_FIELDS:
            continue
        key = (str(r["period"])[:10], r["field"], round(float(r["value"]), 6), r.get("page"), r.get("quote", "")[:300])
        if key in existing:
            continue
        existing.add(key)
        f = ExtractedField(target_id=doc.target_id, document_id=doc.id, period=key[0], field=r["field"],
                           value=r["value"], unit_in_source=r["unit_in_source"], page=r.get("page"),
                           quote=r.get("quote", "")[:300], confidence=float(r.get("confidence", 0.5)), method=method)
        doc.target.fields.append(f)
        out.append(f)
    session.flush()
    auth.log(session, user, "extraction_run", target_id=doc.target_id, document_id=doc.id, fields=len(out),
             method=method)
    return out


def transcribe(session, doc, user, period, field, value, unit, page, quote):
    """Create a source-linked proposal for handwritten or unreadable figures."""
    if not user.active or user.role != "deal_manager" or not upload_security.usable(doc):
        raise ValueError("Only security-cleared documents can be transcribed.")
    if (not _YEAR.fullmatch(period) or field not in FIN_FIELDS or
            unit not in {"元", "千元", "万元", "百万元"} or not 1 <= page <= 10000 or
            not math.isfinite(value) or abs(value) > 1e15 or not quote.strip() or len(quote) > 300):
        raise ValueError("Enter a valid year, metric, amount, unit, page and source transcription.")
    proposal = ExtractedField(target=doc.target, document=doc, period=period, field=field,
                              value=_to_rmb_m(value, unit), unit_in_source=unit, page=page,
                              quote=quote.strip(), confidence=0, method="manual")
    session.add(proposal)
    session.flush()
    auth.log(session, user, "field_transcribed", target_id=doc.target_id, document_id=doc.id,
             field=field, period=period, page=page)
    return proposal


def review(session: Session, f: ExtractedField, user: User, confirm: bool, value: float | None = None) -> None:
    """Analyst decision. Confirming (optionally with a corrected value) writes it into the financials."""
    if confirm and not upload_security.usable(f.document):
        raise ValueError("文件尚未通过安全检查 File has not passed security checks.")
    if value is not None and not math.isfinite(value):
        raise ValueError("数值必须为有限数字 The value must be finite.")
    corrected = value is not None and abs(value - f.value) > 1e-9
    f.status = "confirmed" if confirm else "rejected"
    f.reviewed_by, f.reviewed_at = user.id, datetime.now(timezone.utc)
    if confirm:
        if corrected:
            f.value = value
        fin = dict(f.target.financials or {})
        fin[f.period] = {**fin.get(f.period, {}), f.field: f.value}
        f.target.financials = fin
        for other in f.target.fields:  # one confirmed figure per period and field
            if (other is not f and other.period == f.period and other.field == f.field
                    and other.status in {"proposed", "confirmed"}):
                other.status = "rejected"
    auth.log(session, user, "field_review", target_id=f.target_id, document_id=f.document_id, field=f.field,
             period=f.period, decision=f.status, corrected=corrected)
