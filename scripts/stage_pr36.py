import io
import json
import os
import platform
import re
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader
from sqlalchemy import select

from mamatch import config, db, listing
from mamatch.models import Document, ExtractedField, Target, Teaser
from mamatch.seed import DEMO_PASSWORD, seed
from mamatch.web.app import app
from mamatch.web.security import csrf_token


ROOT = Path(os.environ["FIXTURES"])
OUT = Path(os.environ["ARTIFACTS"])
SIMULATED = os.environ.get("SIMULATE_SCANNER") == "1"
MODE = "simulation" if SIMULATED else "staging"
EXPECTED = {
    "orchid": [[96, 12, 9, 13], [108, 14, 10.5, 15], [126, 17, 12.8, 18]],
    "ember": [[82, 2, -1.2, 1], [49, -8, -8.5, 0], [91, 6, 4.2, 11]],
}
FIELDS = ("revenue", "accounting_profit", "net_profit", "taxable_income")


def post(client, url, **kwargs):
    session = client.cookies.get("mm_session")
    response = client.post(url, headers={"X-CSRF-Token": csrf_token(session)} if session else {},
                           follow_redirects=False, **kwargs)
    assert response.status_code == 303, (url, response.status_code, response.text[:400])
    return response


def process(client, studio, doc_id):
    response = client.post(
        f"{studio}/documents/{doc_id}/process",
        headers={"X-CSRF-Token": csrf_token(client.cookies.get("mm_session")), "Accept": "application/json"},
        follow_redirects=False,
    )
    assert response.status_code == 200, response.text[:400]
    return response.json()


def scanned_pdf(image_path):
    output = io.BytesIO()
    with Image.open(image_path) as image:
        image.convert("RGB").save(output, "PDF", resolution=200)
    return output.getvalue()


