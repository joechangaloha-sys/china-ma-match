"""Professional, deterministic bilingual teaser PDF export."""
from io import BytesIO
from pathlib import Path
import re
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle

from . import i18n
from .teaser_studio import PROFILE_FIELDS
from .taxonomy import FOUNDER_TRANSITION, PAYMENT_TERMS, PERMITS, PREMISES, SALE_REASONS, SECTORS, TIMING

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


def _saved_terms(claims, language):
    # These are controlled labels included in the saved, re-identification-checked snapshot.
    terms = (
        ("sale_reason", SALE_REASONS, "出售原因", "Reason for sale"),
        ("payment_terms", PAYMENT_TERMS, "付款安排", "Payment structure"),
        ("founder_transition", FOUNDER_TRANSITION, "创始人交接", "Founder transition"),
        ("timing", TIMING, "预期交易时间", "Indicative timing"),
        ("premises", PREMISES, "经营场所", "Operating premises"),
        ("permits", PERMITS, "资质承继", "Licences and permits"),
    )
    rows = []
    for key, vocabulary, zh_label, en_label in terms:
        value = claims.get(key)
        if value and value in vocabulary.values():
            rows.append((zh_label if language == "zh" else en_label, i18n.tr(value, language)))
    return rows


def _institutional_story(artifact, doc, title, heading, body, kicker):
    language = artifact.language
    b = artifact.body
    facts = b.get("facts") or {}

    def local(zh, en):
        return zh if language == "zh" else en

    def plain(value, style=body):
        return Paragraph(escape(str(value)), style)

    def section(zh, en):
        return Paragraph(local(zh, en), heading)

    label = ParagraphStyle("InstitutionalLabel", parent=body, fontSize=8.5, leading=12, textColor=SLATE)
    cover = ParagraphStyle("InstitutionalCover", parent=title, alignment=TA_LEFT, fontSize=26, leading=33)
    lead = ParagraphStyle("InstitutionalLead", parent=body, fontSize=11, leading=18)
    amount = ParagraphStyle("InstitutionalAmount", parent=body, fontName=title.fontName,
                            fontSize=21, leading=26, textColor=NAVY)
    width = doc.width - 12  # default frame padding

    def grid(rows):
        grid_rows = [[plain(key, label), plain(value)] for key, value in rows]
        table = Table(grid_rows, colWidths=[width * .32, width * .68], hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), COOL_GREY),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), .4, colors.HexColor("#C6CED8")),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        return table

    profile = _overview_rows({k: facts.get(k) for k in ("sector_zh", "province", "employees_band")}, language)
    finances = _overview_rows({k: facts.get(k) for k in ("revenue_band", "net_profit_band")}, language)
    terms = _overview_rows({k: facts.get(k) for k in ("valuation_band", "deal_type")}, language)
    claims = b.get("listing_claims") or {}
    terms += _saved_terms(claims, language)
    years = claims.get("years_operating")
    if years and years != "未披露":
        profile.append([local("经营年限", "Operating history"), i18n.val(years, language)])
    details = b.get("institutional_profile") or {}
    if details.get("founding_period"):
        profile.append([local("创立时期", "Founding period"), details["founding_period"].replace("–", "-")])
    debt_keys = ("debt_status", "creditors", "debt_note")
    details_labels = {**PROFILE_FIELDS, "debt_status": ("存续债务", "Outstanding debt"),
                      "creditors": ("债权人类别", "Creditor classes")}
    for key in PROFILE_FIELDS:
        if key not in debt_keys and details.get(key):
            profile.append([local(*details_labels[key]), details[key]])
    debt_rows = [[local(*details_labels[key]), details[key]] for key in debt_keys if details.get(key)]
    history = b.get("institutional_history") or []
    headline = b.get("headline") or local("匿名项目简介", "Anonymised acquisition opportunity")
    if language == "en" and CJK.search(headline):
        sector = SECTOR_EN.get(facts.get("sector_zh"))
        headline = f"{sector} acquisition opportunity" if sector else "Anonymised acquisition opportunity"
    story = [
        plain(local("投资机会概览", "Investment overview"), label), Spacer(1, 3 * mm),
        plain(headline, cover),
        plain(b.get("summary", ""), lead), Spacer(1, 8 * mm),
    ]
    if finances:
        story.append(section("财务概览", "Financial profile"))
        cards = [[plain(name, label) for name, _ in finances],
                 [plain(value, amount) for _, value in finances]]
        snapshot = Table(cards, colWidths=[width / len(finances)] * len(finances), hAlign="LEFT")
        snapshot.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), COOL_GREY),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, 0), 13),
            ("BOTTOMPADDING", (0, -1), (-1, -1), 15),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("LINEAFTER", (0, 0), (-1, -1), 1, colors.white),
        ]))
        story += [snapshot, Spacer(1, 2 * mm),
                  plain(local("财务指标以区间披露。", "Financial metrics are shown as indicative ranges."), label)]
    if profile:
        story.extend([section("标的概况", "Business profile"), grid(profile)])
    if b.get("highlights"):
        story += [section("投资亮点", "Investment highlights")]
        story.extend(plain("- " + str(item)) for item in b["highlights"])
    if history:
        story += [PageBreak(), plain(local("三年财务表现", "Three-year financial performance"), cover)]
        metrics = [("revenue", "营业收入", "Revenue"), ("net_profit", "净利润", "Net profit")]
        if any("accounting_profit" in row for row in history):
            metrics.insert(1, ("accounting_profit", "利润总额", "Accounting profit"))
        header = [plain(local("财务指标", "Financial metric"), label),
                  *(plain(local(f"{row['year']}年度", f"FY {row['year']}"), label) for row in history)]
        rows = [header]
        for key, zh, en in metrics:
            values = []
            for row in history:
                value = row.get(key)
                if value == "亏损" and language == "en":
                    value = "Loss-making"
                values.append(plain(i18n.val(value, language).replace("–", "-") if value else "—"))
            rows.append([plain(local(zh, en), label), *values])
        sheet = Table(rows, colWidths=[width * .25] * 4, repeatRows=1, hAlign="LEFT")
        sheet.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), COOL_GREY),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LINEBELOW", (0, 0), (-1, -1), .4, colors.HexColor("#C6CED8")),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ]))
        story.extend([sheet, Spacer(1, 3 * mm),
                      plain(local("以经核对的来源资料为依据，正值按区间披露；空项未获确认。",
                                  "Based on checked source documents. Positive amounts are shown in ranges. "
                                  "Blank figures remain unconfirmed."), label)])
    if debt_rows:
        story.extend([section("债务情况", "Debt profile"), grid(debt_rows)])
    story += [PageBreak(), plain(local("交易要点", "Transaction considerations"), cover)]
    if terms:
        story += [section("交易安排", "Transaction structure"), grid(terms)]
    if b.get("ideal_buyer"):
        story += [section("适配投资方", "Buyer profile"), plain(b["ideal_buyer"])]
    story += [
        section("后续流程", "Next steps"),
        grid([
            (local("初步接洽", "Initial contact"),
             local("有意投资方可联系 Easy Deal 表达初步意向。",
                   "Interested parties may register their interest with Easy Deal.")),
            (local("保密及授权", "Confidentiality and clearance"),
             local("完成保密和授权流程后，方可提供进一步资料。",
                   "Further information is subject to the confidentiality and authorisation process.")),
        ]),
        section("保密与使用范围", "Confidentiality and use"),
        plain(local("本简介仅供初步评估。投资方应独立核实交易资料；任何交易均以最终签署文件为准。",
                    "This teaser is for preliminary evaluation. Recipients should independently verify "
                    "transaction information. Any transaction is subject to definitive documentation.")),
        Spacer(1, 8 * mm), plain("Easy Deal / easydeal.com.cn", kicker),
    ]
    return story


def teaser_pdf(artifact, *, institutional: bool = False) -> bytes:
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
    if institutional:
        doc.build(_institutional_story(artifact, doc, title, heading, body, kicker))
        return buffer.getvalue()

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
