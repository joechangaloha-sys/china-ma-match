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
