import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from mamatch import config, datacheck, db
from mamatch.models import AuditEvent, Buyer, Document, Match, Target, Teaser
from mamatch.seed import DEMO_PASSWORD, seed

I = "/internal"
DM, SELLER, BUYER, PENDING = ("dm@demo.mamatch.test", "seller.jade@demo.mamatch.test",
                              "buyer.huadong@demo.mamatch.test", "buyer.pending@demo.mamatch.test")


@pytest.fixture
def app(db_url, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATABASE_URL", db_url)
    monkeypatch.setattr(config, "UPLOAD_DIR", str(tmp_path / "uploads"))
    with db.session_scope(db_url) as s:
        seed(s)
    from mamatch import upload_security
    monkeypatch.setattr(upload_security, "scan", lambda doc: "clean")  # explicit scan actions only
    from mamatch.web.app import app

    return app


class BrowserClient(TestClient):
    def request(self, method, url, **kwargs):
        from mamatch.web.security import csrf_token
        if method.upper() in {'POST', 'PUT', 'PATCH', 'DELETE'} and (self.cookies.get('mm_session') or self.cookies.get('mm_mfa')):
            kwargs['headers'] = {**(kwargs.get('headers') or {}), 'X-CSRF-Token': csrf_token(self.cookies.get('mm_session') or self.cookies.get('mm_mfa'))}
        return super().request(method, url, **kwargs)


def client(app, email: str | None = None, lang: str = "zh-CN") -> TestClient:
    c = BrowserClient(app, headers={"Accept-Language": lang})
    if email:
        r = c.post("/login", data={"email": email, "password": DEMO_PASSWORD})
        assert r.status_code == 200, r.text
    return c


def _get(db_url, model, **where):
    with db.session_scope(db_url) as s:
        return s.scalar(select(model).filter_by(**where))


def _matches(db_url, target_id):
    with db.session_scope(db_url) as s:
        return [(m.id, m.stage) for m in s.get(Target, target_id).matches]


def _buyer_names(db_url):
    with db.session_scope(db_url) as s:
        return [b.name for b in s.scalars(select(Buyer))]


# ---------------------------------------------------------------- public site

def test_public_pages_render(app):
    c = client(app)
    for url in ("/", "/opportunities", "/sell", "/buy", "/fees", "/security", "/login", "/register"):
        assert c.get(url).status_code == 200, url
    assert c.get("/no-such-page").status_code == 404


def test_public_site_shows_anonymised_sellers_only(app, db_url):
    c = client(app)
    page = c.get("/opportunities").text
    assert "窑炉项目" in page and "德尔塔项目" in page and "Project Jade" not in page
    assert "期望价格" in page and "出让股权" in page
    assert not [n for n in _buyer_names(db_url) if n in page]
    kiln = _get(db_url, Target, code_name="Project Kiln")
    detail = c.get(f"/opportunities/{kiln.id}").text
    for secret in (kiln.legal_name, kiln.short_name, kiln.owner_name, "无锡", "江苏"):
        assert secret not in detail
    jade = _get(db_url, Target, code_name="Project Jade")
    assert c.get(f"/opportunities/{jade.id}").status_code == 404


def test_seller_intake_creates_a_draft_mandate(app, db_url):
    c = client(app)
    r = c.post("/sell", data={"company": "示例·某贸易公司", "name": "李", "contact": "139", "sector": "b2b_distribution",
                              "province": "浙江", "revenue": "30", "consent": "1"})
    assert "已收到" in r.text
    t = _get(db_url, Target, legal_name="示例·某贸易公司")
    assert t.status == "draft" and t.code_name.startswith("Project ")
    assert "示例·某贸易公司" not in c.get("/opportunities").text


def test_seller_intake_without_company_name_and_in_wan(app, db_url):
    c = client(app)
    r = c.post("/zh/sell", data={"name": "王", "contact": "138-intake-wan", "sector": "industrial_services",
                                 "province": "广西", "revenue": "3000", "net_profit": "250", "unit": "wan", "consent": "1"})
    assert "已收到" in r.text
    t = _get(db_url, Target, contact_info="138-intake-wan")
    assert t.legal_name == "未提供 Not given" and t.province == "广西"
    assert t.revenue == 30 and t.net_profit == 2.5


def test_sell_page_editions_are_clean(app):
    zh = client(app).get("/zh/sell").text
    assert "工业服务（检测、维保）</option>" in zh and ">新疆<" in zh and ">其他<" in zh
    assert 'name="unit" value="wan"' in zh and "为什么现在考虑出售" in zh and "privacy-promise" in zh
    en = client(app, lang="en").get("/en/sell").text
    assert ">Industrial services</option>" in en and ") / Industrial" not in en
    assert 'name="unit" value="m"' in en and "Why plan a sale now" in en
    for cjk in ("为什么", "接班", "万元"):
        assert cjk not in en


def test_anonymous_inquiry_reaches_the_deal_manager(app, db_url):
    c = client(app)
    kiln = _get(db_url, Target, code_name="Project Kiln")
    r = c.post(f"/opportunities/{kiln.id}/inquiry", data={"name": "张伟", "company": "示例·某涂料集团",
                                                          "contact": "zw@example.cn", "message": "寻找华东涂料企业"})
    assert "请同意" in r.text
    c.post(f"/opportunities/{kiln.id}/inquiry", data={"name": "张伟", "company": "示例·某涂料集团", "contact": "zw@example.cn",
                                                      "message": "寻找华东涂料企业", "consent": "1"})
    page = client(app, DM).get(I).text
    assert "示例·某涂料集团" in page and "寻找华东涂料企业" in page


# ---------------------------------------------------------------- access control

@pytest.mark.parametrize("url", ["/seller", "/buyer", I, f"{I}/pipeline", f"{I}/audit"])
def test_anonymous_users_are_sent_to_sign_in(app, url):
    r = client(app).get(url, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/login")


def test_roles_cannot_cross(app):
    assert client(app, SELLER).get(I).status_code == 403
    assert client(app, BUYER).get(I).status_code == 403
    assert client(app, BUYER).get("/seller").status_code == 403
    assert client(app, SELLER).get("/buyer").status_code == 403


def test_seller_cannot_open_another_mandate(app, db_url):
    kiln = _get(db_url, Target, code_name="Project Kiln")
    assert client(app, SELLER).get(f"/seller/{kiln.id}").status_code == 404


def test_wrong_password_is_refused_and_logged(app, db_url):
    r = client(app).post("/login", data={"email": DM, "password": "wrong-password"})
    assert "邮箱或密码不正确" in r.text
    assert _get(db_url, AuditEvent, action="sign_in_failed") is not None


def test_internal_pages_are_marked_internal(app, db_url):
    c = client(app, DM)
    jade = _get(db_url, Target, code_name="Project Jade")
    for url in (I, f"{I}/pipeline", f"{I}/buyers", f"{I}/dashboard", f"{I}/audit", f"{I}/targets/new",
                f"{I}/targets/{jade.id}"):
        r = c.get(url)
        assert r.status_code == 200, url
        assert "内部页面：仅限项目负责人使用" in r.text, url
        assert "Internal page for deal managers only" in c.get("/en"+url).text, url


@pytest.mark.parametrize(("lang", "label"), [("en", "Create a Teaser"), ("zh", "创建项目简介")])
def test_dashboard_teaser_launcher_opens_selected_studio(app, db_url, lang, label):
    manager = client(app, DM)
    project = _get(db_url, Target, code_name="Project Kiln")
    shortcut = f"/{lang}/internal/teaser-studio"
    for page in (f"/{lang}/internal", f"/{lang}/internal/dashboard"):
        response = manager.get(page)
        assert f'action="{shortcut}"' in response.text
        assert f'<button type="submit">{label}</button>' in response.text
        assert f'<option value="{project.id}">' in response.text
        assert f'src="/{lang}/internal/teaser-demo/orchid-zh.mp4"' in response.text
        assert ("观看中文操作演示" if lang == "zh" else "Watch the demo (Chinese)") in response.text

    destination = f"/{lang}/internal/targets/{project.id}/teaser-studio"
    params = {"target_id": project.id}
    redirect = manager.get(shortcut, params=params, follow_redirects=False)
    assert redirect.status_code == 303 and redirect.headers["location"] == destination
    studio = manager.get(destination)
    assert studio.status_code == 200
    assert (studio.text.index('id="studio-documents"')
            < studio.text.index(f'src="/{lang}/internal/teaser-demo/orchid-zh.mp4"')
            < studio.text.index("data-studio-upload"))
    assert manager.get(shortcut, params={"target_id": 0}).status_code == 404
    assert client(app, SELLER).get(shortcut, params=params).status_code == 403


def test_teaser_demo_streams_byte_ranges_for_deal_managers(app):
    url = "/zh/internal/teaser-demo/orchid-zh.mp4"
    response = client(app, DM).get(url, headers={"Range": "bytes=0-15"})
    assert response.status_code == 206
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["content-range"].startswith("bytes 0-15/")
    assert response.content[4:8] == b"ftyp"
    assert client(app, SELLER).get(url).status_code == 403
    assert client(app).get(url, follow_redirects=False).status_code == 303


# ---------------------------------------------------------------- seller portal

def test_seller_portal_hides_plans_demand_and_buyer_names(app, db_url):
    page = client(app, SELLER).get("/seller").text
    assert "Project Jade" in page and "期望价格" in page
    assert not [n for n in _buyer_names(db_url) if n in page]
    for word in ("方案", "需求统计", "成功费", "平台分成"):
        assert word not in page, word
    assert not re.search(r"\b(plan|demand)\b", page, re.I)
    assert not re.search(r"RMB [\d.]+–[\d.]*m", page)  # a buyer's own size range could fingerprint it


def test_seller_approves_a_buyer(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    seller = client(app, SELLER)
    page = seller.get(f"/seller/{jade.id}").text
    match_id = int(re.search(rf"/seller/{jade.id}/matches/(\d+)/approve", page).group(1))
    assert "已发送简介" in seller.post(f"/seller/{jade.id}/matches/{match_id}/approve").text
    assert _get(db_url, Match, id=match_id).stage == "teaser_sent"


def test_seller_uploads_and_deal_manager_extracts(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    csv = "单位：万元\n项目,2023,2024,2025\n营业收入,10400,11800,12600\n净利润,890,1020,1150\n".encode()
    r = client(app, SELLER).post(f"/seller/{jade.id}/documents", data={"kind": "financials"},
                                 files={"file": ("fs.csv", csv, "text/csv")})
    assert "已上传" in r.text
    doc = _get(db_url, Document, filename="fs.csv")
    dm = client(app, DM)
    assert doc.security_status == "quarantined" and not doc.text
    dm.post(f"{I}/documents/{doc.id}/scan")
    r = dm.post(f"{I}/documents/{doc.id}/extract")
    assert "个数字待审核" in r.text and "营业收入,10400" in r.text
    with db.session_scope(db_url) as s:
        f = next(f for f in s.get(Target, jade.id).fields if f.field == "revenue" and f.period == "2025")
        assert f.value == 126.0 and f.unit_in_source == "万元"
        fid = f.id
    dm.post(f"{I}/fields/{fid}/review", data={"decision": "confirm", "value": "125.5"})
    assert _get(db_url, Target, id=jade.id).financials["2025"]["revenue"] == 125.5


def test_upload_rejects_unsupported_files(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    r = client(app, SELLER).post(f"/seller/{jade.id}/documents", data={"kind": "other"},
                                 files={"file": ("run.exe", b"MZ", "application/octet-stream")})
    assert "仅支持" in r.text


def test_batch_upload_studio_and_pdf_export(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    dm = client(app, DM)
    r = dm.post(f"{I}/targets/{jade.id}/documents/batch", data={"kind": "tax"}, files=[
        ("files", ("a100000-2024.txt", "2024年度\n单位：万元\n营业收入 11800\n利润总额 1400\n净利润 1020\n应纳税所得额 1500\n".encode(), "text/plain")),
        ("files", ("a100000-2025.txt", "2025年度\n单位：万元\n营业收入 12600\n利润总额 1700\n净利润 1280\n应纳税所得额 1800\n".encode(), "text/plain")),
    ])
    assert "2 files quarantined" in r.text
    studio = dm.get(f"{I}/targets/{jade.id}/teaser-studio")
    assert studio.status_code == 200 and "智能项目简介构建工作台" in studio.text
    assert "不会自动发布" in studio.text
    artifact = _get(db_url, Teaser, target_id=jade.id)
    exported = dm.get(f"{I}/teasers/{artifact.id}/pdf")
    assert exported.status_code == 200 and exported.headers["content-type"] == "application/pdf"
    assert exported.content.startswith(b"%PDF-")


def test_studio_processes_batch_then_generates_both_drafts(app, db_url, monkeypatch):
    from mamatch import upload_security
    from mamatch.models import ExtractedField

    dm = client(app, DM)
    r = dm.post("/en/internal/targets", data={"code_name": "Project Workflow", "legal_name": "事务测试有限公司",
                "province": "浙江", "sector": "machinery"}, follow_redirects=False)
    mandate = r.headers["location"]
    tid = int(mandate.rsplit("/", 1)[1])
    studio = mandate + "/teaser-studio"
    monkeypatch.setattr(upload_security, "scan", lambda doc: "error" if doc.filename == "blocked.txt" else "clean")
    r = dm.post(mandate + "/documents/batch", data={"studio": "true", "kind": "financials"}, files=[
        ("files", ("statement.txt", "单位：万元\n2025年度\n营业收入 12600\n净利润 1280".encode(), "text/plain")),
        ("files", ("blocked.txt", "单位：万元\n2025年度\n营业收入 9000".encode(), "text/plain")),
    ], follow_redirects=False)
    assert r.headers["location"].startswith(studio + "?")
    statement = _get(db_url, Document, filename="statement.txt")
    blocked = _get(db_url, Document, filename="blocked.txt")
    process = studio + "/documents/{}/process"
    header = {"Accept": "application/json"}
    assert dm.post(process.format(blocked.id), headers=header).json()["status"] == "error"
    assert dm.post(process.format(statement.id), headers=header).json() == {
        "status": "processed", "count": 2, "message": "Processed",
        "kind": "Financial statements, last 3 years",
    }
    assert dm.post(process.format(statement.id), headers=header).json()["count"] == 0
    assert client(app, SELLER).post(process.format(statement.id), headers=header).status_code == 403
    dm.post(studio + "/draft", data={"language": "both"})
    with db.session_scope(db_url) as check:
        assert check.get(Target, tid).teasers == []
        rows = check.scalars(select(ExtractedField).where(ExtractedField.target_id == tid)).all()
        assert len(rows) == 2 and {f.document_id for f in rows} == {statement.id}
        ids = [f.id for f in rows]
    for field_id in ids:
        dm.post(f"/en/internal/fields/{field_id}/review", data={"decision": "confirm", "studio": "true"})
    for _ in range(2):
        dm.post(studio + "/draft", data={"language": "both"})
    assert dm.get(studio).text.count('<article class="teaser">') == 2
    with db.session_scope(db_url) as check:
        drafts = check.get(Target, tid).teasers
        assert len(drafts) == 2 and {d.language for d in drafts} == {"zh", "en"}
        assert all(d.status == "draft" and d.seller_approved_at is None for d in drafts)
        draft_ids = [d.id for d in drafts]
    for teaser_id in draft_ids:
        r = dm.get(f"/en/internal/teasers/{teaser_id}/pdf?preview=true")
        assert r.headers["content-disposition"].startswith("inline;")
        assert r.content.startswith(b"%PDF-")
        extended = f"/en/internal/teasers/{teaser_id}/pdf?institutional=true"
        exported = dm.get(extended)
        assert exported.headers["content-disposition"].startswith("attachment;")
        assert "-institutional.pdf" in exported.headers["content-disposition"]
        assert exported.content.startswith(b"%PDF-")
        assert client(app, SELLER).get(extended).status_code == 403


def test_studio_mixed_upload_and_later_append_keep_reviewed_years(app, db_url):
    dm = client(app, DM)
    mandate = dm.post("/zh/internal/targets", data={"code_name": "混合批次测试", "legal_name": "虚构测试公司"},
                      follow_redirects=False).headers["location"]
    target_id = int(mandate.rsplit("/", 1)[-1])
    studio = mandate + "/teaser-studio"
    fixture = Path(__file__).resolve().parents[1] / "demo_packages/project-orchid"
    upload = mandate + "/documents/batch"
    processing = {"Accept": "application/json"}
    batch = {"studio": "true", "kind": "auto", "process_new": "true"}
    names = ("A100000-2025.pdf", "三年财务报表.xlsx", "营业执照及股权说明.docx")
    unknown = "访谈纪要.txt"
    response = dm.post(upload, data=batch, follow_redirects=False, files=[
        *[("files", (name, (fixture / name).read_bytes(), "application/octet-stream")) for name in names],
        ("files", (unknown, "2025年客户访谈\n单位：万元\n营业收入 999".encode(), "text/plain")),
    ])
    ids = parse_qs(urlsplit(response.headers["location"]).query)["batch"][0].split(",")
    assert len(ids) == 4
    assert [_get(db_url, Document, id=int(ident)).kind for ident in ids] == ["auto"] * 4
    assert all(dm.get("/zh/internal/documents/" + ident).status_code == 423 for ident in ids)
    assert [dm.post(f"{studio}/documents/{ident}/process", headers=processing).json()["status"] for ident in ids] == [
        "processed", "processed", "reference", "unclassified",
    ]
    assert [_get(db_url, Document, id=int(ident)).kind for ident in ids] == [
        "tax", "financials", "ownership", "auto",
    ]
    with db.session_scope(db_url) as check:
        target = check.get(Target, target_id)
        initial = next(row for row in target.fields
                       if row.document_id == int(ids[0]) and row.period == "2025" and row.field == "revenue")
        assert initial.value == 126
        assert all(row.document_id not in {int(ids[2]), int(ids[3])} for row in target.fields)
        reviewed_id = initial.id
    dm.post(f"/zh/internal/fields/{reviewed_id}/review", data={"decision": "confirm", "studio": "true"})
    appended_name = "A100000-2023.pdf"
    later = dm.post(upload, data=batch, follow_redirects=False, files=[
        ("files", (appended_name, (fixture / appended_name).read_bytes(), "application/pdf")),
    ])
    appended_id = parse_qs(urlsplit(later.headers["location"]).query)["batch"][0]
    assert appended_id not in ids
    assert dm.post(f"{studio}/documents/{appended_id}/process", headers=processing).json()["status"] == "processed"
    assert dm.post(f"{studio}/documents/{ids[-1]}/classify", data={"kind": "other"}).status_code == 200
    assert dm.post(f"{studio}/documents/{ids[0]}/classify", data={"kind": "other"}).status_code == 409
    with db.session_scope(db_url) as check:
        target = check.get(Target, target_id)
        assert target.financials == {"2025": {"revenue": 126}}
        assert len(target.documents) == 5
        assert any(row.document_id == int(appended_id) and row.period == "2023" and row.value == 96
                   and row.page == 1 and row.status == "proposed" and row.quote for row in target.fields)
    assert "上传与追加资料" in dm.get(studio).text
    assert "Upload and add documents" in dm.get(studio.replace("/zh/", "/en/")).text


def test_upload_can_open_a_private_review_draft_before_figures_are_confirmed(app, db_url, monkeypatch):
    from mamatch import upload_security
    from mamatch.models import ExtractedField

    dm = client(app, DM)
    mandate = dm.post("/en/internal/targets", data={"code_name": "Project Preview", "legal_name": "虚构复核有限公司",
                      "sector": "machinery", "province": "江苏"}, follow_redirects=False).headers["location"]
    target_id = int(mandate.rsplit("/", 1)[-1])
    studio = mandate + "/teaser-studio"
    preview = studio + "?working_draft=true"
    monkeypatch.setattr(upload_security, "scan", lambda doc: "error" if doc.filename == "blocked.txt" else "clean")
    fixture = Path(__file__).resolve().parents[1] / "demo_packages/project-orchid"
    statement = "A100000-2025.pdf"
    conflicting = "A100000\n2024年度\n单位：万元\n营业收入 8800\n利润总额 1400".encode()
    unsafe = "A100000\n2025年度\n单位：万元\n营业收入 500000".encode()
    result = dm.post(mandate + "/documents/batch",
                     data={"studio": "true", "kind": "auto", "process_new": "true", "working_draft": "true"},
                     files=[("files", (year, (fixture / year).read_bytes(), "application/pdf"))
                            for year in ("A100000-2024.pdf", statement)] +
                           [("files", ("comparison.txt", conflicting, "text/plain")),
                            ("files", ("blocked.txt", unsafe, "text/plain"))], follow_redirects=False)
    query = parse_qs(urlsplit(result.headers["location"]).query)
    document_ids = query["batch"][0].split(",")
    assert query["draft_after_batch"] == ["true"]
    assert len(document_ids) == 4
    assert "Financial figures are missing" in dm.get(preview).text
    for document_id in document_ids:
        dm.post(f"{studio}/documents/{document_id}/process", headers={"Accept": "application/json"})
    html = dm.get(preview).text
    assert "Internal review only" in html and "RMB 100–200m" in html
    assert "Needs investigation" in html and "RMB 50–100m" not in html
    assert "500000" not in html and "/pdf?institutional=true" not in html
    assert "待复核的匿名项目简介" in dm.get(preview.replace("/en/", "/zh/")).text
    assert client(app, SELLER).get(preview).status_code == 403
    assert "Confirm latest-year revenue and net profit" in dm.post(studio + "/draft", data={"language": "en"}).text
    with db.session_scope(db_url) as check:
        target = check.get(Target, target_id)
        assert not target.teasers and not target.financials and target.revenue is None
        fields = {row.field: row.id for row in target.fields if row.period == "2025"}
        assert all(row.document_id != int(document_ids[-1]) for row in target.fields)
    for key in ("revenue", "net_profit"):
        payload = {"decision": "confirm", "studio": "true", "working_draft": "true"}
        if key == "revenue":
            payload["value"] = "98"
        reviewed = dm.post(f"/en/internal/fields/{fields[key]}/review", data=payload, follow_redirects=False)
        assert reviewed.headers["location"] == preview + "#studio-reconciliation"
    assert "RMB 50–100m" in dm.get(preview).text
    dm.post(studio + "/draft", data={"language": "en"})
    with db.session_scope(db_url) as check:
        target = check.get(Target, target_id)
        assert target.financials["2025"]["revenue"] == 98
        assert len(target.teasers) == 1
        teaser = target.teasers[0]
        assert teaser.status == "draft" and teaser.seller_approved_at is None
        assert teaser.body["facts"]["revenue_band"] == "50–100百万元"
        teaser_id = teaser.id
    assert dm.get(f"/en/internal/teasers/{teaser_id}/pdf?institutional=true").status_code == 200


def test_seller_saves_questionnaire(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    y = datacheck.years()[-1]
    r = client(app, SELLER).post(f"/seller/{jade.id}/data", data={f"fin_{y}_revenue": "127", "d_land": "leased"})
    assert "已保存" in r.text
    assert _get(db_url, Target, id=jade.id).disclosures["land"] == "leased"


# ---------------------------------------------------------------- buyer portal, NDA, data room

def test_buyer_registers_and_structures_a_thesis(app, db_url):
    c = client(app)
    r = c.post("/register", data={"email": "new.buyer@example.test", "password": "long-enough-pw", "name": "赵",
                                  "organization": "示例·新买方", "kind": "private", "consent": "1"})
    assert "收购方向" in r.text
    r = c.post("/buyer/thesis/suggest", data={"thesis_text": "收购浙江、江苏的精密加工企业，交易金额1000-3000万，不考虑食品。"})
    assert 'value="metal_fab" checked' in r.text and 'value="浙江" checked' in r.text
    r = c.post("/buyer/thesis", data={"name": "示例·新买方", "kind": "private", "uscc": "91320500MA00007777",
                                      "target_sectors": ["metal_fab"], "target_regions": ["浙江"], "deal_size_min": "10",
                                      "deal_size_max": "30", "funding_max": "30", "funding_evidence": "bank_letter",
                                      "consent": "1"})
    assert "已保存" in r.text
    b = _get(db_url, Buyer, name="示例·新买方")
    assert b.status == "registered" and b.funding_max == 30
    r = client(app, DM).post(f"{I}/buyers/{b.id}/verify")
    assert "已认证" in r.text and _get(db_url, Buyer, id=b.id).status == "verified"


def test_unverified_buyer_cannot_request_an_introduction(app, db_url):
    kiln = _get(db_url, Target, code_name="Project Kiln")
    assert "尚未通过审核" in client(app, PENDING).post(f"/opportunities/{kiln.id}/request").text


def test_buyer_request_then_analyst_approval_then_nda(app, db_url):
    delta = _get(db_url, Target, code_name="Project Delta")
    buyer = client(app, BUYER)
    assert "已提交引荐申请" in buyer.post(f"/opportunities/{delta.id}/request").text
    m = _get(db_url, Match, target_id=delta.id, buyer_id=_get(db_url, Buyer, external_id="EX000").id)
    assert "演示：接受保密承诺" not in buyer.get("/buyer").text
    client(app, DM).post(f"{I}/matches/{m.id}/decision", data={"decision": "accept"})
    assert "演示：接受保密承诺" in buyer.get("/buyer").text
    assert "Demo: accept undertaking" in buyer.get("/en/buyer").text
    buyer.post(f"/buyer/deals/{m.id}/nda")
    m = _get(db_url, Match, id=m.id)
    assert m.stage == "nda_signed" and m.nda_version


def test_data_room_needs_nda_seller_grant_and_flag(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    dm = client(app, DM)
    dm.post(f"{I}/targets/{jade.id}/documents", data={"kind": "license"},
            files={"file": ("licence.txt", "营业执照".encode(), "text/plain")})
    doc = _get(db_url, Document, filename="licence.txt")
    dm.post(f"{I}/documents/{doc.id}/scan")
    buyer, other = client(app, BUYER), client(app, PENDING)
    assert buyer.get(f"/buyer/documents/{doc.id}").status_code == 404  # not in the data room yet
    dm.post(f"{I}/documents/{doc.id}/data-room")
    assert buyer.get(f"/buyer/documents/{doc.id}").status_code == 404  # seller has not granted access
    nda = next(mid for mid, st in _matches(db_url, jade.id) if st == "nda_signed")
    dm.post(f"/internal/handoffs/{nda}/request-access", data={"days": 7})
    client(app, SELLER).post(f"/seller/{jade.id}/matches/{nda}/grant")
    assert buyer.get(f"/buyer/documents/{doc.id}").status_code == 404  # approval alone is not provisioning
    dm.post(f"/internal/handoffs/{nda}/provision")
    r = buyer.get(f"/buyer/documents/{doc.id}")
    assert r.status_code == 200 and r.content == "营业执照".encode()
    assert other.get(f"/buyer/documents/{doc.id}").status_code == 404  # another buyer
    with db.session_scope(db_url) as s:
        actions = [e.action for e in s.scalars(select(AuditEvent).where(AuditEvent.document_id == doc.id))]
    assert "document_view" in actions and actions.count("document_denied") >= 3


def test_buyer_cannot_act_on_another_buyers_deal(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    nda = next(mid for mid, st in _matches(db_url, jade.id) if st == "nda_signed")
    assert client(app, PENDING).post(f"/buyer/deals/{nda}/nda").status_code == 404


# ---------------------------------------------------------------- deal manager

def test_deal_manager_mandate_flow(app, db_url):
    dm = client(app, DM)
    r = dm.post(f"{I}/targets", data={"code_name": "Project Test", "legal_name": "测试有限公司", "province": "浙江",
                                      "sector": "machinery", "revenue": "30", "net_profit": "3", "asking_value": "12",
                                      "stake_pct": "60", "payment_terms": "cash"})
    assert r.status_code == 200 and "Project Test" in r.text and "/invite/" in r.text
    url = str(r.url.path)
    tid = int(url.rsplit("/", 1)[1])
    assert "10–20百万元" in r.text and "60–70%" in r.text
    r = dm.post(f"{url}/teaser", data={"language": "zh"})
    tz = int(re.search(rf"{I}/teasers/(\d+)/approve", r.text).group(1))
    from mamatch import release
    from mamatch.models import Teaser
    with db.session_scope(db_url) as review_session:
        artifact = review_session.get(Teaser, tz)
        claim_paths = [path for path, _ in release.assertions(artifact.body)]
    dm.post(f"{url}/documents", data={"kind": "other"}, files={"file": ("review-source.txt", b"Fictional test source", "text/plain")})
    with db.session_scope(db_url) as review_session:
        source_id = review_session.scalar(select(Document.id).where(Document.target_id == tid))
    dm.post(f"{I}/documents/{source_id}/scan")
    for path in claim_paths:
        dm.post(f"{I}/review/teaser/{tz}", data={"claim_path": path, "evidence_ref": "Test fixture supporting material, page 1", "document_id": source_id})
    dm.post(f"{I}/teasers/{tz}/approve")
    assert "seller must approve" in dm.post(f"{url}/visibility", data={"visibility": "listed"}).text
    # The seller opens their account from the invite link, states their authority and approves the teaser.
    token = re.search(r"/invite/([\w-]+)", dm.get(url).text).group(1)
    seller = client(app)
    seller.post(f"/invite/{token}", data={"name": "测", "email": "s.test@example.test", "password": "long-enough-pw",
                                          "owner_role": "legal_rep", "confirm_authority": "1"})
    assert seller.post(f"/seller/{tid}/teasers/{tz}/approve").status_code == 200
    r = seller.post(f"/seller/{tid}/visibility", data={"visibility": "listed"})
    assert "尚未核验" in r.text  # authority not verified yet
    assert "Upload the business licence" in dm.post(f"{url}/authority").text
    for kind in ("license", "ownership"):
        seller.post(f"/seller/{tid}/documents", data={"kind": kind}, files={"file": (f"{kind}.txt", b"x", "text/plain")})
    with db.session_scope(db_url) as check:
        ids = [d.id for d in check.get(Target, tid).documents]
    for did in ids:
        dm.post(f"{I}/documents/{did}/scan")
    dm.post(f"{url}/authority", data={"note": "licence checked"})
    seller.post(f"/seller/{tid}/visibility", data={"visibility": "listed"})
    t = _get(db_url, Target, id=tid)
    assert t.visibility == "listed" and t.status == "in_market" and t.authority_verified_at
    assert "测试有限公司" not in client(app).get(f"/opportunities/{tid}").text
    assert client(app).get(f"/invite/{token}").status_code == 404  # one-time link


def test_operator_cannot_skip_seller_or_nda_steps(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    dm = client(app, DM)
    ms = _matches(db_url, jade.id)
    shortlisted = next(mid for mid, st in ms if st == "shortlisted")
    assert "seller approves" in dm.post(f"{I}/matches/{shortlisted}/move", data={"to_stage": "teaser_sent"}).text
    assert "signs the NDA" in dm.post(f"{I}/matches/{shortlisted}/move", data={"to_stage": "nda_signed"}).text


def test_closing_records_the_success_fee(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    dm = client(app, DM)
    nda = next(mid for mid, st in _matches(db_url, jade.id) if st == "nda_signed")
    for stage in ("im_sent", "loi", "closing"):
        dm.post(f"{I}/matches/{nda}/move", data={"to_stage": stage})
    assert "Record the closing value" in dm.post(f"{I}/matches/{nda}/move", data={"to_stage": "closed"}).text
    assert "Success fee RMB" in dm.post(f"{I}/matches/{nda}/close", data={"deal_value": "88"}).text
    assert _get(db_url, Target, id=jade.id).status == "closed"


def test_status_changes_are_audited(app, db_url):
    delta = _get(db_url, Target, code_name="Project Delta")
    dm = client(app, DM)
    dm.post(f"{I}/targets/{delta.id}/status", data={"to": "matching_paused", "note": "seller on holiday"})
    t = _get(db_url, Target, id=delta.id)
    assert t.status == "matching_paused" and t.visibility == "private"  # paused mandates leave the public site
    assert "seller on holiday" in dm.get(f"{I}/audit?target={delta.id}").text


# ---------------------------------------------------------------- languages (one language per page)

@pytest.mark.parametrize("accept, expected", [("zh-CN,zh;q=0.9,en;q=0.8", "/zh/"), ("en-GB,en;q=0.9", "/en/"),
                                              ("ja-JP,ja;q=0.9", "/en/"), ("de-DE,en;q=0.5,zh;q=0.8", "/zh/"), ("", "/en/")])
def test_neutral_homepage_follows_the_browser(app, accept, expected):
    r = client(app, lang=accept).get("/?ref=x", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == expected + "?ref=x"


def test_remembered_switch_wins_and_editions_never_redirect(app):
    c = client(app, lang="en-US")
    c.cookies.set("mm_lang", "zh")
    assert c.get("/", follow_redirects=False).headers["location"] == "/zh/"
    r = c.get("/en/opportunities", follow_redirects=False)
    assert r.status_code == 200 and '<html lang="en">' in r.text  # a direct edition link is never redirected


def test_english_edition_has_no_chinese_interface_text(app, db_url):
    import re as _re

    c = client(app, lang="zh-CN")
    data_names = _buyer_names(db_url)
    with db.session_scope(db_url) as s:
        data_names += [t.code_name for t in s.scalars(select(Target))] + ["示例·长三角并购顾问事务所"]
    kiln = _get(db_url, Target, code_name="Project Kiln")
    for url in ("/en/", "/en/opportunities", "/en/sell", "/en/buy", "/en/fees", "/en/security", "/en/login", "/en/register",
                "/en/faq", "/en/conduct", f"/en/opportunities/{kiln.id}", f"/en/opportunities/{kiln.id}/report"):
        text = _re.sub(r"<[^>]+>", " ", c.get(url).text)
        for name in data_names:
            text = text.replace(name, "")
        text = text.replace("中文", "")  # the language switch names itself
        assert not _re.search(r"[\u4e00-\u9fff]", text), (url, _re.findall(r".{20}[\u4e00-\u9fff]+.{20}", text)[:3])


def test_links_and_redirects_stay_in_the_edition(app, db_url):
    c = client(app, lang="zh-CN")
    page = c.get("/en/opportunities").text
    assert 'href="/en/opportunities/' in page and 'href="/zh/opportunities"' in page  # cards, switch
    kiln = _get(db_url, Target, code_name="Project Kiln")
    r = c.post(f"/en/opportunities/{kiln.id}/inquiry", data={"name": "Li"}, follow_redirects=False)
    assert r.headers["location"].startswith(f"/en/opportunities/{kiln.id}")
    r = client(app, lang="zh-CN").get("/en/seller", follow_redirects=False)
    assert r.headers["location"].startswith("/en/login")


def test_portals_in_english(app):
    seller = client(app, SELLER, lang="en-US").get("/seller").text
    for words in ("Where your sale stands", "Document checklist", "Your listing card", "Questions buyers will ask"):
        assert words in seller
    assert "资料清单" not in seller and "补充问卷" not in seller
    buyer = client(app, BUYER, lang="en-US").get("/buyer").text
    assert "Acquisition thesis" in buyer and "收购方向" not in buyer


def test_detailed_search_page(app):
    c = client(app, lang="en-US")
    page = c.get("/en/opportunities?q=coatings&revenue_min=20&profitable=yes&reasons=strategic").text
    assert "Detailed search" in page and "Project Kiln" in page and "Project Delta" not in page
    assert "1 of 2 listings" in page and "Net margin" in page and "Industrial anti-corrosion coatings" in page
    zh = client(app).get("/zh/opportunities?margin_min=10").text
    assert "详细搜索" in zh and "工业防腐涂料" in zh


def test_faq_and_why_section_in_both_languages(app):
    en = client(app, lang="en-US")
    home = en.get("/en/").text
    assert "Our approach" in home and "Joe Chang" not in home
    assert "Hand your company on to the right owner" in home
    assert "把企业交棒给对的人" in client(app).get("/zh/").text
    assert "bulge-bracket investment banks, major law firms and Big Four accounting firms" in home
    faq = en.get("/en/faq").text
    assert "Frequently asked questions" in faq and "How do fees work for advisers?" in faq and "25%" in faq and "unaffected" not in home
    zh = client(app).get("/zh/faq").text
    assert "常见问题" in zh and "顾问的收费如何安排" in zh
    assert "How do you verify authority?" in faq and "Can an adviser make decisions for the client?" in faq
    assert "What does the US market show?" in faq and "Japan" not in faq and "日本" not in zh
    assert "Japan" not in home and "日本" not in client(app).get("/zh/").text


def test_adviser_can_submit_for_a_client(app, db_url):
    c = client(app)
    r = c.post("/sell", data={"company": "示例·客户公司", "name": "王会计", "contact": "138", "consent": "1",
                              "submitted_by": "adviser"})
    assert "请填写您的机构名称" in r.text
    c.post("/sell", data={"company": "示例·客户公司", "name": "王会计", "contact": "138", "consent": "1",
                          "submitted_by": "adviser", "adviser_firm": "示例·某会计师事务所"})
    t = _get(db_url, Target, legal_name="示例·客户公司")
    assert t.submitted_by == "adviser" and t.adviser_firm == "示例·某会计师事务所"
    assert "示例·某会计师事务所" in client(app, DM).get(I).text



ADVISER = "adviser@demo.mamatch.test"


def test_adviser_journey_with_client_authorisation(app, db_url):
    # 1. A new adviser registers and must be verified before acting for anyone.
    adv = client(app)
    adv.post("/register/adviser", data={"email": "cpa@example.test", "password": "long-enough-pw", "name": "周",
                                        "firm": "示例·某会计师事务所", "profession": "accountant", "license_no": "CPA-123",
                                        "consent": "1"})
    data = {"company": "示例·客户企业有限公司", "owner_name": "示例·赵总", "owner_contact": "139", "sector": "food",
            "province": "浙江", "revenue": "30", "confirm": "1"}
    adv.post("/adviser/mandates", data=data)
    assert _get(db_url, Target, legal_name="示例·客户企业有限公司") is None
    from mamatch.models import Adviser
    a = _get(db_url, Adviser, firm="示例·某会计师事务所")
    dm = client(app, DM)
    assert "示例·某会计师事务所" in dm.get(f"{I}/advisers").text
    dm.post(f"{I}/advisers/{a.id}/verify")
    # 2. The verified adviser opens the mandate and gets the owner's authorisation link.
    r = adv.post("/adviser/mandates", data=data)
    t = _get(db_url, Target, legal_name="示例·客户企业有限公司")
    assert t.submitted_by == "adviser" and "/invite/" in r.text
    token = re.search(r"/invite/([\w-]+)", r.text).group(1)
    # 3. The owner opens their account, states their role and signs the adviser's authorisation.
    invite = client(app).get(f"/invite/{token}").text
    assert "示例·某会计师事务所" in invite and "授权" in invite
    owner = client(app)
    r = owner.post(f"/invite/{token}", data={"name": "赵", "email": "owner@example.test", "password": "long-enough-pw",
                                             "owner_role": "shareholder", "share_pct": "80", "confirm_authority": "1"})
    assert "请确认对顾问的授权" in r.text  # the authorisation must be accepted explicitly
    owner.post(f"/invite/{token}", data={"name": "赵", "email": "owner@example.test", "password": "long-enough-pw",
                                         "owner_role": "shareholder", "share_pct": "80", "confirm_authority": "1",
                                         "accept": "1"})
    def auth_state(tid):
        with db.session_scope(db_url) as s:
            tt = s.get(Target, tid)
            return tt.owner_role, tt.owner_share_pct, tt.authority_verified_at, [(a.id, a.status) for a in tt.authorizations]

    role, share, _, auths = auth_state(t.id)
    assert role == "shareholder" and share == 80 and auths[0][1] == "owner_confirmed"
    # 4. The adviser uploads the documents; the deal manager verifies authority, which activates the authorisation.
    for kind in ("license", "ownership"):
        r = adv.post(f"/adviser/{t.id}/documents", data={"kind": kind}, files={"file": (f"{kind}.txt", b"x", "text/plain")})
        assert "已上传" in r.text
    with db.session_scope(db_url) as check:
        ids = [d.id for d in check.get(Target, t.id).documents]
    for did in ids:
        dm.post(f"{I}/documents/{did}/scan")
    dm.post(f"{I}/targets/{t.id}/authority", data={"note": "执照与股东名册一致"})
    _, _, verified_at, auths = auth_state(t.id)
    assert verified_at and auths[0][1] == "verified"
    # 5. The adviser cannot make the owner's decisions, and loses access when the owner revokes.
    assert adv.post(f"/seller/{t.id}/visibility", data={"visibility": "listed"}).status_code == 403
    owner.post(f"/seller/{t.id}/authorizations/{auths[0][0]}/revoke")
    assert adv.get(f"/adviser/{t.id}").status_code == 404
    with db.session_scope(db_url) as s:
        actions = {e.action for e in s.scalars(select(AuditEvent).where(AuditEvent.target_id == t.id))}
    assert {"authorization_requested", "authorization_confirmed", "authority_verified", "authorization_revoked"} <= actions


def test_adviser_sees_only_authorised_mandates(app, db_url):
    adv = client(app, ADVISER)
    delta = _get(db_url, Target, code_name="Project Delta")  # authorised in the seed
    jade = _get(db_url, Target, code_name="Project Jade")
    assert adv.get(f"/adviser/{delta.id}").status_code == 200
    assert adv.get(f"/adviser/{jade.id}").status_code == 404
    assert client(app, ADVISER).get(I).status_code == 403


# ---------------------------------------------------------------- offers, bulk send, sharing

def test_seller_compares_offers_without_seeing_buyer_names(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    page = client(app, SELLER, lang="en-US").get(f"/en/seller/{jade.id}").text
    assert "Offers side by side" in page and "85–95" in page and "70–80" in page
    assert page.index("85–95") < page.index("70–80")  # highest implied value first
    assert not [n for n in _buyer_names(db_url) if n in page]
    internal = client(app, DM).get(f"{I}/targets/{jade.id}").text
    assert "示例·华东精密科技" in internal and "85–95" in internal


def test_buyer_offer_needs_nda_and_own_deal(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    buyer = client(app, BUYER)
    nda = next(mid for mid, st in _matches(db_url, jade.id) if st == "nda_signed"
               and _get(db_url, Match, id=mid).buyer_id == _get(db_url, Buyer, external_id="EX000").id)
    r = buyer.post(f"/buyer/deals/{nda}/offer", data={"price_low": "90", "price_high": "88"})
    assert "有效的价格区间" in r.text
    r = buyer.post(f"/buyer/deals/{nda}/offer", data={"price_low": "90", "price_high": "100", "stake_pct": "100",
                                                       "consideration": "cash", "financing": "own_funds"})
    assert "已提交意向报价" in r.text
    with db.session_scope(db_url) as s:
        m = s.get(Match, nda)
        assert m.offers[0].price_high == 100 and len(m.offers) == 2  # revised; the latest counts
    assert client(app, PENDING).post(f"/buyer/deals/{nda}/offer", data={"price_low": "1", "price_high": "2"}).status_code == 404
    delta = _get(db_url, Target, code_name="Project Delta")
    m2 = client(app, BUYER).post(f"/opportunities/{delta.id}/request")
    mid = _get(db_url, Match, target_id=delta.id, buyer_id=_get(db_url, Buyer, external_id="EX000").id).id
    assert "签署保密协议后" in buyer.post(f"/buyer/deals/{mid}/offer", data={"price_low": "1", "price_high": "2"}).text


def test_seller_sends_to_ticked_buyers_in_one_step(app, db_url):
    jade = _get(db_url, Target, code_name="Project Jade")
    seller = client(app, SELLER)
    page = seller.get(f"/seller/{jade.id}").text
    ids = re.findall(r'name="match_ids" value="(\d+)"', page)
    assert len(ids) >= 2
    r = seller.post(f"/seller/{jade.id}/send", data={"match_ids": ids[:1]})  # the other one is left out
    assert "已发送给 1 位买方" in r.text
    stages = dict(_matches(db_url, jade.id))
    assert stages[int(ids[0])] == "teaser_sent" and stages[int(ids[1])] == "shortlisted"
    assert "请至少勾选" in seller.post(f"/seller/{jade.id}/send", data={}).text


def test_listing_share_panel(app, db_url):
    kiln = _get(db_url, Target, code_name="Project Kiln")
    page = client(app).get(f"/zh/opportunities/{kiln.id}").text
    assert "分享此项目" in page and "<svg" in page and "复制链接" in page
    assert re.search(r"<title>窑炉项目 · Easy Deal</title>", page)  # nothing leaked into the title
    assert f"/zh/opportunities/{kiln.id}/" in page and "把企业交棒给对的人" in page
    for secret in (kiln.legal_name, kiln.short_name, kiln.owner_name, "无锡"):
        assert secret not in page
    en = client(app).get(f"/en/opportunities/{kiln.id}").text
    assert "Share this listing" in en and "For sale: Project Kiln" in en



def test_wrong_language_text_stays_off_portal_pages(app, db_url):
    data = _buyer_names(db_url) + ["示例·华东精密 并购部", "示例·王先生", "示例·长三角并购顾问事务所", "示例·李会计师",
                                   "示例·长三角会计师事务所"]  # example names are data, not interface text
    for email, url in ((SELLER, "/seller/1"), (BUYER, "/buyer")):
        en = client(app, email, lang="en-US").get(f"/en{url}").text
        en = re.sub(r"<(script|style|textarea)[^>]*>.*?</\1>", " ", en, flags=re.S)
        en = re.sub(r"<[^>]+>", " ", en)
        for name in sorted(data, key=len, reverse=True):
            en = en.replace(name, "")
        assert not re.search(r"[\u4e00-\u9fff]{2,}", en.replace("中文", "")), re.findall(r".{15}[\u4e00-\u9fff]{2,}.{15}", en)[:3]
        zh = client(app, email).get(f"/zh{url}").text
        for english in ("Full sale", "successor", "Stated interest", "Deal size fits", "rules"):
            assert english not in re.sub(r"<(script|textarea)[^>]*>.*?</\1>", " ", zh, flags=re.S), english



def test_listing_card_uses_scoped_dated_wording(app, db_url):
    delta = _get(db_url, Target, code_name="Project Delta")
    en = client(app).get(f"/en/opportunities/{delta.id}").text
    assert re.search(r"What has been checked, as of \d{4}-\d{2}-\d{2}", en) and "Checks cover only the items listed" in en
    assert ">Verified<" not in en
    zh = client(app).get(f"/zh/opportunities/{delta.id}").text
    assert re.search(r"已核查内容（截至 \d{4}-\d{2}-\d{2}）", zh)


# ---------------------------------------------------------------- listing detail, reports, code of conduct

def test_listing_shows_what_the_sale_includes(app, db_url):
    kiln = _get(db_url, Target, code_name="Project Kiln")
    en = client(app, lang="en-US").get(f"/en/opportunities/{kiln.id}").text
    for words in ("What the sale includes", "Leased premises", "Permits held by the company, kept in a share sale",
                  "Inventory included in the price", "Figures for", "Available to buyers next",
                  "Standard NDA, signed online", "Similar opportunities", "Project Delta", "Report a problem with this listing"):
        assert words in en, words
    zh = client(app).get(f"/zh/opportunities/{kiln.id}").text
    assert "交易包含什么" in zh and "租赁经营场所" in zh and "类似项目" in zh
    board = client(app, lang="en-US").get("/en/opportunities").text
    assert "What the sale includes" not in board  # the board keeps short cards


def test_deal_manager_sets_what_the_sale_includes(app, db_url):
    delta = _get(db_url, Target, code_name="Project Delta")
    client(app, DM).post(f"{I}/targets/{delta.id}/ask", data={"premises": "owned_leased", "permits": "transfer",
                                                              "inventory": "bogus", "asking_value": "70"})
    t = _get(db_url, Target, id=delta.id)
    assert (t.premises, t.permits, t.inventory) == ("owned_leased", "transfer", "")


def test_anyone_can_report_a_listing_and_the_deal_manager_sees_it(app, db_url):
    kiln = _get(db_url, Target, code_name="Project Kiln")
    c = client(app, lang="en-US")
    assert "What is the problem?" in c.get(f"/en/opportunities/{kiln.id}/report").text
    r = c.post(f"/en/opportunities/{kiln.id}/report", data={"reason": "figures", "message": ""}, follow_redirects=False)
    assert r.headers["location"].startswith(f"/en/opportunities/{kiln.id}/report")
    c.post(f"/en/opportunities/{kiln.id}/report", data={"reason": "figures", "message": "Revenue band looks too high",
                                                        "contact": "li@example.com"})
    with db.session_scope(db_url) as s:
        ev = s.scalar(select(AuditEvent).where(AuditEvent.action == "listing_report"))
        assert ev.target_id == kiln.id and ev.detail["reason"] == "figures"
    page = client(app, DM).get(f"{I}/targets/{kiln.id}").text
    assert "Revenue band looks too high" in page and "li@example.com" in page


def test_code_of_conduct_and_new_faq_questions(app):
    en = client(app, lang="en-US")
    conduct = en.get("/en/conduct").text
    assert "Code of conduct" in conduct and "personal account" in conduct and "Not allowed" in conduct
    assert 'href="/en/conduct"' in en.get("/en/").text  # footer link
    faq = en.get("/en/faq").text
    for q in ("What exactly is being sold?", "Will the owner stay on after the sale?", "How is the price usually paid?",
              "Can I contact the company directly?", "How do I avoid scams?", "Are there rules for everyone on the platform?"):
        assert q in faq, q
    zh = client(app).get("/zh/conduct").text
    assert "行为准则" in zh and "个人账户" in zh


def test_workflow_demo_uses_real_release_checks_without_mandate_changes(app, db_url, monkeypatch):
    monkeypatch.setattr(config, 'DEMO_MODE', True)
    monkeypatch.setattr(config, 'DEMO_ACCESS_KEY', 'test-workflow-gate')
    c = client(app, lang='en')
    c.post('/demo-access', data={'access_key': 'test-workflow-gate'})
    with db.session_scope(db_url) as s:
        before = len(s.scalars(select(Target)).all())
    for lang in ('en', 'zh'):
        for scenario in ('approved', 'missing-evidence', 'changed-content', 'changed-source',
                         'missing-seller', 'negative-revenue', 'loss-making'):
            r = c.get(f'/{lang}/workflow?scenario={scenario}')
            assert r.status_code == 200
            assert ('Demo version ready' if lang == 'en' else '演示版本可分发') in r.text if scenario in ('approved','loss-making') else ('Release locked' if lang == 'en' else '分发已锁定') in r.text
    with db.session_scope(db_url) as s:
        assert len(s.scalars(select(Target)).all()) == before
    assert c.get('/en/workflow?scenario=unknown').status_code == 400
    monkeypatch.setattr(config, 'DEMO_MODE', False)
    assert c.get('/en/workflow').status_code == 404


def test_csrf_blocks_mutations_without_token_and_accepts_rendered_form(app):
    c = TestClient(app)
    c.post('/login', data={'email': DM, 'password': DEMO_PASSWORD})
    assert c.post('/logout').status_code == 403
    page = c.get('/internal').text
    token = re.search(r'name="csrf_token" value="([a-f0-9]+)"', page).group(1)
    assert c.post('/logout', data={'csrf_token': token}, headers={'Origin': 'https://attacker.invalid'}).status_code == 403
    assert c.post('/logout', data={'csrf_token': token}).status_code == 200


def test_evidence_review_is_private_and_fee_examples_are_clear(app, db_url):
    from mamatch.models import Teaser
    tz = _get(db_url, Teaser, target_id=_get(db_url, Target, code_name='Project Jade').id)
    url = f'/internal/review/teaser/{tz.id}'
    assert client(app, BUYER).get(url).status_code == 403
    assert client(app, SELLER).get(url).status_code == 403
    assert client(app, DM).get(url).status_code == 200
    page = client(app, lang='en').get('/en/fees').text
    assert '15%' in page and '240,000' in page and '740,000' in page
    assert 'No success fee without closing' in page
    assert '不成交不收费' not in client(app).get('/zh/sell').text


def test_deferred_connection_checklist_is_internal_only(app):
    assert client(app, BUYER).get('/internal/connections').status_code == 403
    assert client(app, SELLER).get('/internal/connections').status_code == 403
    public = client(app).get('/internal/connections', follow_redirects=False)
    assert public.status_code == 303
    for lang in ('zh', 'en'):
        page = client(app, DM).get(f'/{lang}/internal/connections')
        assert page.status_code == 200
        assert 'Docutone' in page.text and ('Deferred' if lang == 'en' else '已推迟') in page.text


def test_handoff_scenarios_are_bilingual_isolated_and_demo_only(app, db_url, monkeypatch):
    from mamatch.models import DealHandoff
    from sqlalchemy import func
    monkeypatch.setattr(config, 'DEMO_MODE', True)
    monkeypatch.setattr(config, 'DEMO_ACCESS_KEY', 'handoff-test-passcode')
    c = client(app)
    c.post('/demo-access', data={'access_key':'handoff-test-passcode'})
    with db.session_scope(db_url) as s:
        before = (s.scalar(select(func.count(DealHandoff.id))), s.scalar(select(func.count(Target.id))))
    for lang in ('zh','en'):
        for scenario in ('awaiting-signature','missing-review','awaiting-seller','pending-provisioning',
                         'active','expired','revoked','changed-parties','cancelled'):
            r = c.get(f'/{lang}/handoff?scenario={scenario}')
            assert r.status_code == 200, (lang,scenario)
            if scenario == 'active':
                assert ('Demo access active' if lang=='en' else '演示访问有效') in r.text
            elif scenario == 'expired':
                assert ('Access expired' if lang=='en' else '访问已到期') in r.text
            elif scenario == 'revoked':
                assert ('Access revoked' if lang=='en' else '访问已撤销') in r.text
    with db.session_scope(db_url) as s:
        assert before == (s.scalar(select(func.count(DealHandoff.id))), s.scalar(select(func.count(Target.id))))
    assert c.get('/en/handoff?scenario=unknown').status_code == 400
    monkeypatch.setattr(config, 'DEMO_MODE', False)
    assert c.get('/en/handoff').status_code == 404


def test_handoff_roles_and_owner_approval_cannot_be_bypassed(app, db_url):
    from mamatch import handoff
    from mamatch.models import DealHandoff
    jade = _get(db_url, Target, code_name='Project Jade')
    mid = next(mid for mid,st in _matches(db_url,jade.id) if st=='nda_signed')
    url = f'/internal/handoffs/{mid}'
    assert client(app, BUYER).get(url).status_code == 403
    assert client(app, SELLER).post(url+'/provision').status_code == 403
    manager = client(app, DM)
    assert manager.get(url).status_code == 200
    manager.post(url+'/request-access',data={'days':7})
    manager.post(url+'/provision')
    assert _get(db_url,DealHandoff,match_id=mid).vdr_state == 'awaiting_seller'
    client(app,SELLER).post(f'/seller/{jade.id}/matches/{mid}/grant')
    assert _get(db_url,DealHandoff,match_id=mid).vdr_state == 'pending_provisioning'
    manager.post(url+'/provision')
    assert _get(db_url,DealHandoff,match_id=mid).vdr_state == 'active'
    manager.post(url+'/expire')
    with db.session_scope(db_url) as s:
        assert not handoff.access_active(handoff.get(s.get(Match,mid)))
    client(app,SELLER).post(f'/seller/{jade.id}/matches/{mid}/revoke')
    assert _get(db_url,DealHandoff,match_id=mid).vdr_state == 'revoked'


def test_readiness_is_private_monolingual_and_read_only(app,db_url):
    from html.parser import HTMLParser
    from mamatch.models import HandoffEvent,DealHandoff
    def counts():
        with db.session_scope(db_url) as s:
            return [len(s.scalars(select(model)).all()) for model in (Target,Match,DealHandoff,HandoffEvent,AuditEvent)]
    assert client(app).get('/en/internal/readiness',follow_redirects=False).status_code==303
    for email in (SELLER,BUYER,ADVISER):
        assert client(app,email).get('/en/internal/readiness').status_code==403
    c=client(app,DM);before=counts()
    class Text(HTMLParser):
        def __init__(self):super().__init__();self.skip=0;self.parts=[];self.actions=[]
        def handle_starttag(self,t,a):
            if t=='form':self.actions.append(dict(a).get('action'))
            if t in ('script','style'):self.skip+=1
        def handle_endtag(self,t):
            if t in ('script','style'):self.skip-=1
        def handle_data(self,d):
            if not self.skip:self.parts.append(d)
    for lang in ('en','zh'):
        page=c.get(f'/{lang}/internal/readiness');assert page.status_code==200
        p=Text();p.feed(page.text);text=' '.join(p.parts).replace('Easy Deal','')
        assert not re.search(r'[\u4e00-\u9fff]' if lang=='en' else r'[A-Za-z]',text)
        assert f'/{lang}/internal/targets/' in page.text
        assert p.actions==[f'/{lang}/logout']
    assert c.post('/en/internal/readiness').status_code==405
    assert counts()==before


def test_quarantine_blocks_all_file_paths_and_scan_is_manager_only(app, db_url):
    from mamatch import upload_security
    jade = _get(db_url, Target, code_name='Project Jade')
    dm, seller = client(app, DM), client(app, SELLER)
    seller.post(f'/seller/{jade.id}/documents', data={'kind': 'financials'},
                files={'file': ('test.txt', b'Fictional evidence', 'text/plain')})
    doc = _get(db_url, Document, filename='test.txt')
    assert dm.get(f'{I}/documents/{doc.id}').status_code == 423
    dm.post(f'{I}/documents/{doc.id}/extract')
    dm.post(f'{I}/documents/{doc.id}/data-room')
    assert not _get(db_url, Document, id=doc.id).in_data_room
    assert seller.post(f'{I}/documents/{doc.id}/scan').status_code == 403
    assert client(app, BUYER).get(f'{I}/upload-security').status_code == 403
    assert client(app).get(f'{I}/upload-security', follow_redirects=False).status_code == 303
    dm.post(f'{I}/documents/{doc.id}/scan')
    assert dm.get(f'{I}/documents/{doc.id}').status_code == 200
    assert _get(db_url, Document, id=doc.id).security_status == 'clean'
    for lang, heading, absent in [('zh', '文件安全检查', 'Handling rules'), ('en', 'Upload security', '处理规则')]:
        page = dm.get(f'/{lang}{I}/upload-security')
        assert heading in page.text and absent not in page.text
    # File replacement invalidates the scan even if the database flag still says clean.
    from pathlib import Path
    Path(doc.stored_path).write_bytes(b'Changed')
    assert dm.get(f'{I}/documents/{doc.id}').status_code == 423


def test_revoke_sessions_requires_csrf_and_only_revokes_own_sessions(app):
    first, second, other = client(app, DM), client(app, DM), client(app, BUYER)
    assert first.get('/en/account/sessions').status_code == 200
    raw = TestClient(app)
    raw.cookies.update(first.cookies)
    assert raw.post('/account/sessions/revoke').status_code == 403
    assert second.get('/internal/readiness').status_code == 200
    first.post('/account/sessions/revoke')
    assert second.get('/internal/readiness', follow_redirects=False).status_code == 303
    assert other.get('/buyer').status_code == 200


def test_request_size_limit_checks_declared_and_chunked_body(app, monkeypatch):
    from mamatch.web.security import BodyLimit
    monkeypatch.setattr(BodyLimit, 'MAX_BODY', 100)
    c = TestClient(app)
    assert c.post('/en/login', content=b'x' * 101).status_code == 413
    def chunks():
        yield b'a' * 60
        yield b'b' * 60
    assert c.post('/zh/login', content=chunks()).status_code == 413


@pytest.mark.parametrize('route', ['/internal/dashboard','/internal/advisers','/internal/buyers','/internal',
                                 '/internal/pipeline','/internal/targets/new','/internal/audit'])
def test_internal_editions_localise_interface_copy(app, route):
    from html.parser import HTMLParser
    class Visible(HTMLParser):
        def __init__(self):super().__init__();self.skip=0;self.parts=[]
        def handle_starttag(self,tag,attrs):
            if tag in ('script','style'):self.skip+=1
        def handle_endtag(self,tag):
            if tag in ('script','style'):self.skip-=1
        def handle_data(self,data):
            if not self.skip:self.parts.append(data)
    c=client(app,DM)
    for lang in ('en','zh'):
        r=c.get('/'+lang+route);assert r.status_code==200
        p=Visible();p.feed(r.text);text=' '.join(p.parts)
        if lang=='en':assert not re.search('[一-鿿]',text),text
        else:
            # Registry, licence and contact identifiers are immutable data, not English UI copy.
            text=re.sub(r'[\w.+-]+@[\w.-]+','',text).replace('Easy Deal','')
            text=re.sub(r'\b(?:EX-CPA-[\d]+|[0-9]{8}MA[0-9]+)\b','',text)
            assert not re.search('[A-Za-z]',text),text
        assert '/zh/en/' not in r.text and '/en/zh/' not in r.text


def test_internal_documents_only_show_selected_edition(app):
    c=client(app,DM)
    for lang, own,other in [('en','English version','中文版本'),('zh','中文版本','English version')]:
        page=c.get('/'+lang+'/internal/targets/1')
        assert own in page.text and other not in page.text
        assert '/en/en/' not in page.text and '/zh/zh/' not in page.text


def test_language_display_does_not_rewrite_mandate_records(app,db_url):
    def snapshot():
        with db.session_scope(db_url) as s:
            t=s.get(Target,1)
            return (t.code_name,t.legal_name,t.description,[(x.id,x.body,x.version) for x in t.teasers])
    before=snapshot()
    c=client(app,DM)
    assert c.get('/en/internal/targets/1').status_code==200
    assert c.get('/zh/internal/targets/1').status_code==200
    assert snapshot()==before


def test_english_region_label_preserves_submitted_value(app):
    page=client(app,DM).get('/en/internal/targets/new').text
    assert '<option value="浙江">Zhejiang</option>' in page


def test_legacy_demo_pipeline_note_localises_without_rewriting():
    from mamatch.internal_display import record
    original='NDA v1-2026-10 accepted online'
    assert record(original,'zh')=='演示：已在线确认保密协议，版本1-2026-10'
    assert record(original,'en')==original
