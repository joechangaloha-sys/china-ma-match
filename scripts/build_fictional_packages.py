"""Build two deterministic, entirely fictional mainland-company document packages."""
from pathlib import Path
import html
import zipfile

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo_packages"

COMPANIES = {
    "project-orchid": {
        "name": "华东兰科精密设备有限公司（虚构）", "uscc": "91310000FICTION001",
        "years": {2023: (96, 12, 9, 13, 3.25), 2024: (108, 14, 10.5, 15, 3.75), 2025: (126, 17, 12.8, 18, 4.5)},
        "note": "盈利稳定；应纳税所得额高于会计利润，主要因业务招待费及资产减值准备纳税调增。",
    },
    "project-ember": {
        "name": "华南星火工业服务有限公司（虚构）", "uscc": "91440000FICTION002",
        "years": {2023: (82, 2, -1.2, 1, 0.25), 2024: (49, -8, -8.5, 0, 0), 2025: (91, 6, 4.2, 11, 2.75)},
        "note": "收入大幅下降后恢复；2025年应纳税所得额显著高于利润总额，存在以前年度亏损及不可扣除费用调整。",
    },
}


def docx(path: Path, paragraphs: list[str]):
    content = "".join(f"<w:p><w:r><w:t>{html.escape(p)}</w:t></w:r></w:p>" for p in paragraphs)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        archive.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        archive.writestr("word/document.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{content}<w:sectPr/></w:body></w:document>')


def xlsx(path: Path, rows: list[list[object]]):
    def cell(col, row, value):
        ref = chr(64 + col) + str(row)
        if isinstance(value, (int, float)):
            return f'<c r="{ref}"><v>{value}</v></c>'
        return f'<c r="{ref}" t="inlineStr"><is><t>{html.escape(str(value))}</t></is></c>'
    sheet = "".join(f'<row r="{r}">' + "".join(cell(c, r, value) for c, value in enumerate(values, 1)) + "</row>"
                    for r, values in enumerate(rows, 1))
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        archive.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        archive.writestr("xl/workbook.xml", '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="三年财务报表" sheetId="1" r:id="rId1"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        archive.writestr("xl/worksheets/sheet1.xml", f'<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{sheet}</sheetData></worksheet>')


def pdf(path: Path, lines: list[str]):
    try:
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    except KeyError:
        pass
    page = canvas.Canvas(str(path), pagesize=A4)
    page.setTitle(path.stem)
    page.setFont("STSong-Light", 13)
    y = A4[1] - 60
    for line in lines:
        page.drawString(60, y, line)
        y -= 28
    page.save()


def scan_png(path: Path, lines: list[str]):
    """Create a slightly rotated fictional scan to exercise the local OCR path."""
    image = Image.new("RGB", (1654, 2339), "#f8f5ec")
    draw = ImageDraw.Draw(image)
    font_path = next(Path(p) for p in ("/System/Library/Fonts/STHeiti Light.ttc",
                                       "/System/Library/Fonts/Supplemental/Songti.ttc") if Path(p).is_file())
    title = ImageFont.truetype(str(font_path), 42)
    body = ImageFont.truetype(str(font_path), 34)
    y = 150
    for index, line in enumerate(lines):
        draw.text((130, y), line, font=title if index == 0 else body, fill="#202020")
        y += 90
    draw.rectangle((95, 100, 1559, 2150), outline="#8e8a80", width=3)
    image.rotate(0.35, resample=Image.Resampling.BICUBIC, expand=False, fillcolor="#eee9de").save(path, optimize=True)


def build():
    OUT.mkdir(exist_ok=True)
    for slug, company in COMPANIES.items():
        folder = OUT / slug
        folder.mkdir(exist_ok=True)
        (folder / "README.md").write_text(f"# {slug}\n\n完整虚构资料包；不得视为真实企业资料。\n\n{company['note']}\n", encoding="utf-8")
        rows = [["项目", 2023, 2024, 2025], ["单位：万元", "", "", ""]]
        mapping = [("营业收入", 0), ("利润总额", 1), ("净利润", 2)]
        for label, index in mapping:
            rows.append([label] + [company["years"][year][index] * 100 for year in (2023, 2024, 2025)])
        rows += [["资产总计"] + [v[0] * 140 for v in company["years"].values()],
                 ["负债合计"] + [v[0] * 55 for v in company["years"].values()],
                 ["货币资金"] + [v[0] * 12 for v in company["years"].values()]]
        xlsx(folder / "三年财务报表.xlsx", rows)
        docx(folder / "A105000纳税调整项目明细表.docx", ["中华人民共和国企业所得税年度纳税申报表附表 A105000", "单位：万元", company["note"]])
        docx(folder / "营业执照及股权说明.docx", ["虚构演示资料", company["name"], f"统一社会信用代码：{company['uscc']}", "股权结构：创始股东100%持股（虚构）"])
        for year, values in company["years"].items():
            revenue, accounting, net, taxable, tax = values
            pdf(folder / f"A100000-{year}.pdf",
                ["中华人民共和国企业所得税年度纳税申报表（A类） A100000", f"税款所属期间：{year}年度", "单位：万元",
                 f"营业收入 {revenue * 100:g}", f"利润总额 {accounting * 100:g}", f"净利润 {net * 100:g}",
                 f"应纳税所得额 {taxable * 100:g}", f"实际应纳所得税额 {tax * 100:g}",
                 "本文件及全部名称、编号和数据均为虚构演示资料。"])
        latest = company["years"][2025]
        scan_png(folder / "A105000扫描件.png", ["企业所得税年度纳税申报附表 A105000（虚构扫描件）", "2025年度  单位：万元",
                                                f"利润总额 {latest[1] * 100:g}", f"应纳税所得额 {latest[3] * 100:g}",
                                                "纳税调整说明：业务招待费、减值准备及以前年度亏损", "仅供 Easy Deal 功能测试，不代表真实企业。"])
        archive = OUT / f"{slug}-complete-fictional-package.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
            for item in sorted(folder.iterdir()):
                bundle.write(item, f"{slug}/{item.name}")


if __name__ == "__main__":
    build()
