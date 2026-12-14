from io import BytesIO
import re
from types import SimpleNamespace

from pypdf import PdfReader
import pytest

from mamatch.pdf_export import teaser_pdf


@pytest.mark.parametrize(("language", "headline", "expected", "foreign"), [
    ("en", "Project Orchid", ("Sector", "Machinery & equipment", "Zhejiang", "RMB 100-200m",
                              "Loss-making", "Full sale"), r"[\u3400-\u9fff]"),
    ("zh", "兰花项目", ("行业", "通用/专用设备", "浙江", "100-200百万元", "亏损",
                       "100%股权转让"), r"Sector|Province|Revenue band|Full sale"),
])
def test_pdf_localises_existing_saved_teaser_facts(language, headline, expected, foreign):
    artifact = SimpleNamespace(language=language, body={"headline": headline, "facts": {
        "sector_zh": "通用/专用设备",
        "province": "浙江",
        "revenue_band": "100–200百万元",
        "net_profit_band": "亏损",
        "valuation_band": "未披露",
        "deal_type": "100%股权转让 / Full sale",
    }})
    pages = PdfReader(BytesIO(teaser_pdf(artifact))).pages
    assert len(pages) == 1
    text = pages[0].extract_text()
    assert all(value in text for value in expected)
    assert not re.search(foreign, text)
    assert "■" not in text and "□" not in text


def test_pdf_omits_empty_overview():
    artifact = SimpleNamespace(language="en", body={
        "headline": "Project Orchid", "facts": {"sector_zh": "无法翻译的行业", "valuation_band": "未披露"},
    })
    text = PdfReader(BytesIO(teaser_pdf(artifact))).pages[0].extract_text()
    assert "Transaction overview" not in text


@pytest.mark.parametrize(("language", "profile", "finance", "terms", "payment"), [
    ("zh", "标的概况", "财务概览", "交易安排", "交割时现金支付"),
    ("en", "Business profile", "Financial profile", "Transaction structure", "Cash at closing"),
])
def test_institutional_uses_two_pages_and_only_disclosed_values(language, profile, finance, terms, payment):
    from mamatch.taxonomy import PAYMENT_TERMS

    artifact = SimpleNamespace(
        language=language,
        body={"headline": "兰花项目", "highlights": [],
              "facts": {"sector_zh": "通用/专用设备", "revenue_band": "100–200百万元",
                        "net_profit_band": "未披露", "deal_type": "100%股权转让 / Full sale"},
              "listing_claims": {"payment_terms": next(iter(PAYMENT_TERMS.values())),
                                 "premises": "PRIVATE-ADDRESS", "products_zh": "PRIVATE-NAME",
                                 "figures_year": "2025"}},
    )
    pages = [p.extract_text() for p in PdfReader(BytesIO(teaser_pdf(artifact, institutional=True))).pages]
    assert len(pages) == 2
    assert profile in pages[0] and finance in pages[0]
    assert ("兰花项目" if language == "zh" else "Machinery & equipment acquisition opportunity") in " ".join(pages[0].split())
    assert terms in pages[1] and payment in pages[1]
    combined = " ".join(pages)
    assert "100-200" in combined
    assert all(value not in combined for value in ("PRIVATE-ADDRESS", "PRIVATE-NAME", "2025", "Not disclosed", "未披露", "■", "□", "�"))
    assert not (language == "en" and re.search(r"[㐀-鿿]", combined))
