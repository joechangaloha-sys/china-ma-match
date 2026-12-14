from pathlib import Path

from sqlalchemy import select

from mamatch import config, documents, pdf_export, teaser_studio
from mamatch.models import Document, Target, User
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_tax_form_preserves_distinct_tax_bases_and_skips_ambiguous_rows():
    text = ("[page 1 confidence=0.98 source=pdf-text]\nA100000\n"
            "税款所属期间：2025-01-01 至 2025-12-31\n金额单位：元\n"
            "13 三、利润总额（10+11-12） 1,000,000\n"
            "19 四、纳税调整后所得（13-14+15） 1,100,000\n"
            "23 五、应纳税所得额（19-22） 900,000\n"
            "实际应纳所得税额 225,000\n"
            "净利润 100 200\n应纳税所得额同比增长 10%")
    result = documents.extract_rules(Document(text=text))
    assert {row["field"]: row["value"] for row in result} == {
        "accounting_profit": 1, "post_adjustment_income": 1.1, "taxable_income": .9,
        "actual_income_tax": .225,
    }
    assert documents.extract_rules(Document(text=text.replace("金额单位：元", ""))) == []


def test_a105000_totals_preserve_column_direction():
    rows = documents.extract_rules(Document(text=(
        "附表A105000（虚构）\n2025年度\n单位：万元\n行次 项目 账载金额 税收金额 调增金额 调减金额\n"
        "45 合计（1+12+31+36） * * 180 45\n"
    )))
    assert [(r["field"], r["value"]) for r in rows] == [
        ("tax_adjustment_increase", 1.8), ("tax_adjustment_decrease", .45)
    ]


def test_combined_tax_pdf_saves_each_confirmed_amount_to_its_own_year(seeded, clean_file, tmp_path):
    from pypdf import PdfWriter

    writer = PdfWriter()
    for year in (2023, 2024):
        writer.append(ROOT / f"demo_packages/project-orchid/A100000-{year}.pdf")
    combined = tmp_path / "two-year-tax-returns.pdf"
    writer.write(combined)
    manager = seeded.scalar(select(User).where(User.role == "deal_manager"))
    target = seeded.scalar(select(Target).where(Target.code_name == "Project Delta"))
    target.financials = {"2022": {"revenue": 80}}
    source = Document(target=target, filename=combined.name, kind="tax", stored_path="")
    seeded.add(source)
    seeded.flush()
    clean_file(source)
    source.text = documents._read_text_untrusted(combined)
    extracted = documents.extract(seeded, source, manager)
    revenue = [row for row in extracted if row.field == "revenue"]
    assert [(row.period, row.value, row.page) for row in revenue] == [("2023", 96, 1), ("2024", 108, 2)]
    assert target.financials == {"2022": {"revenue": 80}}
    for row in revenue:
        documents.review(seeded, row, manager, True)
    seeded.flush()
    seeded.refresh(target)
    assert target.financials == {"2022": {"revenue": 80}, "2023": {"revenue": 96}, "2024": {"revenue": 108}}
    assert documents.extract(seeded, source, manager) == []


def test_tax_blocks_use_their_own_unit_and_keep_continuation_pages():
    text = (
        "[page 1 confidence=0.98 source=pdf-text]\n"
        "2021 年度案例曾使用万元作为讲解单位。\n"
        "A100000 企业所得税年度纳税申报主表\n"
        "税款所属期间：\n2024年1月1日至2024年12月31日\n金额单位：人民币元（列至角分）\n"
        "1 利润总额 890,000.00\n"
        "[page 2 confidence=0.98 source=pdf-text]\n"
        "23 应纳税所得额 890,000.00\n"
        "A100000 企业所得税年度纳税申报主表\n申报年度：2025年\n金额单位：万元\n"
        "营业收入 320\n"
        "B100000 其他申报表\n2026年度\n金额单位：万元\n营业收入 999\n"
    )
    rows = documents.extract_rules(Document(text=text, kind="tax"))
    assert [(row["period"], row["field"], row["value"], row["unit_in_source"], row["page"]) for row in rows] == [
        ("2024", "accounting_profit", .89, "元", 1),
        ("2024", "taxable_income", .89, "元", 2),
        ("2025", "revenue", 3.2, "万元", 2),
    ]


def test_tax_comparison_requires_explicit_year_columns_and_rejects_ranges():
    text = (
        "A100000\n单位：元\n项目 | 2025 年度 | 2024 年度\n"
        "1 营业收入 | 3,200,000 | 2,600,000\n"
        "13 利润总额 320-260\n"
        "23 应纳税所得额 | | 890,000\n"
        "科目 2025年度 2024年度 同比\n"
        "营业收入 3,200,000 2,600,000 23.1\n"
    )
    rows = documents.extract_rules(Document(text=text, kind="tax"))
    assert [(row["period"], row["field"], row["value"]) for row in rows] == [
        ("2025", "revenue", 3.2), ("2024", "revenue", 2.6), ("2024", "taxable_income", .89),
    ]


