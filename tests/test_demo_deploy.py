import time

import pytest
from fastapi.testclient import TestClient

from mamatch import config
from mamatch.seed import seed
from mamatch.web.demo import safe_next, valid_cookie


PASSCODE = "demo-test-passcode"


@pytest.fixture
def demo_app(db_url, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATABASE_URL", db_url)
    monkeypatch.setattr(config, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr(config, "DEMO_ACCESS_KEY", PASSCODE)
    monkeypatch.setattr(config, "DEMO_ACCESS_HOURS", 12)
    monkeypatch.setattr(config, "SEED_DEMO", False)
    monkeypatch.setattr(config, "SECURE_COOKIES", False)
    from mamatch import db

    with db.session_scope(db_url) as s:
        seed(s)
    from mamatch.web.app import app

    return app


def test_health_and_static_are_available_but_noindexed(demo_app):
    c = TestClient(demo_app)
    assert c.get("/health/live").json() == {"status": "ok"}
    assert c.get("/health/ready").json() == {"status": "ready"}
    css = c.get("/static/style.css")
    assert css.status_code == 200
    assert css.headers["x-robots-tag"] == "noindex, nofollow, noarchive"


def test_demo_gate_wrong_and_correct_passcode(demo_app):
    c = TestClient(demo_app, follow_redirects=False)
    gated = c.get("/login?next=/dashboard")
    assert gated.status_code == 303
    assert gated.headers["location"] == "/demo-access?next=%2Flogin%3Fnext%3D%2Fdashboard"
    wrong = c.post("/demo-access", data={"access_key": "wrong", "next": "/opportunities"})
    assert wrong.status_code == 200 and "Incorrect demo passcode" in wrong.text
    assert "mm_demo_access" not in wrong.cookies
    entered = c.post("/demo-access", data={"access_key": PASSCODE, "next": "/opportunities"})
    assert entered.status_code == 303 and entered.headers["location"] == "/opportunities"
    assert entered.headers["cache-control"] == "no-store"
    page = c.get("/opportunities")
    assert page.status_code == 200 and "Project Delta" in page.text
    assert "all data is fictional" in page.text
    assert page.headers["x-robots-tag"] == "noindex, nofollow, noarchive"


@pytest.mark.parametrize("typed", [f" {PASSCODE}", f"{PASSCODE} ", f"{PASSCODE}\n", f"\t{PASSCODE}\r\n"])
def test_demo_gate_ignores_surrounding_whitespace(demo_app, typed):
    c = TestClient(demo_app, follow_redirects=False)
    entered = c.post("/demo-access", data={"access_key": typed, "next": "/opportunities"})
    assert entered.status_code == 303 and entered.headers["location"] == "/opportunities"
    assert c.get("/opportunities").status_code == 200


def test_demo_gate_still_rejects_inner_or_partial_passcode(demo_app):
    c = TestClient(demo_app, follow_redirects=False)
    for typed in ["demo-test passcode", PASSCODE[:-1], "   "]:
        wrong = c.post("/demo-access", data={"access_key": typed})
        assert wrong.status_code == 200 and "Incorrect demo passcode" in wrong.text


def test_main_pages_and_forms_need_passcode_and_root_starts_at_introduction(demo_app):
    c = TestClient(demo_app, follow_redirects=False)
    for lang in ("zh", "en"):
        root = c.get(f"/{lang}/")
        assert root.status_code == 302 and root.headers["location"] == f"/{lang}/introduction"
    for path in ["/opportunities", "/opportunities?sector=machinery", "/sell", "/fees", "/zh/opportunities"]:
        page = c.get(path)
        assert page.status_code == 303 and "/demo-access?next=" in page.headers["location"], path
        assert page.headers["x-robots-tag"] == "noindex, nofollow, noarchive"
    sent = c.post("/sell", data={"company": "示例公司", "name": "Test", "phone": "13800000000"})
    assert sent.status_code == 303 and "/demo-access?next=" in sent.headers["location"]
    assert "mm_demo_access" not in c.cookies
    c.post("/demo-access", data={"access_key": PASSCODE})
    for path in ["/zh/", "/en/", "/opportunities", "/sell", "/fees"]:
        assert c.get(path).status_code == 200, path
    assert c.get("/zh/demo-access?next=/zh/fees").headers["location"] == "/zh/fees"  # code already entered


@pytest.mark.parametrize("method,path", [
    ("GET", "/login"), ("POST", "/login"), ("GET", "/register"), ("POST", "/register"),
    ("GET", "/register/adviser"), ("GET", "/invite/abc"), ("POST", "/invite/abc"),
    ("POST", "/targets/1/documents"), ("POST", "/buyer/thesis"), ("POST", "/logout"),
    ("POST", "/opportunities/1/request"), ("GET", "/zh/login"),
])
def test_account_routes_and_other_forms_still_need_passcode(demo_app, method, path):
    c = TestClient(demo_app, follow_redirects=False)
    r = c.request(method, path, data={"email": "dm@demo.mamatch.test", "password": "x"})
    assert r.status_code == 303 and "/demo-access?next=" in r.headers["location"]


def test_demo_gate_preserves_language_and_blocks_open_redirect(demo_app):
    c = TestClient(demo_app, follow_redirects=False)
    gated = c.get("/zh/login")
    assert gated.headers["location"].startswith("/zh/demo-access?next=")
    entered = c.post("/zh/demo-access", data={"access_key": PASSCODE, "next": "//evil.example"})
    assert entered.status_code == 303 and entered.headers["location"] == "/zh/"


def test_demo_cookie_signature_and_expiry(demo_app, monkeypatch):
    assert not valid_cookie("not-a-cookie")
    expired = str(int(time.time()) - 10)
    from mamatch.web.demo import _signature

    assert not valid_cookie(f"{expired}.{_signature(expired)}")
    assert safe_next("/zh/opportunities") == "/zh/opportunities"
    assert safe_next("https://evil.example") == "/"
    assert safe_next("//evil.example") == "/"


def test_demo_seed_cannot_be_enabled_for_normal_mode(monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", False)
    monkeypatch.setattr(config, "SEED_DEMO", True)
    with pytest.raises(RuntimeError, match="requires MAMATCH_DEMO_MODE"):
        config.validate_runtime()


def test_demo_mode_requires_a_real_passcode(monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr(config, "DEMO_ACCESS_KEY", "short")
    with pytest.raises(RuntimeError, match="at least 12"):
        config.validate_runtime()


def test_short_demo_code_uses_separate_signing_key_and_limits_attempts(demo_app, monkeypatch):
    monkeypatch.setattr("mamatch.web.demo.monotonic", lambda: 1000.0)
    monkeypatch.setattr(config, "DEMO_ACCESS_KEY", "AB7C5X9D")
    monkeypatch.setattr(config, "DEMO_COOKIE_KEY", "")
    with pytest.raises(RuntimeError, match="MAMATCH_DEMO_COOKIE_KEY"):
        config.validate_runtime()
    monkeypatch.setattr(config, "DEMO_COOKIE_KEY", "independent-test-key-" * 3)
    config.validate_runtime()
    c = TestClient(demo_app, follow_redirects=False)
    accepted = c.post("/en/demo-access", data={"access_key": config.DEMO_ACCESS_KEY, "next": "/login"})
    assert accepted.status_code == 303
    assert c.get("/en/login").status_code == 200
    assert valid_cookie(c.cookies.get("mm_demo_access"))
    monkeypatch.setattr(config, "DEMO_ACCESS_KEY", "K4QU7H9D")
    assert not valid_cookie(c.cookies.get("mm_demo_access"))
    c.cookies.clear()
    for _ in range(7):
        assert c.post("/en/demo-access", data={"access_key": "invalid"}).status_code == 200
    blocked = c.post("/en/demo-access", data={"access_key": "invalid"})
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "60"


def test_standalone_kimi_teaser_and_assets_need_passcode_in_demo_mode(demo_app, monkeypatch):
    c = TestClient(demo_app, follow_redirects=False)
    protected = ['/teaser-demo/', '/teaser-demo/assets/app.js', '/teaser-demo/assets/styles.css',
                 '/teaser-demo/assets/favicon.svg', '/teaser-demo/data/teaser.json']
    for path in protected:
        assert c.get(path).status_code == 303, path
    c.post('/demo-access', data={'access_key': PASSCODE})
    page = c.get('/teaser-demo/')
    assert page.status_code == 200
    assert 'Project Willow' in page.text
    assert 'Example teaser' in page.text and 'Kimi' not in page.text
    assert 'id="teaser-content"' in page.text and 'id="print-button"' in page.text
    assert 'Fictional example' in page.text and 'Ready for demo' not in page.text
    for path in protected:
        r = c.get(path)
        assert r.status_code == 200, path
        assert r.headers['x-robots-tag'] == 'noindex, nofollow, noarchive'
    assert c.get('/teaser-demo/data/teaser.json').json()['project_code'] == 'Project Willow'
    assert c.get('/teaser-demo/unknown.txt').status_code == 404
    assert c.get('/teaser-demo/assets/%2e%2e/%2e%2e/config.py').status_code == 404
    for lang in ('zh', 'en'):  # homepage after the passcode
        home = c.get(f'/{lang}/').text
        assert home.count(f'href="/{lang}/teaser-demo/"') >= 2  # menu and prominent homepage action
        assert c.get(f'/{lang}/teaser-demo/').status_code == 200
    monkeypatch.setattr(config, 'DEMO_MODE', False)
    for path in protected:
        assert c.get(path).status_code == 404
    assert 'href="/en/teaser-demo/"' not in c.get('/en/').text


def test_document_demos_are_bilingual_and_do_not_create_deals(demo_app, monkeypatch):
    from mamatch.db import get_engine
    from sqlalchemy import text
    def counts():
        with get_engine().connect() as conn:
            return [conn.execute(text('SELECT count(*) FROM ' + table)).scalar()
                    for table in ('targets', 'matches', 'deal_handoffs', 'handoff_events')]
    before = counts()
    c = TestClient(demo_app, follow_redirects=False)
    assert c.get('/en/document-demos/info-memo').status_code == 303  # behind the passcode
    c.post('/demo-access', data={'access_key': PASSCODE})
    for lang in ('en', 'zh'):
        hub = c.get(f'/{lang}/document-demos')
        assert hub.status_code == 200
        for kind, states in {'info-memo': ('draft','review','buyer'), 'nda': ('draft','sent','complete'), 'loi': ('draft','review','revised')}.items():
            assert f'/{lang}/document-demos/{kind}' in hub.text
            for state in states:
                r = c.get(f'/{lang}/document-demos/{kind}?state={state}')
                assert r.status_code == 200
                assert 'noindex' in r.headers['x-robots-tag']
                assert 'document-preview' in r.text and 'document-download' in r.text
                assert ('UNSIGNED' if lang == 'en' else '未签署') in r.text
            assert c.post(f'/{lang}/document-demos/{kind}').status_code == 405
        assert c.get(f'/{lang}/document-demos/nda?state=wrong').status_code == 400
    assert counts() == before
    assert c.get('/document-demos/unknown').status_code == 404
    monkeypatch.setattr(config, 'DEMO_MODE', False)
    for path in ('/document-demos', '/document-demos/nda', '/document-demos/loi', '/document-demos/info-memo'):
        assert c.get(path).status_code == 404


def test_public_and_document_editions_do_not_mix_language(demo_app):
    import re
    from html.parser import HTMLParser

    class VisibleText(HTMLParser):
        def __init__(self):
            super().__init__()
            self.skip = 0
            self.parts = []
        def handle_starttag(self, tag, attrs):
            if tag in ('script', 'style', 'code'):
                self.skip += 1
        def handle_endtag(self, tag):
            if tag in ('script', 'style', 'code'):
                self.skip -= 1
        def handle_data(self, data):
            if not self.skip:
                self.parts.append(data)

    c = TestClient(demo_app)
    c.post('/demo-access', data={'access_key': PASSCODE})
    paths = ['/', '/sell', '/buy', '/fees', '/security', '/conduct', '/faq',
             '/opportunities', '/workflow', '/handoff', '/login', '/register', '/register/adviser', '/demo-access', '/document-demos']
    from mamatch.db import session_scope
    from mamatch.models import Target
    from sqlalchemy import select
    with session_scope() as session:
        listed = session.scalar(select(Target).where(Target.code_name == 'Project Kiln'))
        paths += [f'/opportunities/{listed.id}', f'/opportunities/{listed.id}/report']
    paths += [f'/document-demos/{kind}?state={state}' for kind, states in
              {'info-memo': ('draft','review','buyer'), 'nda': ('draft','sent','complete'),
               'loi': ('draft','review','revised')}.items() for state in states]
    for lang in ('en', 'zh'):
        for path in paths + ['/teaser-demo/']:
            r = c.get(f'/{lang}{path}')
            assert r.status_code == 200
            parser = VisibleText(); parser.feed(r.text)
            text = re.sub(r'https?://\S+', '', ' '.join(parser.parts))
            text = text.replace('Easy Deal', '')  # the company name is shown as is in both editions
            forbidden = r'[\u4e00-\u9fff]' if lang == 'en' else r'[A-Za-z]'
            assert not re.search(forbidden, text), (lang, path, re.findall(r'.{0,20}' + forbidden + r'.{0,20}', text))
    page = c.get('/zh/document-demos/loi').text
    for term in ('标的公司', '股权转让对价', '先决条件', '尽职调查', '法律约束力'):
        assert term in page
    assert '息税折旧及摊销前利润' in c.get('/zh/document-demos/info-memo').text
    assert c.get('/zh/teaser-demo/?state=preview').status_code == 200
    assert c.get('/zh/teaser-demo/?state=unknown').status_code == 400


def test_chinese_teaser_uses_the_same_shell_controls_and_styles_as_english(demo_app):
    from html.parser import HTMLParser
    class Structure(HTMLParser):
        def __init__(self): super().__init__(); self.items = []
        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            self.items.append((tag, attrs.get('class'), attrs.get('id'), attrs.get('role')))
    c = TestClient(demo_app)
    c.post('/demo-access', data={'access_key': PASSCODE})
    pages = [c.get(f'/{lang}/teaser-demo/') for lang in ('en', 'zh')]
    structures = []
    for page in pages:
        assert page.status_code == 200
        parser = Structure(); parser.feed(page.text); structures.append(parser.items)
        assert 'assets/styles.css?v=clean-20261130' in page.text
        for control in ('copy-button', 'print-button', 'teaser-content'):
            assert f'id="{control}"' in page.text
    assert structures[0] == structures[1]
    assert 'href="/en/teaser-demo/"' in pages[1].text
    assert 'href="/zh/document-demos"' in pages[1].text
    data = [c.get(f'/{lang}/teaser-demo/data/teaser.json').json() for lang in ('en','zh')]
    for key in ('revenue_min','revenue_max','profit_min','profit_max','employee_count_min','site_count_max'):
        assert data[0][key] == data[1][key]
    assert data[1]['project_code'] == '柳树项目'


def test_document_editions_share_structure_styles_and_controls_in_every_stage(demo_app):
    from html.parser import HTMLParser
    class Structure(HTMLParser):
        def __init__(self): super().__init__(); self.items=[]
        def handle_starttag(self, tag, attrs):
            a=dict(attrs)
            # Only the language selector's current-edition marker should differ.
            if a.get('hreflang'):
                a.pop('class', None)
            self.items.append((tag,a.get('class'),a.get('id'),a.get('role')))
    c=TestClient(demo_app);c.post('/demo-access',data={'access_key':PASSCODE})
    for kind, states in {'info-memo':('draft','review','buyer'),'nda':('draft','sent','complete'),'loi':('draft','review','revised')}.items():
        for state in states:
            structures=[]
            for lang in ('en','zh'):
                page=c.get(f'/{lang}/document-demos/{kind}?state={state}')
                assert page.status_code==200
                assert '/static/palette.css?v=navy-20261031' in page.text
                assert '/static/document-demos.css?v=layout-parity-20261031' in page.text
                assert 'id="document-download"' in page.text and 'id="document-print"' in page.text
                parser=Structure();parser.feed(page.text);structures.append(parser.items)
            assert structures[0]==structures[1],(kind,state)
    css=c.get('/static/document-demos.css')
    assert css.status_code==200 and '@media print' in css.text and 'var(--navy)' in css.text


def test_main_public_editions_share_layout_and_institutional_styles(demo_app):
    from html.parser import HTMLParser
    class Structure(HTMLParser):
        def __init__(self): super().__init__(); self.items=[]
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if a.get('hreflang'): a.pop('class',None)
            self.items.append((tag,a.get('class'),a.get('id'),a.get('role')))
    c=TestClient(demo_app);c.post('/demo-access',data={'access_key':PASSCODE})
    paths=['/','/opportunities','/sell','/buy','/fees','/security','/faq','/conduct',
           '/login','/register','/register/adviser','/document-demos']
    for path in paths:
        structures=[]
        for lang in ('en','zh'):
            r=c.get(f'/{lang}{path}');assert r.status_code==200
            assert '/static/palette.css?v=navy-20261031' in r.text
            parser=Structure();parser.feed(r.text);structures.append(parser.items)
        assert structures[0]==structures[1],path
    zh=c.get('/zh/').text
    assert '中小企业股权转让与并购服务' in zh and '项目负责人' in zh
    assert '当前演示未启用人工智能模型调用' in zh
    palette=c.get('/static/palette.css').text
    assert '--house-navy: #0b2545' in palette and '--house-paper: #ffffff' in palette


def test_scanner_setup_enables_only_needed_version_command():
    from pathlib import Path
    script = (Path(__file__).parents[1] / 'deploy/lighthouse/setup-scanner-mfa.sh').read_text()
    assert "'EnableVersionCommand':'true'" in script
    assert "'EnableShutdownCommand':'false'" in script
    assert "'EnableReloadCommand':'false'" in script
    assert "'LocalSocketMode':'660'" in script
    assert "Environment=TZ=UTC" in script


@pytest.mark.parametrize("lang,headline,home", [
    ("zh", "从门店转让到中型企业并购", "在售企业"),
    ("en", "From a single shop to a mid-sized company", "Businesses for sale"),
])
def test_introduction_and_brochure_lead_into_the_main_site(demo_app, lang, headline, home):
    c = TestClient(demo_app, follow_redirects=False)
    root = c.get(f"/{lang}/")
    assert root.status_code == 302 and root.headers["location"] == f"/{lang}/introduction"
    for path in ("/introduction", "/services"):
        page = c.get(f"/{lang}{path}")
        assert page.status_code == 200 and "x-robots-tag" not in page.headers
        assert "/internal/" not in page.text and 'type="password"' not in page.text
        assert f'href="/{lang}/introduction"' in page.text  # brand link
        assert f'href="/{lang}/demo-access?next=/"' in page.text  # enter the site with the code
        for target in ("/opportunities", "/sell", "/buy", "/fees"):
            assert f'href="/{lang}{target}"' in page.text, (path, target)
            assert c.get(f"/{lang}{target}").headers["location"].startswith(f"/{lang}/demo-access?next=")
        assert "/preview" not in page.text
    introduction = c.get(f"/{lang}/introduction")
    assert headline in introduction.text and f'/{lang}/services' in introduction.text
    brochure = c.get(f"/{lang}/services")
    assert ("两份报价" if lang == "zh" else "Do the two offers") in brochure.text
    assert "/static/easydeal-businesses.jpg" in brochure.text
    assert c.get(f"/{lang}/preview").status_code == 303  # unknown pages ask for the code too
    assert not c.cookies
    for path in ("/internal", "/login"):
        r = c.get(f"/{lang}{path}")
        assert r.status_code == 303 and "/demo-access" in r.headers["location"]
    entered = c.post(f"/{lang}/demo-access", data={"access_key": PASSCODE, "next": "/"})
    assert entered.headers["location"] == f"/{lang}/"
    assert home in c.get(f"/{lang}/").text  # with the code, / is the homepage


def test_public_marketing_crawl_files(demo_app, monkeypatch):
    from xml.etree import ElementTree

    monkeypatch.setattr(config, "PUBLIC_BASE_URL", "https://easydeal.com.cn")
    client = TestClient(demo_app, follow_redirects=False)
    robots = client.get("/robots.txt")
    sitemap = client.get("/sitemap.xml")
    assert robots.status_code == sitemap.status_code == 200
    assert "text/plain" in robots.headers["content-type"]
    assert "application/xml" in sitemap.headers["content-type"]
    assert "Sitemap: https://easydeal.com.cn/sitemap.xml" in robots.text
    assert "Disallow: /" in robots.text
    assert "Allow: /$" in robots.text
    assert client.get("/").status_code == 302
    expected ={f"https://easydeal.com.cn/{lang}/{page}"
                for lang in ("zh", "en") for page in ("introduction", "services")}
    locations = ElementTree.fromstring(sitemap.content).findall(".//{*}loc")
    assert {loc.text for loc in locations} == expected
    for url in expected:
        path = url.removeprefix("https://easydeal.com.cn")
        assert f"Allow: {path}$" in robots.text
        page = client.get(path)
        assert page.status_code == 200 and "x-robots-tag" not in page.headers
    assert client.get("/zh/login").status_code == 303  # account pages stay behind the passcode


@pytest.mark.parametrize("email,home", [
    ("dm@demo.mamatch.test", "/internal"),
    ("seller.jade@demo.mamatch.test", "/seller"),
    ("buyer.huadong@demo.mamatch.test", "/buyer"),
    ("adviser@demo.mamatch.test", "/adviser"),
])
def test_access_code_then_one_click_role(demo_app, email, home):
    c = TestClient(demo_app, follow_redirects=False)
    # Without the access code, neither the chooser nor the one-click sign-in is reachable.
    assert "/demo-access" in c.get("/en/login").headers["location"]
    blocked = c.post("/en/demo-role", data={"email": email})
    assert blocked.status_code == 303 and "/demo-access" in blocked.headers["location"]
    entered = c.post("/en/demo-access", data={"access_key": PASSCODE, "next": "/login"})
    assert entered.status_code == 303
    chooser = c.get("/en/login")
    assert chooser.status_code == 200 and "Choose a role to try" in chooser.text
    assert 'type="password"' not in chooser.text and 'href="/en/login?email=1"' not in chooser.text
    signed_in = c.post("/en/demo-role", data={"email": email})
    assert signed_in.status_code == 303 and signed_in.headers["location"].endswith(home)
    page = c.get(signed_in.headers["location"], follow_redirects=True)
    assert page.status_code == 200 and "Switch role" in page.text
    # Switching: back to the chooser and in as someone else.
    other = "dm@demo.mamatch.test" if email != "dm@demo.mamatch.test" else "seller.jade@demo.mamatch.test"
    import re
    chooser = c.get("/en/login").text  # signed in: the form carries a CSRF token, as in a browser
    token = re.search(r'name="csrf_token" value="([a-f0-9]+)"', chooser).group(1)
    switched = c.post("/en/demo-role", data={"email": other, "csrf_token": token})
    assert switched.status_code == 303 and "/demo-access" not in switched.headers["location"]


def test_demo_role_only_for_listed_demo_accounts(demo_app, monkeypatch):
    c = TestClient(demo_app, follow_redirects=False)
    c.post("/en/demo-access", data={"access_key": PASSCODE})
    for email in ("buyer.pending@demo.mamatch.test", "someone@example.com", ""):
        assert c.post("/en/demo-role", data={"email": email}).status_code == 404
    email_form = c.get("/en/login?email=1")
    assert email_form.status_code == 200 and 'type="password"' not in email_form.text
    assert 'Choose a role to try' in email_form.text
    monkeypatch.setattr(config, "DEMO_MODE", False)
    assert c.post("/en/demo-role", data={"email": "dm@demo.mamatch.test"}).status_code == 404
    assert 'type="password"' in c.get("/en/login").text
