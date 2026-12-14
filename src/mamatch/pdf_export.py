"""Professional, deterministic bilingual teaser PDF export."""
from io import BytesIO
from pathlib import Path
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table, TableStyle

from . import i18n
from .taxonomy import SECTORS

NAVY = colors.HexColor("#0B1F3A")
COOL_GREY = colors.HexColor("#E9EDF2")
SLATE = colors.HexColor("#536273")

FACT_LABELS = {
    "sector_zh": ("行业", "Sector"),
    "province": ("省份", "Province"),
    "revenue_band": ("营业收入区间", "Revenue band"),
    "net_profit_band": ("净利润区间", "Net profit band"),
    "valuation_band": ("估值区间", "Valuation band"),
    "employees_band": ("员工规模", "Team size"),
    "deal_type": ("交易方式", "Transaction type"),
}
SECTOR_EN = {zh: en for zh, en, _ in SECTORS.values()}
CJK = re.compile(r"[\u3000-\u303f\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]")


def _chinese_font():
    # Embed a subset so readers do not need the font installed on their own system.
    name = "EasyDealChinese"
    if name in pdfmetrics.getRegisteredFontNames():
        return name
    for path in ("/usr/share/fonts/truetype/arphic/uming.ttc", "/System/Library/Fonts/Supplemental/Songti.ttc"):
        if Path(path).is_file():
            pdfmetrics.registerFont(TTFont(name, path, subfontIndex=0))
            return name
    # Keep the previous behavior for installations outside the standard image without a CJK font.
    name = "STSong-Light"
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(name))
    return name


def _overview_rows(facts, language):
    rows = []
    for key, (zh_label, en_label) in FACT_LABELS.items():
        value = facts.get(key)
        if value is None or value in ("", "未披露", "Not disclosed"):
            continue
        if language == "en":
            if key == "sector_zh":
                value = SECTOR_EN.get(value, value)
            elif key == "net_profit_band" and value == "亏损":
                value = "Loss-making"
            else:
                value = i18n.val(value, "en")
            # Legacy facts can contain untranslated free text that Times cannot render.
            if CJK.search(str(value)):
                continue
        elif key == "deal_type":
            value = i18n.tr(value, "zh")
        rows.append([en_label if language == "en" else zh_label, str(value).replace("–", "-")])
    return rows


def teaser_pdf(artifact) -> bytes:
    language = artifact.language
    font = _chinese_font() if language == "zh" else "Times-Roman"
    bold = font if language == "zh" else "Times-Bold"
    buffer = BytesIO()

    def decorate(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(NAVY)
        canvas.rect(0, A4[1] - 24 * mm, A4[0], 24 * mm, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont(bold, 13)
        canvas.drawString(18 * mm, A4[1] - 15 * mm, "Easy Deal")
        canvas.setFont(font, 8)
        canvas.drawRightString(A4[0] - 18 * mm, A4[1] - 15 * mm,
                               "严格保密　匿名项目简介" if language == "zh" else "STRICTLY PRIVATE / ANONYMISED TEASER")
        canvas.setFillColor(SLATE)
        canvas.setFont(font, 7)
        canvas.drawString(18 * mm, 11 * mm, "仅供评估，不构成要约" if language == "zh" else "For evaluation only; not an offer")
        canvas.drawRightString(A4[0] - 18 * mm, 11 * mm, str(doc.page))
        canvas.restoreState()

    doc = BaseDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                          topMargin=32 * mm, bottomMargin=18 * mm,
                          title=artifact.body.get("headline", "Easy Deal teaser"), author="Easy Deal")
    doc.addPageTemplates(PageTemplate(id="teaser", frames=[Frame(doc.leftMargin, doc.bottomMargin,
                                                                   doc.width, doc.height, id="body")],
                                      onPage=decorate))
    styles = getSampleStyleSheet()
    title = ParagraphStyle("InstitutionalTitle", parent=styles["Title"], fontName=bold, fontSize=23,
                           leading=29, textColor=NAVY, spaceAfter=8 * mm)
    heading = ParagraphStyle("Heading", parent=styles["Heading2"], fontName=bold, fontSize=12,
                             leading=16, textColor=NAVY, spaceBefore=5 * mm, spaceAfter=2 * mm)
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontName=font, fontSize=9.5,
                          leading=15, textColor=colors.HexColor("#182536"))
    kicker = ParagraphStyle("Kicker", parent=body, alignment=TA_CENTER, fontSize=8, textColor=SLATE)
    b = artifact.body
    story = [Paragraph(escape(b.get("headline", "")), title),
             Paragraph(escape(b.get("summary", "")), body), Spacer(1, 3 * mm),
             Paragraph("投资亮点" if language == "zh" else "Investment highlights", heading)]
    for item in b.get("highlights", []):
        story.append(Paragraph("- " + escape(str(item)), body))
    story += [Paragraph("理想投资方" if language == "zh" else "Ideal acquirer", heading),
              Paragraph(escape(b.get("ideal_buyer", "")), body)]
    rows = _overview_rows(b.get("facts") or {}, language)
    if rows:
        table = Table(rows, colWidths=[48 * mm, 116 * mm], hAlign="LEFT")
        table.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), font), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                                   ("BACKGROUND", (0, 0), (0, -1), COOL_GREY), ("TEXTCOLOR", (0, 0), (0, -1), NAVY),
                                   ("GRID", (0, 0), (-1, -1), .25, colors.HexColor("#B8C1CC")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"), ("PADDING", (0, 0), (-1, -1), 6)]))
        story += [Paragraph("交易概览" if language == "zh" else "Transaction overview", heading), table]
    story += [Spacer(1, 8 * mm), Paragraph("Easy Deal / easydeal.com.cn", kicker)]
    doc.build(story)
    return buffer.getvalue()