def stage(client, name, expected):
    folder = ROOT / f"project-{name}"
    code = f"Project {name.title()}"
    secret = f"仅限内部虚构主体{name.title()}有限公司"
    created = post(client, "/en/internal/targets", data={
        "code_name": code, "legal_name": secret, "sector": "machinery", "province": "浙江",
    })
    path = created.headers["location"]
    tid = int(path.rsplit("/", 1)[1])
    studio = path + "/teaser-studio"
    files = [(p.name, p.read_bytes()) for p in sorted(folder.iterdir())
             if p.suffix in {".pdf", ".png", ".docx", ".xlsx"}]
    image = next(folder.glob("*.png"))
    files.append(("A105000-raster-check.pdf", scanned_pdf(image)))
    response = post(client, path + "/documents/batch", data={"kind": "tax", "studio": "true"},
         files=[("files", (filename, content, "application/octet-stream")) for filename, content in files])
    assert response.headers["location"].startswith(studio + "?")
    with db.session_scope() as session:
        sources = session.scalars(select(Document).where(Document.target_id == tid)).all()
        assert len(sources) == len(files)
        assert all(d.security_status == "quarantined" for d in sources)
        doc_ids = [d.id for d in sources]
    scanner = config.CLAMSCAN_PATH
    config.CLAMSCAN_PATH = ""
    assert process(client, studio, doc_ids[0])["status"] == "error"
    assert client.get(f"/en/internal/documents/{doc_ids[0]}").status_code == 423
    with db.session_scope() as session:
        assert not session.get(Target, tid).fields
    config.CLAMSCAN_PATH = scanner
    if SIMULATED:
        from unittest.mock import patch
        import contextlib
        guard = patch("mamatch.upload_security.scan", return_value="clean")
    else:
        import contextlib
        guard = contextlib.nullcontext()
    with guard:
        for source in doc_ids:
            result = process(client, studio, source)
            assert result["status"] in {"processed", "no_figures"}, result
        assert process(client, studio, doc_ids[0])["count"] == 0
    with db.session_scope() as session:
        docs = session.get(Target, tid).documents
        scan_states = {d.filename: d.security_status for d in docs}
        assert all(d.security_status == "clean" for d in docs), scan_states
        ocr = {d.filename: d.text.splitlines()[0] if d.text else "" for d in docs
               if d.filename.endswith(".png") or "raster-check" in d.filename}
    post(client, studio + "/draft", data={"language": "both"})
    with db.session_scope() as session:
        target = session.get(Target, tid)
        assert not target.teasers
        fields = target.fields
        count = len(fields)
        for filename, marker in ocr.items():
            assert "source=" in marker and "unavailable" not in marker, (filename, marker)
            for metric, amount in (("accounting_profit", expected[-1][1]), ("taxable_income", expected[-1][3])):
                assert any(f.document.filename == filename and f.period == "2025" and f.field == metric
                           and abs(f.value - amount) < .00001 for f in fields), (name, filename, metric, amount)
        for year, values in zip(("2023", "2024", "2025"), expected):
            for metric, value in zip(FIELDS, values):
                options = [f for f in fields if f.period == year and f.field == metric
                           and "raster-check" not in f.document.filename and not f.document.filename.endswith(".png")]
                assert options and all(abs(f.value - value) < .00001 for f in options), (
                    name, year, metric, value, [(f.value, f.document.filename) for f in options])
                assert all(f.quote and f.page and f.confidence > 0 for f in options)
        review_ids = [next(f.id for f in fields if f.period == "2025" and f.field == metric
                           and f.document.filename.endswith(".xlsx")) for metric in ("revenue", "net_profit")]
    for field_id in review_ids:
        response = post(client, f"/en/internal/fields/{field_id}/review", data={"decision": "confirm", "studio": "true"})
        assert response.headers["location"] == studio + "#studio-reconciliation"
    for _ in range(2):
        post(client, studio + "/draft", data={"language": "both"})
    with db.session_scope() as session:
        target = session.get(Target, tid)
        assert len(target.teasers) == 2 and all(t.status == "draft" for t in target.teasers)
        try:
            listing.publish(target)
        except ValueError:
            pass
        else:
            raise AssertionError("Unapproved publication was allowed")
        artifacts = [(t.id, t.language) for t in target.teasers]
    for artifact_id, lang in artifacts:
        route = f"/{lang}/internal/teasers/{artifact_id}/pdf"
        assert TestClient(app).get(route, follow_redirects=False).status_code in (302, 303, 401, 403)
        response = client.get(route)
        assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
        assert response.headers["content-disposition"].startswith("attachment;")
        preview = client.get(route + "?preview=true")
        assert preview.status_code == 200 and preview.headers["content-disposition"].startswith("inline;")
        parsed = PdfReader(io.BytesIO(response.content))
        text = "\n".join(p.extract_text() for p in parsed.pages)
        assert len(parsed.pages) == 1 and "Easy Deal" in text and secret not in text
        assert not any(token in text for token in ("华东兰科", "华南星火", "FICTION001", "FICTION002"))
        pdf_path = OUT / f"project-{name}-{lang}.pdf"
        pdf_path.write_bytes(response.content)
        rendered_text = subprocess.check_output(["pdftotext", "-layout", str(pdf_path), "-"], text=True)
        revenue = ("100-200" if name == "orchid" else "50-100")
        profit = ("10-20" if name == "orchid" else "2-5")
        if lang == "en":
            expected_pdf = ("Transaction overview", "Revenue band", "Net profit band", "Machinery & equipment",
                            "Zhejiang", f"RMB {revenue}m", f"RMB {profit}m", "Full sale")
            assert not re.search(r"[\u3400-\u9fff]", rendered_text), rendered_text
        else:
            expected_pdf = ("交易概览", "营业收入区间", "净利润区间", "通用/专用设备", "浙江",
                            f"{revenue}百万元", f"{profit}百万元", "100%股权转让")
            assert not re.search(r"Sector|Province|Revenue band|Net profit band|Full sale", rendered_text), rendered_text
            font_table = subprocess.check_output(["pdffonts", str(pdf_path)], text=True)
            assert re.search(r"UMing[^\n]*TrueType[^\n]*\byes\s+yes\s+yes\b", font_table, re.I), font_table
        assert all(value in rendered_text for value in expected_pdf), rendered_text
        assert not any(glyph in rendered_text for glyph in ("■", "□", "�")), rendered_text
        assert secret not in rendered_text
        render = subprocess.run(["pdftoppm", "-scale-to", "1050", "-singlefile", "-png",
                                 str(pdf_path), str(pdf_path.with_suffix(""))], capture_output=True, check=True)
        assert not render.stderr, render.stderr.decode()
        print(f"{name} {lang}: PDF language, figures and glyphs verified", flush=True)
    return {"project": name, "uploads": len(files), "source_linked_fields": count, "verified_values": expected,
            "ocr": ocr, "drafts": 2, "blocked_before_scan": True, "blocked_before_review": True,
            "blocked_unapproved_publication": True, "blocked_anonymous_pdf": True}


OUT.mkdir(parents=True, exist_ok=True)
assert SIMULATED or platform.system() == "Linux"
db.init_db()
with db.session_scope() as session:
    seed(session)
with TestClient(app) as manager:
    post(manager, "/en/login", data={"email": "dm@demo.mamatch.test", "password": DEMO_PASSWORD})
    result = {"mode": MODE, "platform": platform.platform(), "results": []}
    for project, expected in EXPECTED.items():
        result["results"].append(stage(manager, project, expected))
    (OUT / "results.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps(result, ensure_ascii=False))