def test_transcription_requires_clearance_and_confirmed_original(seeded, clean_file):
    manager = seeded.scalar(select(User).where(User.role == "deal_manager"))
    target = seeded.scalar(select(Target).where(Target.code_name == "Project Delta"))
    target.financials = {"2025": {"revenue": 10, "net_profit": 1}}
    doc = Document(target=target, filename="scan.txt", kind="financials", stored_path="")
    seeded.add(doc)
    seeded.flush()
    def propose(field, value):
        return documents.transcribe(seeded, doc, manager, "2025", field, value, "万元", 1, "原文数值")
    with pytest.raises(ValueError, match="security-cleared"):
        propose("revenue", 1000)
    clean_file(doc)
    revenue, profit = propose("revenue", 1000), propose("net_profit", 100)
    assert revenue.status == "proposed" and revenue.method == "manual"
    with pytest.raises(ValueError, match="confirmed"):
        teaser_studio.draft(seeded, target, "en")
    for row in (revenue, profit):
        documents.review(seeded, row, manager, True)
    assert teaser_studio.draft(seeded, target, "en").status == "draft"
    Path(doc.stored_path).write_bytes(b"changed")
    with pytest.raises(ValueError, match="confirmed"):
        teaser_studio.draft(seeded, target, "en")


def _load_package(session, target, manager, slug, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "UPLOAD_DIR", str(tmp_path))
    folder = ROOT / "demo_packages" / slug
    for source in sorted(folder.iterdir()):
        if source.suffix.lower() not in documents.ALLOWED:
            continue
        kind = "tax" if "A100000" in source.name or "A105000" in source.name else (
            "financials" if source.suffix == ".xlsx" else "license")
        doc = documents.save(session, target, manager, kind, source.name, source.read_bytes())
        doc.security_status = "clean"
        doc.scanned_sha256 = doc.sha256
        doc.text = documents.read_text(Path(doc.stored_path))
    session.flush()
    return teaser_studio.extract_all(session, target, manager, use_llm=False)


def test_pdf_docx_xlsx_extraction_preserves_page_text_and_confidence():
    pdf = documents._read_text_untrusted(ROOT / "demo_packages/project-orchid/A100000-2025.pdf")
    word = documents._read_text_untrusted(ROOT / "demo_packages/project-orchid/A105000纳税调整项目明细表.docx")
    excel = documents._read_text_untrusted(ROOT / "demo_packages/project-orchid/三年财务报表.xlsx")
    assert "[page 1 confidence=0.98 source=pdf-text]" in pdf
    assert "应纳税所得额 1800" in pdf and "A105000" in word and "纳税调增" in word
    assert "营业收入\t9600\t10800\t12600" in excel


def test_local_chinese_ocr_reads_fictional_scan_without_network():
    text = documents._read_text_untrusted(ROOT / "demo_packages/project-orchid/A105000扫描件.png")
    assert "source=rapidocr-local" in text or "source=tesseract-local" in text or "source=apple-vision-local" in text
    assert "利润总额1700" in text.replace(" ", "")
    assert "应纳税所得额1800" in text.replace(" ", "")


def test_two_fictional_packages_produce_different_accurate_results(seeded, tmp_path, monkeypatch):
    manager = seeded.scalar(select(User).where(User.role == "deal_manager"))
    targets = seeded.scalars(select(Target).order_by(Target.id).limit(2)).all()
    expected = {
        "project-orchid": {("2025", "revenue"): 126, ("2025", "accounting_profit"): 17,
                            ("2025", "net_profit"): 12.8, ("2025", "taxable_income"): 18},
        "project-ember": {("2025", "revenue"): 91, ("2025", "accounting_profit"): 6,
                           ("2025", "net_profit"): 4.2, ("2025", "taxable_income"): 11},
    }
    results = []
    for target, slug in zip(targets, expected):
        assert _load_package(seeded, target, manager, slug, tmp_path / slug, monkeypatch) >= 20
        analysis = teaser_studio.analyse(target)
        values = {(row["period"], row["field"]): row["value"] for row in analysis["reconciled"]}
        for key, value in expected[slug].items():
            assert values[key] == value
        assert all(source["page"] == 1 and source["quote"] for row in analysis["reconciled"]
                   for source in row["sources"])
        results.append(values[("2025", "revenue")])
    assert results == [126, 91]


