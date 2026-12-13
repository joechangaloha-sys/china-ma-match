from pathlib import Path

from sqlalchemy import select

from mamatch import config, documents, pdf_export, teaser_studio
from mamatch.models import Target, User

ROOT = Path(__file__).resolve().parents[1]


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