def test_reconciliation_questions_and_confirmed_only_teaser(seeded, tmp_path, monkeypatch):
    manager = seeded.scalar(select(User).where(User.role == "deal_manager"))
    target = seeded.scalar(select(Target).where(Target.code_name == "Project Delta"))
    _load_package(seeded, target, manager, "project-ember", tmp_path, monkeypatch)
    analysis = teaser_studio.analyse(target)
    assert any(q["code"] == "tax_reconciliation" or q["code"] == "missing_financials" for q in analysis["questions"])
    try:
        teaser_studio.draft(seeded, target, "zh")
        assert False, "unconfirmed extracted values must not enter the teaser"
    except ValueError as exc:
        assert "confirmed" in str(exc)
    latest = [f for f in target.fields if f.period == "2025" and f.field in {"revenue", "net_profit"}]
    for name in ("revenue", "net_profit"):
        field = next(f for f in latest if f.field == name)
        documents.review(seeded, field, manager, True)
    artifact = teaser_studio.draft(seeded, target, "zh")
    assert "91" not in artifact.body["summary"]  # anonymised financial band, not exact value
    assert artifact.reid_score < 0.35
    exported = pdf_export.teaser_pdf(artifact)
    assert exported.startswith(b"%PDF-") and len(exported) > 2000


def test_extract_is_idempotent(seeded, tmp_path, monkeypatch):
    manager = seeded.scalar(select(User).where(User.role == "deal_manager"))
    target = seeded.scalar(select(Target).where(Target.code_name == "Project Delta"))
    first = _load_package(seeded, target, manager, "project-orchid", tmp_path, monkeypatch)
    second = teaser_studio.extract_all(seeded, target, manager, use_llm=False)
    assert first > 0 and second == 0



def test_institutional_history_and_profile_use_confirmed_anonymous_sources(seeded, tmp_path, monkeypatch):
    from io import BytesIO

    from pypdf import PdfReader
    from starlette.datastructures import FormData

    from mamatch import release

    manager = seeded.scalar(select(User).where(User.role == "deal_manager"))
    target = seeded.scalar(select(Target).where(Target.code_name == "Project Delta"))
    with pytest.raises(ValueError, match="licence_source"):
        teaser_studio.save_profile(target, FormData([("ownership_en", "Founder-owned")]))
    _load_package(seeded, target, manager, "project-orchid", tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="identifiers"):
        teaser_studio.save_profile(target, FormData([("ownership_en", "Contact owner@example.com")]))
    for row in target.fields:
        if row.field in teaser_studio.HISTORIC_METRICS and row.document.filename.startswith("A100000"):
            documents.review(seeded, row, manager, True)

    history = teaser_studio.institutional_history(target)
    assert [row["year"] for row in history] == [2023, 2024, 2025]
    assert [row["revenue"] for row in history] == ["50–100百万元", "100–200百万元", "100–200百万元"]
    teaser_studio.save_profile(target, FormData([
        ("ownership_zh", "创始人持股"), ("ownership_en", "Founder-owned"),
        ("customers_zh", "工业设备制造商"), ("customers_en", "Industrial equipment manufacturers"),
        ("customer_tenure_zh", "主要合作关系超过五年"), ("customer_tenure_en", "Key relationships span over five years"),
        ("competition_zh", "与地区设备供应商竞争"), ("competition_en", "Competes with regional equipment suppliers"),
        ("debt_status", "outstanding"), ("debt_type", "banks"), ("debt_type", "soes"), ("debt_type", "corporates"),
        ("teaser_founded_year", "2014"), ("teaser_deal_type", "majority"),
        ("teaser_sale_reason", "strategic"), ("teaser_founder_transition", "2y"),
    ]))
    for artifact in teaser_studio.draft_bilingual(seeded, target):
        pages = PdfReader(BytesIO(pdf_export.teaser_pdf(artifact, institutional=True))).pages
        assert len(pages) >= 3
        text = " ".join(" ".join(page.extract_text().split()) for page in pages)
        expected = ("三年财务表现", "创始人持股", "工业设备制造商", "地区设备供应商", "银行") if artifact.language == "zh" else (
            "Three-year financial performance", "Founder-owned", "Industrial equipment manufacturers",
            "regional equipment suppliers", "Banks")
        transaction = ("2010-2019年", "控股权转让", "引入产业方", "约两年", "国有企业", "其他企业") if artifact.language == "zh" else (
            "2010-2019", "Majority stake", "industrial partner", "around two years", "State-owned enterprises", "Other corporates")
        missing = [value for value in (*expected, *transaction) if value not in text]
        assert not missing, (artifact.language, missing)
        assert all(value not in text for value in ("FICTION001", "A100000-2025.pdf", "华东兰科", "12.8", "2014", "■", "□"))
        assert artifact.body["institutional_history"] == history
    row = next(row for row in target.fields if row.period == "2023" and row.field == "revenue"
               and row.status == "confirmed")
    row.status = "proposed"
    assert teaser_studio.institutional_history(target) == []
    assert "Confirmed financial history changed; regenerate the teaser." in release.validation_errors(artifact)
