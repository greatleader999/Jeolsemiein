"""Backend unit and FastAPI integration tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

TEST_DB_FILE = BACKEND_ROOT / "test_jeolsemiein.db"
os.environ["JEOLSEMIEIN_TEST_DB_URL"] = f"sqlite:///{TEST_DB_FILE.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.services.payroll_service import simulate_year_end_bonus  # noqa: E402
from app.services.tax_service import (  # noqa: E402
    calc_entertainment_limit,
    calc_vehicle_limit,
    calculate_income_or_corp_tax,
    calculate_vat_estimate,
)


@pytest.fixture(scope="module", autouse=True)
def cleanup_test_db():
    if TEST_DB_FILE.exists():
        TEST_DB_FILE.unlink()
    yield
    import gc
    from app.database import get_engine

    get_engine().dispose()
    gc.collect()
    if TEST_DB_FILE.exists():
        try:
            TEST_DB_FILE.unlink()
        except PermissionError:
            pass


def test_deterministic_tax_and_caps():
    corp = calculate_income_or_corp_tax(250_000_000, entity_type="CORP", is_sme=True, tax_year=2026)
    # 2026.1.1 이후 개시 사업연도: 2억 * 10% + 5천만 * 20% = 2,000만 + 1,000만 = 3,000만; 지방세 300만 -> 3,300만
    assert corp["national"] == 30_000_000
    assert corp["local"] == 3_000_000
    assert corp["total"] == 33_000_000
    # 2025 사업연도까지는 9%/19%
    corp25 = calculate_income_or_corp_tax(250_000_000, entity_type="CORP", is_sme=True, tax_year=2025)
    assert corp25["national"] == 27_500_000

    indiv = calculate_income_or_corp_tax(100_000_000, entity_type="INDIVIDUAL", is_sme=True)
    # 100M * 0.35 - 15.44M = 19.56M
    assert indiv["taxLabel"] == "종합소득세"
    assert indiv["national"] == 19_560_000

    ent_sme = calc_entertainment_limit(1_500_000_000, is_sme=True, months_count=12)
    assert ent_sme["annualLimit"] == 36_000_000 + 4_500_000

    car = calc_vehicle_limit(vehicle_count=2, log_written=False, months_count=12)
    assert car["annualLimit"] == 30_000_000


def test_sme_minimum_tax_floor_and_vat_rules():
    # 중소기업 최저한세 7%: 과세표준 2억 산출세액 2,000만(2026년 10%), 최저한세 1,400만 -> 일반 공제 최대 600만 제한
    res_gen = calculate_income_or_corp_tax(200_000_000, entity_type="CORP", is_sme=True, general_credits=10_000_000, tax_year=2026)
    assert res_gen["calculatedNational"] == 20_000_000
    assert res_gen["minTaxFloor"] == 14_000_000
    assert res_gen["national"] == 14_000_000
    # 법인지방소득세는 세액공제 전 산출세액(과세표준 × 지방세율) 기준
    assert res_gen["local"] == 2_000_000

    # R&D 등 최저한세 적용 제외 세액공제(exempt_credits)는 1,400만 하한 아래로도 추가 공제 가능
    res_ex = calculate_income_or_corp_tax(200_000_000, entity_type="CORP", is_sme=True, exempt_credits=10_000_000, tax_year=2026)
    assert res_ex["national"] == 10_000_000

    # 개인 일반과세자(연 10억 이하) 신용카드·현금영수증 매출발행 세액공제 1.3% (연 1,000만 한도)
    vat_indiv = calculate_vat_estimate(
        {"monthsCount": 12, "revenue": 100_000_000, "vatOut": 10_000_000, "vatIn": 2_000_000, "cardSalesGross": 110_000_000, "deductiblePurchaseGross": 0},
        vat_type="GENERAL",
        entity_type="INDIVIDUAL",
    )
    assert vat_indiv["cardCredit"] == 1_430_000
    assert vat_indiv["estVat"] == 10_000_000 - 2_000_000 - 1_430_000

    # 간이과세자 연환산 공급대가 4,800만 미만 납부면제 / 이상 시 30%*10% - 0.5%
    vat_simp_ex = calculate_vat_estimate(
        {"monthsCount": 12, "revenue": 40_000_000, "vatOut": 4_000_000, "vatIn": 0, "cardSalesGross": 0, "deductiblePurchaseGross": 0},
        vat_type="SIMPLIFIED",
        entity_type="INDIVIDUAL",
    )
    assert vat_simp_ex["exempted"] is True and vat_simp_ex["estVat"] == 0

    vat_simp_pay = calculate_vat_estimate(
        {"monthsCount": 12, "revenue": 70_000_000, "vatOut": 0, "vatIn": 0, "cardSalesGross": 0, "deductiblePurchaseGross": 20_000_000},
        vat_type="SIMPLIFIED",
        entity_type="INDIVIDUAL",
    )
    assert vat_simp_pay["exempted"] is False
    assert vat_simp_pay["estVat"] == 2_000_000  # (7,000만*30%*10%)=210만 - (2,000만*0.5%)=10만


def test_bonus_simulator_sole_owner_exclusion():
    emps = [
        {"id": "E1", "name": "대표", "rawType": "CORP_CEO", "base": 6_000_000, "meal": 200_000, "status": "ACTIVE"},
        {"id": "E2", "name": "직원", "rawType": "REGULAR", "base": 4_000_000, "meal": 200_000, "status": "ACTIVE"},
    ]
    res_corp = simulate_year_end_bonus(20_000_000, "PROPORTIONAL", 2, emps, 200_000_000, entity_type="CORP")
    res_sole = simulate_year_end_bonus(20_000_000, "PROPORTIONAL", 2, emps, 200_000_000, entity_type="INDIVIDUAL")
    assert res_corp["deductibleBonus"] == 20_000_000
    assert res_sole["deductibleBonus"] < 20_000_000
    assert res_corp["taxSavingEst"] > 0


def test_api_auth_bootstrap_ledger_and_rate_approval():
    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        me_anon = client.get("/api/auth/me")
        assert me_anon.status_code == 200
        assert me_anon.json()["authenticated"] is False

        bad_login = client.post("/api/auth/login", json={"email": "admin@jeolsemiein.local", "password": "wrong"})
        assert bad_login.status_code == 401

        ok_login = client.post("/api/auth/login", json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"})
        assert ok_login.status_code == 200
        assert ok_login.json()["user"]["email"] == "admin@jeolsemiein.local"

        boot = client.get("/api/bootstrap")
        assert boot.status_code == 200
        data = boot.json()
        assert len(data["ledgerRows"]) > 30
        assert len(data["employees"]) == 6
        # 2026 법정 요율 보정으로 잘못된 승인 대기안 2건은 철회되고, 2026 요율이 시행 중이다
        assert len(data["draftRates"]) == 0
        act = {r["id"]: r for r in data["activeRates"]}
        assert act["NPS_2026_01"]["rateValue"] == 0.0475 and act["NHIS_2026_01"]["rateValue"] == 0.03595
        assert act["CORP_2026_1"]["rateValue"] == 0.10

        add_res = client.post(
            "/api/ledger",
            json={
                "date": "2026-12-13",
                "evidence": "법인카드",
                "type": "비용",
                "vendor": "코레일",
                "desc": "대전 고객사 출장",
                "supply": 80000,
                "vat": 0,
                "acct": "미분류",
                "deduct": "N",
            },
        )
        assert add_res.status_code == 200
        assert add_res.json()["row"]["vendor"] == "코레일"

        cls_res = client.post("/api/ledger/classify")
        assert cls_res.status_code == 200
        assert cls_res.json()["classified"] >= 1

        assert client.post("/api/tax-rates/NPS_2026_07/approve").status_code == 404
        from app.database import get_session_factory
        from app.models import ConfigTaxRate

        sdb = get_session_factory()()
        sdb.add(
            ConfigTaxRate(
                rule_id="NPS_2027_07", rule_key="NPS", category="국민연금 (NPS)", effective_from="2027-07-01",
                effective_to="9999-12-31", rate_display="5.0% (상한 680만 / 하한 42만)", rate_value=0.05,
                legal_basis="테스트 개정안", status="DRAFT", approved_by="",
            )
        )
        sdb.commit()
        sdb.close()
        app_res = client.post("/api/tax-rates/NPS_2027_07/approve")
        assert app_res.status_code == 200
        assert app_res.json()["closedDate"] == "2027-06-30"


def test_gmail_register_and_google_oauth_flow(monkeypatch):
    from urllib.parse import parse_qs, urlparse
    import httpx as real_httpx

    class DummyResp:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class DummyAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, data=None, **kwargs):
            assert "oauth2.googleapis.com/token" in url
            assert data["code"] == "mock_auth_code"
            return DummyResp({"access_token": "mock_access_tok"})

        async def get(self, url, headers=None, **kwargs):
            assert "googleapis.com/oauth2/v3/userinfo" in url
            return DummyResp(
                {
                    "sub": "google_sub_12345",
                    "email": "ceo.oauth@gmail.com",
                    "name": "구글대표",
                    "picture": "https://example.com/avatar.png",
                }
            )

    monkeypatch.setattr(real_httpx, "AsyncClient", DummyAsyncClient)

    with TestClient(app, follow_redirects=False) as client:
        # 1. 개인 @gmail.com 신규 등록 -> 로그인 상태 확인 -> 로그아웃 -> 재로그인
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "myshop.user@gmail.com",
                "password": "mypassword123",
                "name": "자영업자",
                "role": "대표자",
            },
        )
        assert reg.status_code == 200
        assert reg.json()["user"]["kind"] == "개인 Gmail"

        me = client.get("/api/auth/me")
        assert me.status_code == 200 and me.json()["user"]["email"] == "myshop.user@gmail.com"

        out = client.post("/api/auth/logout")
        assert out.status_code == 200
        assert client.get("/api/auth/me").json()["authenticated"] is False

        relogin = client.post(
            "/api/auth/login",
            json={"email": "myshop.user@gmail.com", "password": "mypassword123"},
        )
        assert relogin.status_code == 200
        # 관리자가 이미 있는 회사에서 스스로 가입한 계정은 대표자를 골라도 일반 권한이다
        assert relogin.json()["user"]["accessLevel"] == "USER"
        assert client.put("/api/auth/google/config", json={"clientId": "x.apps.googleusercontent.com", "clientSecret": "y", "redirectUri": ""}).status_code == 403
        assert client.post("/api/auth/login", json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"}).status_code == 200

        # 2. 설정 API를 통해 Google OAuth Client ID / Secret 등록 -> 활성화 확인
        cfg_res = client.put(
            "/api/auth/google/config",
            json={
                "clientId": "test-client-id.apps.googleusercontent.com",
                "clientSecret": "test-client-secret-9999",
                "redirectUri": "",
            },
        )
        assert cfg_res.status_code == 200
        assert cfg_res.json()["enabled"] is True

        st = client.get("/api/auth/google/status")
        assert st.status_code == 200
        assert st.json()["enabled"] is True

        # 3. Sign in with Google 시작 -> 동적 redirect_uri와 HMAC state 확인
        start = client.get("/api/auth/google/start")
        assert start.status_code in (302, 307)
        loc = start.headers["location"]
        assert loc.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
        q = parse_qs(urlparse(loc).query)
        assert q["redirect_uri"][0].endswith("/api/auth/google/callback")
        state = q["state"][0]

        # 4. 사용자가 Google 동의 화면에서 취소(access_denied) 시 깔끔한 리디렉션 확인
        denied = client.get("/api/auth/google/callback?error=access_denied")
        assert denied.status_code in (302, 307)
        assert "google_error=access_denied" in denied.headers["location"]

        # 5. 정상 OAuth 콜백 -> 세션 쿠키 발급 -> /api/auth/me & /api/bootstrap 확인
        client.post("/api/auth/logout")
        cb = client.get(f"/api/auth/google/callback?code=mock_auth_code&state={state}")
        assert cb.status_code in (302, 307)
        assert cb.headers["location"] == "/"

        me_google = client.get("/api/auth/me")
        assert me_google.status_code == 200
        assert me_google.json()["authenticated"] is True
        assert me_google.json()["user"]["email"] == "ceo.oauth@gmail.com"
        assert me_google.json()["user"]["kind"] == "개인 Gmail"

        boot_google = client.get("/api/bootstrap")
        assert boot_google.status_code == 200
        assert boot_google.json()["serverInfo"]["googleOAuthEnabled"] is True


def test_five_attempt_lockout_and_gmail_password_reset(monkeypatch):
    """Verify 5 failed password attempts trigger lockout and Gmail 6-digit code resets & unlocks."""
    import re
    import smtplib

    captured_messages = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: int = 15):
            assert host == "smtp.gmail.com"
            assert port == 587

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def ehlo(self):
            pass

        def starttls(self):
            pass

        def login(self, user: str, password: str):
            assert user == "sender.bot@gmail.com"
            assert password == "abcdabcdabcdabcd"

        def send_message(self, msg):
            captured_messages.append(msg)

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)

    with TestClient(app) as client:
        # 1. 신규 Gmail 일반 사용자 등록 -> SMTP 설정 403 확인 -> 관리자 로그인으로 Gmail 발신 SMTP 설정 저장
        reg = client.post(
            "/api/auth/register",
            json={
                "email": "recover.user@gmail.com",
                "password": "initial-pw-1",
                "name": "복구테스트",
                "role": "경리담당",
            },
        )
        assert reg.status_code == 200

        non_admin_smtp = client.put(
            "/api/auth/smtp/config",
            json={
                "smtpUser": "sender.bot@gmail.com",
                "smtpAppPassword": "abcd abcd abcd abcd",
            },
        )
        assert non_admin_smtp.status_code == 403

        admin_login = client.post(
            "/api/auth/login",
            json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
        )
        assert admin_login.status_code == 200

        smtp_cfg = client.put(
            "/api/auth/smtp/config",
            json={
                "smtpUser": "sender.bot@gmail.com",
                "smtpAppPassword": "abcd abcd abcd abcd",
            },
        )
        assert smtp_cfg.status_code == 200
        assert smtp_cfg.json()["enabled"] is True

        st = client.get("/api/auth/password-reset/status")
        assert st.status_code == 200
        assert st.json()["gmailConfigured"] is True

        client.post("/api/auth/logout")

        # 2. 비밀번호 1~4회 오입력 -> 401 (N/5회), 5회 오입력 -> 429 보호 잠금
        for i in range(1, 5):
            fail = client.post(
                "/api/auth/login",
                json={"email": "recover.user@gmail.com", "password": "wrong-password"},
            )
            assert fail.status_code == 401
            assert f"{i}/5회" in fail.json()["detail"]

        fifth = client.post(
            "/api/auth/login",
            json={"email": "recover.user@gmail.com", "password": "wrong-password"},
        )
        assert fifth.status_code == 429
        assert "5회" in fifth.json()["detail"]

        # 잠금 상태에서는 올바른 비밀번호도 차단되어야 함
        blocked = client.post(
            "/api/auth/login",
            json={"email": "recover.user@gmail.com", "password": "initial-pw-1"},
        )
        assert blocked.status_code == 429

        # 3. Gmail 비밀번호 재설정 코드 요청 -> 모의 SMTP로 6자리 코드 수신 확인
        req_res = client.post(
            "/api/auth/password-reset/request",
            json={"email": "recover.user@gmail.com"},
        )
        assert req_res.status_code == 200
        assert req_res.json()["delivery"] == "gmail"
        assert len(captured_messages) == 1
        sent_body = captured_messages[0].get_content()
        match = re.search(r"\b(\d{6})\b", sent_body)
        assert match is not None
        code = match.group(1)

        # 4. 잘못된 인증코드 시 401(1/5회), 올바른 인증코드로 새 비밀번호 재설정 + 잠금 해제 + 자동 로그인
        bad_confirm = client.post(
            "/api/auth/password-reset/confirm",
            json={
                "email": "recover.user@gmail.com",
                "code": "000000" if code != "000000" else "111111",
                "newPassword": "new-secure-pw-2",
            },
        )
        assert bad_confirm.status_code == 401
        assert "1/5회" in bad_confirm.json()["detail"]

        ok_confirm = client.post(
            "/api/auth/password-reset/confirm",
            json={
                "email": "recover.user@gmail.com",
                "code": code,
                "newPassword": "new-secure-pw-2",
            },
        )
        assert ok_confirm.status_code == 200
        assert ok_confirm.json()["user"]["email"] == "recover.user@gmail.com"

        # 5. 로그아웃 후 새 비밀번호로 정상 로그인 확인
        client.post("/api/auth/logout")
        relogin = client.post(
            "/api/auth/login",
            json={"email": "recover.user@gmail.com", "password": "new-secure-pw-2"},
        )
        assert relogin.status_code == 200
        assert relogin.json()["user"]["email"] == "recover.user@gmail.com"


def test_security_backup_redaction_id_uniqueness_and_api_404():
    """Verify backup redacts secrets, unknown /api paths return 404, IDs never collide, and SSRF endpoint is blocked."""
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
        )
        assert login.status_code == 200

        # 1. Google Secret / Gmail App Password 저장 후 백업 export 시 비밀키 노출 차단 검증
        client.put(
            "/api/auth/google/config",
            json={"clientId": "id-1", "clientSecret": "super-secret-oauth-val", "redirectUri": ""},
        )
        client.put(
            "/api/auth/smtp/config",
            json={"smtpUser": "admin@gmail.com", "smtpAppPassword": "top-secret-app-pw"},
        )
        backup = client.get("/api/backup/export")
        assert backup.status_code == 200
        body = backup.json()
        assert "google_client_secret" not in body["company"]
        assert "smtp_gmail_app_password" not in body["company"]
        assert "super-secret-oauth-val" not in backup.text
        assert "top-secret-app-pw" not in backup.text

        # 2. 미존재 API 경로 HTTP 404 반환 검증
        missing = client.get("/api/does-not-exist")
        assert missing.status_code == 404

        # 3. 동일 일자 연속 전표·직원 등록 시 PK 충돌 없이 고유 ID 발급 확인
        r1 = client.post(
            "/api/ledger",
            json={"date": "2026-12-12", "evidence": "법인카드", "type": "비용", "vendor": "A", "desc": "d1", "supply": 10000, "vat": 1000, "acct": "관리비", "deduct": "Y"},
        )
        r2 = client.post(
            "/api/ledger",
            json={"date": "2026-12-12", "evidence": "법인카드", "type": "비용", "vendor": "B", "desc": "d2", "supply": 20000, "vat": 2000, "acct": "관리비", "deduct": "Y"},
        )
        assert r1.status_code == 200 and r2.status_code == 200
        assert r1.json()["row"]["id"] != r2.json()["row"]["id"]

        e1 = client.post("/api/employees", json={"name": "직원가", "rawType": "REGULAR", "youth": "N", "dep": 1, "base": 3000000, "meal": 200000})
        e2 = client.post("/api/employees", json={"name": "직원나", "rawType": "REGULAR", "youth": "N", "dep": 1, "base": 3200000, "meal": 200000})
        assert e1.status_code == 200 and e2.status_code == 200
        assert e1.json()["employee"]["id"] != e2.json()["employee"]["id"]

        # 4. 메타데이터 IP(169.254.169.254) 커스텀 AI 엔드포인트 SSRF 차단 및 폴백 검증
        ai = client.post(
            "/api/ai/chat",
            json={
                "question": "현재 매출 요약",
                "context": {"revenue": 1000000},
                "aiConfig": {
                    "provider": "custom",
                    "endpoint": "http://169.254.169.254/latest/meta-data",
                    "keys": {"custom": "dummy"},
                },
            },
        )
        assert ai.status_code == 200
        assert "폴백" in ai.json()["source"]


def test_google_quick_login_and_password_protection():
    """Verify Sign in with Google quick-login works when OAuth is unconfigured and blocks password bypass."""
    from app.database import get_session_factory
    from app.models import CompanyConfig

    with TestClient(app) as client:
        # 1. Google OAuth가 설정된 상태에서는 quick-login 차단 (400)
        blocked_oauth = client.post(
            "/api/auth/google/quick-login",
            json={"email": "new.gmail@gmail.com", "name": "신규지메일"},
        )
        assert blocked_oauth.status_code == 400

        # 2. OAuth 키 미설정 상태 및 기본 admin_email 초기화 -> quick-login 시 admin_email 자동 연결 검증
        SessionFactory = get_session_factory()
        with SessionFactory() as db:
            db.query(CompanyConfig).filter(
                CompanyConfig.key.in_(["google_client_id", "google_client_secret"])
            ).delete(synchronize_session=False)
            adm = db.query(CompanyConfig).filter(CompanyConfig.key == "admin_email").first()
            if adm:
                adm.value = "admin@jeolsemiein.local"
            db.commit()

        client.post("/api/auth/logout")
        ok = client.post(
            "/api/auth/google/quick-login",
            json={"email": "instant.user@gmail.com", "name": "즉시로그인"},
        )
        assert ok.status_code == 200
        assert ok.json()["user"]["email"] == "instant.user@gmail.com"
        assert ok.json()["user"]["kind"] == "개인 Gmail"

        me = client.get("/api/auth/me")
        assert me.status_code == 200
        assert me.json()["authenticated"] is True

        boot = client.get("/api/bootstrap")
        assert boot.status_code == 200
        assert boot.json()["companyProfile"]["adminEmail"] == "instant.user@gmail.com"

        # 3. 비밀번호가 이미 설정된 계정은 quick-login 우회 차단 (409)
        bypass = client.post(
            "/api/auth/google/quick-login",
            json={"email": "admin@jeolsemiein.local"},
        )
        assert bypass.status_code == 409


def test_ledger_import_csv_xlsx_xls_html_and_manual_cancellations():
    """Verify .xlsx, CP949 bank .csv, HTML-table .xls, Hometax issue/receive/cancel, and manual cancellation."""
    import io
    import openpyxl

    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
        )
        assert login.status_code == 200

        # 1. 실제 XLSX 파일 업로드: 국세청 전자세금계산서 발행(매출) + 안내 배너 상단 2행 스킵 테스트
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["국세청 홈택스 전자세금계산서 발행내역"])
        ws.append(["조회기간: 2026-12-01 ~ 2026-12-31"])
        ws.append(["작성일자", "공급받는자 상호", "품목명", "공급가액", "세액", "비고"])
        ws.append(["2026.12.02", "(주)테라소프트", "SaaS 라이선스 매출", 2000000, 200000, "정상"])
        ws.append(["2026.12.03", "(주)취소상사", "계약해제 수정세금계산서", -500000, -50000, "취소"])
        xlsx_buf = io.BytesIO()
        wb.save(xlsx_buf)
        wb.close()

        res_xlsx = client.post(
            "/api/ledger/import-file",
            data={"sourceType": "HOMETAX_SALES"},
            files={
                "file": (
                    "hometax_sales.xlsx",
                    xlsx_buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert res_xlsx.status_code == 200
        rows_xlsx = res_xlsx.json()["rows"]
        assert len(rows_xlsx) == 2
        assert rows_xlsx[0]["type"] == "매출" and rows_xlsx[0]["supply"] == 2000000
        assert rows_xlsx[1]["type"] == "매출" and rows_xlsx[1]["supply"] == -500000
        assert rows_xlsx[1]["evidence"] == "수정세금계산서(취소)"

        # 2. 국세청 수신(매입) CSV 업로드
        recv_csv = "작성일자,공급자 상호,품목명,공급가액,세액\n2026-12-04,(주)클라우드원,GPU 서버 이용료,1200000,120000\n".encode("utf-8-sig")
        res_recv = client.post(
            "/api/ledger/import-file",
            data={"sourceType": "HOMETAX_PURCHASE"},
            files={"file": ("hometax_buy.csv", recv_csv, "text/csv")},
        )
        assert res_recv.status_code == 200
        assert res_recv.json()["rows"][0]["type"] == "매입"

        # 3. CP949 인코딩 한국 은행 거래내역 CSV 업로드 (입금액 -> 매출, 출금액 -> 비용)
        bank_csv = "거래일자,보낸분/받는분,적요,입금액,출금액\n2026-12-05,(주)알파고객,용역대금 입금,3000000,0\n2026-12-06,강남관리사무소,사무실 관리비 이체,0,450000\n".encode("cp949")
        res_bank = client.post(
            "/api/ledger/import-file",
            data={"sourceType": "BANK"},
            files={"file": ("shinhan_bank.csv", bank_csv, "text/csv")},
        )
        assert res_bank.status_code == 200
        bank_rows = res_bank.json()["rows"]
        assert len(bank_rows) == 2
        assert bank_rows[0]["type"] == "매출" and bank_rows[0]["evidence"] == "계좌이체·은행"
        assert bank_rows[1]["type"] == "비용" and bank_rows[1]["supply"] == 450000

        # 4. 한국 카드사 HTML 테이블 .xls 업로드 (정상 승인 + 승인취소)
        card_html_xls = (
            "<html><body><table>"
            "<tr><th>이용일자</th><th>가맹점명</th><th>사용내역</th><th>이용금액</th><th>승인상태</th></tr>"
            "<tr><td>2026-12-07</td><td>스타벅스코리아</td><td>팀 회의 음료</td><td>22000</td><td>정상</td></tr>"
            "<tr><td>2026-12-08</td><td>SK렌터카</td><td>출장 차량 취소</td><td>110000</td><td>승인취소</td></tr>"
            "</table></body></html>"
        ).encode("utf-8")
        res_card = client.post(
            "/api/ledger/import-file",
            data={"sourceType": "CARD"},
            files={"file": ("corp_card.xls", card_html_xls, "application/vnd.ms-excel")},
        )
        assert res_card.status_code == 200
        card_rows = res_card.json()["rows"]
        assert len(card_rows) == 2
        assert card_rows[0]["supply"] == 20000 and card_rows[0]["vat"] == 2000
        assert card_rows[1]["supply"] == -100000 and card_rows[1]["evidence"] == "법인카드(취소)"

        # 5. 개별 수동 매출취소 전표 입력 검증
        res_manual = client.post(
            "/api/ledger",
            json={
                "date": "2026-12-09",
                "evidence": "전자세금계산서",
                "type": "매출취소",
                "vendor": "(주)수동취소",
                "desc": "수동 매출 취소 입력",
                "supply": 800000,
                "vat": 80000,
                "acct": "용역·상품매출",
                "deduct": "Y",
            },
        )
        assert res_manual.status_code == 200
        m_row = res_manual.json()["row"]
        assert m_row["type"] == "매출"
        assert m_row["supply"] == -800000
        assert m_row["evidence"] == "수정세금계산서(취소)"

        # 6. 소수점 통화 문자열("120,000.00") 및 공급자/공급받는자 동시 존재 HOMETAX_CANCEL 회귀 검증
        edge_csv = (
            "작성일자,구분,공급자 상호,공급받는자 상호,품목명,공급가액,세액\n"
            '2026-12-10,매출,(주)퍼펙트텍,(주)바이어취소,계약해제 수정,"120,000.00","12,000.00"\n'
        ).encode("utf-8")
        res_cancel = client.post(
            "/api/ledger/import-file",
            data={"sourceType": "HOMETAX_CANCEL"},
            files={"file": ("hometax_cancel_both_cols.csv", edge_csv, "text/csv")},
        )
        assert res_cancel.status_code == 200
        c_row = res_cancel.json()["rows"][0]
        assert c_row["type"] == "매출"
        assert c_row["vendor"] == "(주)바이어취소"
        assert c_row["supply"] == -120000
        assert c_row["vat"] == -12000

        # 7. 간이과세자 매입취소(수정세금계산서) 부가세 매입공제 차감 검증
        from app.services.tax_service import aggregate_period_ledger

        stats = aggregate_period_ledger(
            [
                {"date": "2026-12-01", "type": "매출", "evidence": "전자세금계산서", "supply": 100_000_000, "vat": 10_000_000, "acct": "용역·상품매출", "deduct": "Y"},
                {"date": "2026-12-05", "type": "매입", "evidence": "전자세금계산서", "supply": 10_000_000, "vat": 1_000_000, "acct": "원재료·상품매입", "deduct": "Y"},
                {"date": "2026-12-08", "type": "매입", "evidence": "수정세금계산서(취소)", "supply": -4_000_000, "vat": -400_000, "acct": "원재료·상품매입", "deduct": "Y"},
            ],
            months=[11],
        )
        assert stats["deductiblePurchaseGross"] == 6_600_000
        simp = calculate_vat_estimate(stats, vat_type="SIMPLIFIED", entity_type="INDIVIDUAL")
        assert simp["vatIn"] == 33_000  # 6,600,000 * 0.5%


def test_accounting_negative_formats_bank_classify_and_input_validation():
    """Verify (120,000) / △ / ▲ negative parsing, single-column bank CSV + classify VAT guard, and API validation."""
    from app.services.ledger_service import _clean_int

    assert _clean_int("(120,000)") == -120000
    assert _clean_int("△50,000") == -50000
    assert _clean_int("▲30,000.00") == -30000
    assert _clean_int("- 40,000") == -40000

    with TestClient(app) as client:
        # 1. 잘못된 이메일 회원가입 요청 차단 (400)
        bad_reg = client.post(
            "/api/auth/register",
            json={"email": "invalid-email", "password": "abcd", "name": "테스터", "role": "대표자"},
        )
        assert bad_reg.status_code == 400

        login = client.post(
            "/api/auth/login",
            json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
        )
        assert login.status_code == 200

        # 2. 단일 '거래금액'(양수=입금, 음수/괄호=출금) 형태 은행 CSV 업로드 + 자동 분류 시 계좌이체 불공제(N) 유지 검증
        fintech_csv = (
            "거래일시,보낸분/받는분,적요,거래금액\n"
            '2026-12-11,클라이언트A,구독료 정산,"2,500,000"\n'
            '2026-12-12,네이버광고,마케팅 광고비 이체,"(330,000)"\n'
        ).encode("utf-8")
        res_fin = client.post(
            "/api/ledger/import-file",
            data={"sourceType": "BANK"},
            files={"file": ("toss_bank.csv", fintech_csv, "text/csv")},
        )
        assert res_fin.status_code == 200
        fin_rows = res_fin.json()["rows"]
        assert len(fin_rows) == 2
        assert fin_rows[0]["type"] == "매출" and fin_rows[0]["supply"] == 2500000
        assert fin_rows[1]["type"] == "비용" and fin_rows[1]["supply"] == 330000
        assert fin_rows[1]["deduct"] == "N"
        out_id = fin_rows[1]["id"]

        cls_res = client.post("/api/ledger/classify")
        assert cls_res.status_code == 200
        classified_out = next(r for r in cls_res.json()["rows"] if r["id"] == out_id)
        assert classified_out["acct"] == "판촉비(광고선전비)"
        assert classified_out["deduct"] == "N"  # 계좌이체 단독 증빙은 자동 분류 후에도 불공제(N) 유지

        # 3. 잘못된 세율 시행일(400) 및 음수 차량 대수(422) 입력 검증
        bad_rate = client.post(
            "/api/tax-rates",
            json={"id": "BAD_DATE_1", "cat": "법인세 (CORP_TAX)", "effFrom": "not-a-date", "val": "9%", "basis": "테스트"},
        )
        assert bad_rate.status_code == 400

        bad_car = client.put("/api/company", json={"vehicleCount": -3})
        assert bad_car.status_code == 422


def test_inmemory_sqlite_and_strict_domain_validation(monkeypatch):
    """Verify :memory: StaticPool support, corrupt Excel handling, and strict domain/blank validation."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            # 1. 손상된 .xlsx / .xls 바이너리 업로드 시 500 대신 400 반환 검증
            corrupt_xlsx = client.post(
                "/api/ledger/import-file",
                data={"sourceType": "CARD"},
                files={"file": ("broken.xlsx", b"PK\x03\x04corrupt-zip-payload", "application/octet-stream")},
            )
            assert corrupt_xlsx.status_code == 400

            corrupt_xls = client.post(
                "/api/ledger/import-file",
                data={"sourceType": "BANK"},
                files={"file": ("broken.xls", b"\xd0\xcf\x11\xe0corrupt-biff-payload", "application/octet-stream")},
            )
            assert corrupt_xls.status_code == 400

            # 2. PATCH /api/ledger/{tx_id} 에 잘못된 deduct/confirmed 값 전달 시 DB 오염 방지 (422)
            boot = client.get("/api/bootstrap")
            assert boot.status_code == 200
            first_tx_id = boot.json()["ledgerRows"][0]["id"]

            bad_patch = client.patch(f"/api/ledger/{first_tx_id}", json={"deduct": "INVALID"})
            assert bad_patch.status_code == 422

            # 3. 빈 문자열 거래처, 잘못된 전표 구분, 빈 직원명, 식대 > 급여, 빈 세율 RULE_ID 차단 검증
            blank_vendor = client.post(
                "/api/ledger",
                json={
                    "date": "2026-12-12",
                    "evidence": "법인카드",
                    "type": "비용",
                    "vendor": "   ",
                    "desc": "테스트",
                    "supply": 10000,
                    "vat": 1000,
                    "acct": "관리비",
                    "deduct": "Y",
                },
            )
            assert blank_vendor.status_code == 400

            bad_type = client.post(
                "/api/ledger",
                json={
                    "date": "2026-12-12",
                    "evidence": "법인카드",
                    "type": "임의구분",
                    "vendor": "테스트상사",
                    "desc": "테스트",
                    "supply": 10000,
                    "vat": 1000,
                    "acct": "관리비",
                    "deduct": "Y",
                },
            )
            assert bad_type.status_code == 422

            blank_emp = client.post(
                "/api/employees",
                json={"name": "   ", "rawType": "REGULAR", "youth": "N", "dep": 1, "base": 3000000, "meal": 200000},
            )
            assert blank_emp.status_code == 400

            meal_exceeds_base = client.post(
                "/api/employees",
                json={"name": "김초과", "rawType": "REGULAR", "youth": "N", "dep": 1, "base": 150000, "meal": 200000},
            )
            assert meal_exceeds_base.status_code == 400

            bad_emp_dep = client.post(
                "/api/employees",
                json={"name": "김음수", "rawType": "REGULAR", "youth": "N", "dep": 0, "base": 3000000, "meal": 200000},
            )
            assert bad_emp_dep.status_code == 422

            blank_rate = client.post(
                "/api/tax-rates",
                json={"id": "   ", "cat": "법인세 (CORP_TAX)", "effFrom": "2026-01-01", "val": "9%", "basis": "법인세법"},
            )
            assert blank_rate.status_code == 400

            oversized_logo = client.put("/api/company", json={"logoImg": "data:image/png;base64," + ("A" * 2_600_000)})
            assert oversized_logo.status_code == 413
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_register_sets_password_on_google_user_and_account_management(monkeypatch):
    """Verify Google user can add independent email+password via register, popup OAuth HTML, and account CRUD."""
    from urllib.parse import parse_qs, urlparse
    import httpx as real_httpx

    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    class DummyResp:
        def __init__(self, payload: dict):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class DummyAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url, data=None, **kwargs):
            return DummyResp({"access_token": "tok_popup"})

        async def get(self, url, headers=None, **kwargs):
            return DummyResp(
                {
                    "sub": "google_sub_popup_99",
                    "email": "popup.owner@gmail.com",
                    "name": "팝업대표",
                    "picture": "",
                }
            )

    monkeypatch.setattr(real_httpx, "AsyncClient", DummyAsyncClient)
    get_settings.cache_clear()

    try:
        with TestClient(app, follow_redirects=False) as client:
            # 1. Google quick-login(password_hash="") 후 동일 이메일로 '계정 만들기' -> 409 없이 비밀번호 독립 설정
            g_quick = client.post(
                "/api/auth/google/quick-login",
                json={"email": "dual.user@gmail.com", "name": "이중로그인"},
            )
            assert g_quick.status_code == 200
            assert g_quick.json()["user"]["hasPassword"] is False

            client.post("/api/auth/logout")
            reg_attach = client.post(
                "/api/auth/register",
                json={
                    "email": "dual.user@gmail.com",
                    "password": "my-new-password",
                    "name": "이중로그인대표",
                    "role": "대표자",
                },
            )
            assert reg_attach.status_code == 200
            assert reg_attach.json()["user"]["hasPassword"] is True

            # 이미 비밀번호가 설정된 상태에서 다시 register 호출 시 409
            reg_dup = client.post(
                "/api/auth/register",
                json={"email": "dual.user@gmail.com", "password": "another-password", "name": "중복", "role": "대표자"},
            )
            assert reg_dup.status_code == 409

            # 새로 설정한 이메일+비밀번호 로그인 확인
            client.post("/api/auth/logout")
            login_pw = client.post(
                "/api/auth/login",
                json={"email": "dual.user@gmail.com", "password": "my-new-password"},
            )
            assert login_pw.status_code == 200

            # 2. Google OAuth popup=1 -> postMessage HTMLResponse 반환 검증
            cfg = client.put(
                "/api/auth/google/config",
                json={"clientId": "cid.apps.googleusercontent.com", "clientSecret": "csec-1234", "redirectUri": ""},
            )
            assert cfg.status_code == 200

            start_pop = client.get("/api/auth/google/start?popup=1")
            assert start_pop.status_code in (302, 307)
            q = parse_qs(urlparse(start_pop.headers["location"]).query)
            state_pop = q["state"][0]
            assert ".p_" in state_pop

            cb_pop = client.get(f"/api/auth/google/callback?code=pop_code&state={state_pop}")
            assert cb_pop.status_code == 200
            assert "jeolsemiein-google-auth" in cb_pop.text
            assert "window.opener.postMessage" in cb_pop.text

            # 3. 계정 관리 CRUD (GET/POST/PUT password/PATCH/DELETE + 본인 삭제 400 차단)
            users_res = client.get("/api/auth/users")
            assert users_res.status_code == 200
            users = users_res.json()["users"]
            self_user = next(u for u in users if u["isSelf"])

            bad_pw_chg = client.put(
                "/api/auth/password",
                json={"currentPassword": "wrong-current-pw", "newPassword": "new-password-22"},
            )
            # popup callback logged in as popup.owner@gmail.com (empty password_hash), so switch to dual.user first
            client.post("/api/auth/login", json={"email": "dual.user@gmail.com", "password": "my-new-password"})
            users_res2 = client.get("/api/auth/users")
            dual_self = next(u for u in users_res2.json()["users"] if u["isSelf"])

            bad_pw_chg2 = client.put(
                "/api/auth/password",
                json={"currentPassword": "wrong-current-pw", "newPassword": "new-password-22"},
            )
            assert bad_pw_chg2.status_code == 400

            ok_pw_chg = client.put(
                "/api/auth/password",
                json={"currentPassword": "my-new-password", "newPassword": "new-password-22"},
            )
            assert ok_pw_chg.status_code == 200

            created = client.post(
                "/api/auth/users",
                json={"email": "staff.acc@company.kr", "name": "박경리", "role": "경리담당", "password": "staff-pw-123"},
            )
            assert created.status_code == 200
            staff_id = created.json()["user"]["id"]

            patched = client.patch(f"/api/auth/users/{staff_id}", json={"isActive": False, "role": "인사담당"})
            assert patched.status_code == 200
            assert patched.json()["user"]["isActive"] is False
            assert patched.json()["user"]["role"] == "인사담당"

            self_del = client.delete(f"/api/auth/users/{dual_self['id']}")
            assert self_del.status_code == 400

            staff_del = client.delete(f"/api/auth/users/{staff_id}")
            assert staff_del.status_code == 200
            _ = (bad_pw_chg, self_user)
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_graceful_shutdown_saves_backup_and_enforces_token(monkeypatch):
    """Verify /api/system/shutdown requires valid X-Shutdown-Token and writes secret-redacted JSON snapshot."""
    import json

    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            # 1. 토큰 누락 또는 오입력 시 403 차단
            no_tok = client.post("/api/system/shutdown")
            assert no_tok.status_code == 403

            wrong_tok = client.post("/api/system/shutdown", headers={"X-Shutdown-Token": "wrong-token"})
            assert wrong_tok.status_code == 403

            # 2. 민감 비밀키가 저장된 상태에서도 안전 백업 스냅샷에서는 제외되는지 검증
            client.post("/api/auth/login", json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"})
            client.put(
                "/api/auth/google/config",
                json={"clientId": "cid-shutdown-test", "clientSecret": "super-secret-shutdown", "redirectUri": ""},
            )

            valid_token = getattr(app.state, "shutdown_token", "")
            assert valid_token

            ok_shut = client.post("/api/system/shutdown", headers={"X-Shutdown-Token": valid_token})
            assert ok_shut.status_code == 200
            data = ok_shut.json()
            assert data["ok"] is True
            assert data["ledgerCount"] >= 1

            snap_file = Path(data["backupPath"])
            assert snap_file.is_file()
            snap = json.loads(snap_file.read_text(encoding="utf-8"))
            assert "google_client_secret" not in snap["company"]
            assert "smtp_gmail_app_password" not in snap["company"]
            assert len(snap["ledger"]) == data["ledgerCount"]
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_employee_edit_and_delete(monkeypatch):
    """Verify PUT/DELETE /api/employees/{emp_id} CRUD and domain validation."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            created = client.post(
                "/api/employees",
                json={"name": "김편집", "rawType": "REGULAR", "youth": "Y", "dep": 1, "base": 3600000, "meal": 200000},
            )
            assert created.status_code == 200
            emp_id = created.json()["employee"]["id"]

            updated = client.put(
                f"/api/employees/{emp_id}",
                json={"name": "김수정", "rawType": "CONTRACT", "youth": "n", "dep": 3, "base": 4200000, "meal": 200000},
            )
            assert updated.status_code == 200
            emp_u = updated.json()["employee"]
            assert emp_u["name"] == "김수정"
            assert emp_u["type"] == "계약직"
            assert emp_u["youth"] == "N"
            assert emp_u["dep"] == 3
            assert emp_u["base"] == 4200000

            bad_meal = client.put(
                f"/api/employees/{emp_id}",
                json={"name": "김수정", "rawType": "CONTRACT", "youth": "N", "dep": 1, "base": 150000, "meal": 200000},
            )
            assert bad_meal.status_code == 400

            missing_put = client.put(
                "/api/employees/EMP99999",
                json={"name": "없는사람", "rawType": "REGULAR", "youth": "N", "dep": 1, "base": 3000000, "meal": 200000},
            )
            assert missing_put.status_code == 404

            # 급여를 바꾼 직원은 발령 이력이 남아 삭제 대신 퇴직 처리해야 한다
            blocked = client.delete(f"/api/employees/{emp_id}")
            assert blocked.status_code == 409
            fresh = client.post(
                "/api/employees",
                json={"name": "이삭제", "rawType": "REGULAR", "youth": "N", "dep": 1, "base": 3000000, "meal": 200000},
            ).json()["employee"]["id"]
            deleted = client.delete(f"/api/employees/{fresh}")
            assert deleted.status_code == 200
            assert deleted.json()["ok"] is True
            emp_id = fresh

            re_delete = client.delete(f"/api/employees/{emp_id}")
            assert re_delete.status_code == 404
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_payroll_nontax_allowances_individual_bonus_and_ledger_posting(monkeypatch):
    """Verify car/childcare/research non-tax allowances, individual bonus, schedule, and TxLedger settlement."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            # 1. 비과세 수당 합계 > 월 급여총액 시 400 차단
            exceed_nontax = client.post(
                "/api/employees",
                json={
                    "name": "과다비과세",
                    "rawType": "REGULAR",
                    "youth": "N",
                    "dep": 1,
                    "base": 500000,
                    "meal": 200000,
                    "carAllowance": 200000,
                    "childcareAllowance": 200000,
                    "researchAllowance": 0,
                    "customBonus": 0,
                },
            )
            assert exceed_nontax.status_code == 400

            # 2. 차량지원·보육·연구비과세 + 개인별 보너스 등록 및 수정
            created = client.post(
                "/api/employees",
                json={
                    "name": "이연구",
                    "rawType": "REGULAR",
                    "youth": "Y",
                    "dep": 2,
                    "base": 5000000,
                    "meal": 200000,
                    "carAllowance": 200000,
                    "childcareAllowance": 200000,
                    "researchAllowance": 200000,
                    "customBonus": 3000000,
                },
            )
            assert created.status_code == 200
            emp = created.json()["employee"]
            assert emp["carAllowance"] == 200000
            assert emp["childcareAllowance"] == 200000
            assert emp["researchAllowance"] == 200000
            assert emp["customBonus"] == 3000000

            # 3. 6월 개인별 배분 스케줄 저장 & 결산 반영 (PAY-2026-06, INS-2026-06 생성)
            sched = client.put(
                "/api/payroll/bonus-schedule",
                json={"month": 6, "mode": "INDIVIDUAL", "total": 3000000},
            )
            assert sched.status_code == 200
            assert sched.json()["schedule"]["6"]["mode"] == "INDIVIDUAL"

            post1 = client.post(
                "/api/payroll/post-ledger",
                json={"year": 2026, "month": 6, "bonusMode": "INDIVIDUAL", "bonusTotal": 0},
            )
            assert post1.status_code == 200
            d1 = post1.json()
            assert d1["grossBonus"] == 3000000
            ids = {r["id"] for r in d1["rows"]}
            assert ids == {"PAY-2026-06", "INS-2026-06"}

            # 4. 동일 월 재반영 시 중복 생성 없이 기존 전표 업서트 확인
            post2 = client.post(
                "/api/payroll/post-ledger",
                json={"year": 2026, "month": 6, "bonusMode": "INDIVIDUAL", "bonusTotal": 0},
            )
            assert post2.status_code == 200
            boot = client.get("/api/bootstrap").json()
            pay_matches = [r for r in boot["ledgerRows"] if r["id"] == "PAY-2026-06"]
            ins_matches = [r for r in boot["ledgerRows"] if r["id"] == "INS-2026-06"]
            assert len(pay_matches) == 1
            assert len(ins_matches) == 1
            assert boot["payrollBonusSchedule"]["6"]["mode"] == "INDIVIDUAL"

            # 5. 결산 반영(화면 확인 후 호출)은 확정 전표로 넣어 바로 손익에 반영하고, 미확정으로 바꿔 둔 달도 다시 반영하면 확정된다
            assert all(r["confirmed"] == "Y" for r in d1["rows"])
            # 급여 결산 전표는 원장에서 확정을 풀 수 없다 (급여 화면에서 다시 결산 반영)
            assert client.patch("/api/ledger/PAY-2026-06", json={"confirmed": "N"}).status_code == 409
            post3 = client.post(
                "/api/payroll/post-ledger",
                json={"year": 2026, "month": 6, "bonusMode": "PROPORTIONAL", "bonusTotal": 9_000_000},
            )
            assert post3.json()["grossBonus"] == 9_000_000
            boot = client.get("/api/bootstrap").json()
            pay = [r for r in boot["ledgerRows"] if r["id"] == "PAY-2026-06"]
            assert [r["confirmed"] for r in pay] == ["Y"]
            assert pay[0]["supply"] == post3.json()["grossPay"]
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_monthly_headcount_hire_resign_and_annual_settlement(monkeypatch):
    """Verify monthly hire/resign carry-forward, EXECUTIVE role, and 1-12M annual settlement posting."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            # 1. 퇴사일 < 입사일 오류 차단 (400)
            bad_dates = client.post(
                "/api/employees",
                json={
                    "name": "날짜오류",
                    "rawType": "EXECUTIVE",
                    "youth": "N",
                    "dep": 1,
                    "base": 6000000,
                    "meal": 200000,
                    "hireDate": "2026-06-01",
                    "resignDate": "2026-05-01",
                },
            )
            assert bad_dates.status_code == 400

            # 2. 5월 입사·7월 말 퇴사(8월부터 제외) 임원 등록 (EMP001~006 6명 -> 5~7월 7명, 8월 이후 6명)
            new_exec = client.post(
                "/api/employees",
                json={
                    "name": "최상무",
                    "rawType": "EXECUTIVE",
                    "youth": "N",
                    "dep": 2,
                    "base": 7000000,
                    "meal": 200000,
                    "hireDate": "2026-05-01",
                    "resignDate": "2026-07-31",
                },
            )
            assert new_exec.status_code == 200
            exec_emp = new_exec.json()["employee"]
            assert exec_emp["type"] == "임원"
            assert exec_emp["hireDate"] == "2026-05-01"
            assert exec_emp["resignDate"] == "2026-07-31"

            # 3. 12월 보너스 0으로 초기화 후 연간(1~12월) 결산 일괄 반영
            client.put("/api/payroll/bonus-schedule", json={"month": 12, "mode": "PROPORTIONAL", "total": 0})
            ann = client.post("/api/payroll/post-year-ledger", json={"year": 2026})
            assert ann.status_code == 200
            ann_data = ann.json()
            assert ann_data["monthsPosted"] == 12
            assert len(ann_data["rows"]) == 24

            by_id = {r["id"]: r for r in ann_data["rows"]}
            # 4월(6명) -> 5월(7명, +700만) -> 7월(7명 유지) -> 8월(6명, -700만)
            assert by_id["PAY-2026-05"]["supply"] - by_id["PAY-2026-04"]["supply"] == 7_000_000
            assert by_id["PAY-2026-06"]["supply"] == by_id["PAY-2026-05"]["supply"]
            assert by_id["PAY-2026-07"]["supply"] == by_id["PAY-2026-05"]["supply"]
            assert by_id["PAY-2026-08"]["supply"] == by_id["PAY-2026-04"]["supply"]
            assert by_id["INS-2026-05"]["supply"] > by_id["INS-2026-04"]["supply"]
            # 7월부터 국민연금 기준소득월액 상한이 637만에서 659만으로 올라 같은 인원이어도 사업주 부담이 늘 수 있다
            assert by_id["INS-2026-08"]["supply"] >= by_id["INS-2026-04"]["supply"]
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_mid_month_hire_proration_in_payslip_settlement(monkeypatch):
    """Verify mid-month hire date (2026-05-15 -> 17/31 days) prorates base pay & settlement accurately."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            client.put("/api/payroll/bonus-schedule", json={"month": 12, "mode": "PROPORTIONAL", "total": 0})
            res = client.post(
                "/api/employees",
                json={
                    "name": "김중도입사",
                    "rawType": "REGULAR",
                    "youth": "N",
                    "dep": 1,
                    "base": 3100000,
                    "meal": 200000,
                    "hireDate": "2026-05-15",
                },
            )
            assert res.status_code == 200

            ann = client.post("/api/payroll/post-year-ledger", json={"year": 2026})
            assert ann.status_code == 200
            by_id = {r["id"]: r for r in ann.json()["rows"]}

            # 4월(미입사) 대비 5월(5/15~5/31 = 17/31일): floor10(3,100,000 * 17 / 31) = 1,700,000원만 증가
            assert by_id["PAY-2026-05"]["supply"] - by_id["PAY-2026-04"]["supply"] == 1_700_000
            # 6월(만근 30/30일): 3,100,000원 전액 증가
            assert by_id["PAY-2026-06"]["supply"] - by_id["PAY-2026-04"]["supply"] == 3_100_000
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_admin_account_edit_password_roles_and_non_admin_guard(monkeypatch):
    """Verify admin account edit/password change, 관리임원/CFO roles, and non-admin 403 restriction."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            # 1. 관리자(대표자) 계정에서 관리임원/CFO 계정 생성, 편집 및 비밀번호 변경 검증
            users_admin = client.get("/api/auth/users")
            assert users_admin.status_code == 200
            assert users_admin.json()["isAdmin"] is True

            cfo_res = client.post(
                "/api/auth/users",
                json={"email": "cfo@company.kr", "name": "최재무", "role": "CFO", "password": "cfo-pass-111"},
            )
            assert cfo_res.status_code == 200
            cfo_id = cfo_res.json()["user"]["id"]
            assert cfo_res.json()["user"]["role"] == "CFO"

            staff_res = client.post(
                "/api/auth/users",
                json={"email": "acct@company.kr", "name": "박경리", "role": "경리담당", "password": "acct-pass-111"},
            )
            assert staff_res.status_code == 200
            staff_id = staff_res.json()["user"]["id"]

            # 관리자가 개인 계정 정보(성명/역할=관리임원) 및 비밀번호 직접 수정
            edit_res = client.patch(
                f"/api/auth/users/{cfo_id}",
                json={"name": "최전무", "role": "관리임원", "newPassword": "cfo-pass-222"},
            )
            assert edit_res.status_code == 200
            assert edit_res.json()["user"]["name"] == "최전무"
            assert edit_res.json()["user"]["role"] == "관리임원"

            # 2. 변경된 비밀번호로 해당 계정 로그인 및 관리임원의 관리자 권한 확인
            client.post("/api/auth/logout")
            cfo_login = client.post(
                "/api/auth/login",
                json={"email": "cfo@company.kr", "password": "cfo-pass-222"},
            )
            assert cfo_login.status_code == 200
            assert client.get("/api/auth/users").json()["isAdmin"] is True

            # 3. 일반 사용자(경리담당)로 로그인 시 계정 목록은 본인만 보이고 관리 API는 403 차단
            client.post("/api/auth/logout")
            staff_login = client.post(
                "/api/auth/login",
                json={"email": "acct@company.kr", "password": "acct-pass-111"},
            )
            assert staff_login.status_code == 200
            staff_users = client.get("/api/auth/users")
            assert staff_users.status_code == 200
            assert staff_users.json()["isAdmin"] is False
            assert len(staff_users.json()["users"]) == 1
            assert staff_users.json()["users"][0]["id"] == staff_id

            assert client.post(
                "/api/auth/users",
                json={"email": "unauth@company.kr", "name": "불가", "role": "경리담당", "password": "pass-1234"},
            ).status_code == 403
            assert client.patch(f"/api/auth/users/{cfo_id}", json={"name": "변조"}).status_code == 403
            assert client.delete(f"/api/auth/users/{cfo_id}").status_code == 403
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_ai_settings_persistence_masking_test_endpoint_and_fallback_analysis(monkeypatch):
    """Verify AI settings persistence, masking/backup redaction, live /api/ai/test diagnostics, and fallback analysis."""
    import httpx

    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine
    from app.services import llm_router

    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            # 1. PUT /api/settings/ai 영구 저장 및 마스킹 검증
            secret_gem = "AIzaSyTestSecretKey1234567890ABCD"
            save_res = client.put(
                "/api/settings/ai",
                json={
                    "provider": "gemini",
                    "fallback": "openai",
                    "model": "gemini-2.5-flash",
                    "fallbackModel": "gpt-4.1-mini",
                    "keys": {"gemini": secret_gem},
                },
            )
            assert save_res.status_code == 200
            ai_set = save_res.json()["aiSettings"]
            assert ai_set["provider"] == "gemini"
            assert ai_set["model"] == "gemini-2.5-flash"
            assert ai_set["hasKeys"]["gemini"] is True
            assert ai_set["maskedKeys"]["gemini"] != secret_gem
            assert "AIza" in ai_set["maskedKeys"]["gemini"]
            assert secret_gem not in str(ai_set)

            # 2. bootstrap 마스킹 노출 및 backup export 비밀키 제외 검증
            boot = client.get("/api/bootstrap").json()
            assert boot["aiSettings"]["hasKeys"]["gemini"] is True
            assert secret_gem not in str(boot)

            backup = client.get("/api/backup/export").json()
            assert "ai_key_gemini" not in backup["company"]
            assert "ai_key_openai" not in backup["company"]
            assert secret_gem not in str(backup)

            # 3. POST /api/ai/test 키 미등록 공급자 실패 메시지 검증
            no_key_test = client.post("/api/ai/test", json={"provider": "claude", "model": "claude-sonnet-4-20250514"})
            assert no_key_test.status_code == 200
            assert no_key_test.json()["ok"] is False
            assert "API 키가 등록되어 있지 않습니다" in no_key_test.json()["message"]

            # 4. POST /api/ai/test 및 /api/ai/chat 모의 Gemini 정상 응답(thought 파트 제외) 검증
            class _FakeClient:
                def __init__(self, mode: str):
                    self.mode = mode

                async def __aenter__(self):
                    return self

                async def __aexit__(self, exc_type, exc, tb):
                    return False

                async def post(self, url, **kwargs):
                    req = httpx.Request("POST", url)
                    if self.mode == "ok_thought":
                        return httpx.Response(
                            200,
                            request=req,
                            json={
                                "candidates": [
                                    {
                                        "content": {
                                            "parts": [
                                                {"text": "internal reasoning thought", "thought": True},
                                                {"text": "2026년 중소기업 법인세율은 2억 이하 10%입니다."},
                                            ]
                                        }
                                    }
                                ]
                            },
                        )
                    return httpx.Response(
                        404,
                        request=req,
                        json={"error": {"message": "models/gemini-4-hydrogen is not found"}},
                    )

            monkeypatch.setattr(llm_router.httpx, "AsyncClient", lambda *a, **kw: _FakeClient("ok_thought"))
            ok_test = client.post("/api/ai/test", json={})
            assert ok_test.status_code == 200
            assert ok_test.json()["ok"] is True
            assert "연결 정상" in ok_test.json()["message"]

            # 빈 키를 보내도 DB에 저장된 Gemini 키로 정상 호출 + thought 파트 제외 확인
            chat_ok = client.post(
                "/api/ai/chat",
                json={"question": "올해 중소기업 법인률이 어떤지 분석해줘", "aiConfig": {"provider": "gemini", "keys": {}}},
            )
            assert chat_ok.status_code == 200
            assert chat_ok.json()["source"] == "Gemini (gemini-2.5-flash)"
            assert "internal reasoning thought" not in chat_ok.json()["answer"]
            assert "10%" in chat_ok.json()["answer"]

            # 5. 외부 API 404 오류 시 상세 오류 + 내장 엔진 법인세율 분석 폴백 검증
            monkeypatch.setattr(llm_router.httpx, "AsyncClient", lambda *a, **kw: _FakeClient("err_404"))
            fail_test = client.post("/api/ai/test", json={"provider": "gemini", "model": "gemini-4-hydrogen"})
            assert fail_test.status_code == 200
            assert fail_test.json()["ok"] is False
            assert "HTTP 404" in fail_test.json()["message"]
            assert "not found" in fail_test.json()["message"]

            chat_fb = client.post(
                "/api/ai/chat",
                json={
                    "question": "올해 중소기업 법인률이 어떤지 분석해줘",
                    "context": {"company": "(주)퍼펙트텍", "bizType": "CORP", "isSme": True, "opProfit": 150000000},
                    "aiConfig": {"provider": "gemini", "model": "gemini-4-hydrogen"},
                },
            )
            assert chat_fb.status_code == 200
            fb_data = chat_fb.json()
            assert "폴백" in fb_data["source"]
            assert "HTTP 404" in fb_data["answer"]
            assert "10%" in fb_data["answer"]
            assert "20%" in fb_data["answer"]
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_openai_custom_model_no_temperature_and_fallback_routing(monkeypatch):
    """Verify OpenAI/Gemini payloads omit fixed temperature and support cross/same-provider custom model fallback."""
    import httpx

    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine
    from app.services import llm_router

    get_settings.cache_clear()

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            save_res = client.put(
                "/api/settings/ai",
                json={
                    "provider": "openai",
                    "model": "gpt-6-luna",
                    "fallback": "gemini",
                    "fallbackModel": "gemini-4-hydrogen",
                    "keys": {"openai": "sk-test-openai-key", "gemini": "AIza-test-gem-key"},
                },
            )
            assert save_res.status_code == 200

            recorded: list[tuple[str, dict]] = []

            class _RoutingClient:
                def __init__(self, fail_models: set[str] | None = None):
                    self.fail_models = fail_models or set()

                async def __aenter__(self):
                    return self

                async def __aexit__(self, exc_type, exc, tb):
                    return False

                async def post(self, url, **kwargs):
                    body = kwargs.get("json") or {}
                    req = httpx.Request("POST", url)
                    recorded.append((url, body))
                    model_name = str(body.get("model") or "")
                    if not model_name and ":generateContent" in url:
                        model_name = url.split("/models/")[1].split(":")[0]

                    if model_name in self.fail_models:
                        return httpx.Response(503, request=req, json={"error": {"message": f"{model_name} unavailable"}})

                    if "openai.com" in url:
                        assert "temperature" not in body
                        return httpx.Response(
                            200,
                            request=req,
                            json={"choices": [{"message": {"content": [{"type": "text", "text": "OpenAI direct reply"}]}}]},
                        )

                    assert "generationConfig" not in body
                    return httpx.Response(
                        200,
                        request=req,
                        json={"candidates": [{"content": {"parts": [{"text": f"Gemini reply ({model_name})"}]}}]},
                    )

            # 1. 기본 모델(gpt-6-luna) 직접 응답 및 temperature 미전송 검증
            monkeypatch.setattr(llm_router.httpx, "AsyncClient", lambda *a, **kw: _RoutingClient())
            res_primary = client.post("/api/ai/chat", json={"question": "매출 요약"})
            assert res_primary.status_code == 200
            assert res_primary.json()["source"] == "OPENAI (gpt-6-luna)"
            assert res_primary.json()["answer"] == "OpenAI direct reply"

            # 2. 기본 모델 장애 시 지정 폴백(gemini / gemini-4-hydrogen) 전환 검증
            recorded.clear()
            monkeypatch.setattr(llm_router.httpx, "AsyncClient", lambda *a, **kw: _RoutingClient({"gpt-6-luna"}))
            res_fb = client.post("/api/ai/chat", json={"question": "매출 요약"})
            assert res_fb.status_code == 200
            assert res_fb.json()["source"] == "Gemini (gemini-4-hydrogen) [폴백]"
            assert "gemini-4-hydrogen" in res_fb.json()["answer"]

            # 3. 동일 공급자 내 다른 상세 모델 폴백(gemini / gemini-4-hydrogen -> gemini-2.5-flash) 검증
            recorded.clear()
            monkeypatch.setattr(llm_router.httpx, "AsyncClient", lambda *a, **kw: _RoutingClient({"gemini-4-hydrogen"}))
            res_same_prov = client.post(
                "/api/ai/chat",
                json={
                    "question": "매출 요약",
                    "aiConfig": {
                        "provider": "gemini",
                        "model": "gemini-4-hydrogen",
                        "fallback": "gemini",
                        "fallbackModel": "gemini-2.5-flash",
                    },
                },
            )
            assert res_same_prov.status_code == 200
            assert res_same_prov.json()["source"] == "Gemini (gemini-2.5-flash) [폴백]"
            assert len(recorded) == 2
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_weekly_grant_sync_company_matching_region_filter_and_secret_redaction(monkeypatch):
    """Verify weekly auto-sync schedule, region/profile grant matching, apply preservation, live feed ingestion, and key redaction."""
    from datetime import datetime, timedelta, timezone

    import httpx

    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine, get_session_factory
    from app.models import CompanyConfig
    from app.services import grant_service

    get_settings.cache_clear()

    class _FakeBizinfoClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url, **kwargs):
            req = httpx.Request("GET", url)
            if "bizinfoApi.do" in url:
                return httpx.Response(
                    200,
                    request=req,
                    json={
                        "jsonArray": [
                            {
                                "pblancId": "LIVE-BSN-9001",
                                "pblancNm": "부산시 AI·SW 기업 해외진출 R&D 바우처",
                                "jrsdInsttNm": "부산광역시",
                                "reqstBeginEndDe": "2026-12-01 ~ 2099-12-31",
                                "pblancUrl": "https://www.bizinfo.go.kr/live-bsn-9001",
                                "bsnsSumryCn": "부산 소재 소프트웨어·AI 중소기업 연구개발 지원",
                            },
                            {
                                "pblancId": "LIVE-EXP-0001",
                                "pblancNm": "만료된 테스트 공고",
                                "jrsdInsttNm": "중기부",
                                "reqstBeginEndDe": "2020-01-01 ~ 2020-12-31",
                                "pblancUrl": "https://www.bizinfo.go.kr/expired",
                                "bsnsSumryCn": "만료 공고",
                            },
                        ]
                    },
                )
            return httpx.Response(404, request=req)

    monkeypatch.setattr(grant_service.httpx, "AsyncClient", _FakeBizinfoClient)

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            # 1. 초기 상태: 주간 동기화 필요(is_weekly_sync_due == True)
            with get_session_factory()() as db:
                assert grant_service.is_weekly_sync_due(db) is True

            # 2. 서울 기준 동기화: 서울시 공고 포함, 부산시 공고 제외, 기존 apply=True 보존
            sync_seoul = client.post("/api/grants/sync")
            assert sync_seoul.status_code == 200
            seoul_data = sync_seoul.json()
            seoul_ids = {g["id"] for g in seoul_data["grants"]}
            assert "SBA-2026-312" in seoul_ids
            assert "BSN-2026-224" not in seoul_ids
            assert seoul_data["grantSyncMeta"]["lastSyncAt"]
            assert seoul_data["grantSyncMeta"]["nextSyncAt"]

            # KST-2026-0881 (전국 세액공제) 시뮬 반영 상태 확인
            kst = next(g for g in seoul_data["grants"] if g["id"] == "KST-2026-0881")
            assert kst["apply"] is True

            # 방금 동기화 직후에는 7일 주기 미만이라 자동 동기화 대기
            with get_session_factory()() as db:
                assert grant_service.is_weekly_sync_due(db) is False
                # 8일 전으로 타임스탬프 변경 시 주간 동기화 도래(True) 확인
                row = db.query(CompanyConfig).filter(CompanyConfig.key == "grants_last_sync_at").first()
                assert row is not None
                row.value = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
                db.commit()
                assert grant_service.is_weekly_sync_due(db) is True

            # 3. 소재 지역을 부산으로 변경 + 기업마당 API 키 등록 후 재동기화
            secret_biz_key = "bizinfo-secret-key-9999"
            upd = client.put(
                "/api/company",
                json={"region": "부산", "bizinfoApiKey": secret_biz_key},
            )
            assert upd.status_code == 200

            sync_busan = client.post("/api/grants/sync")
            assert sync_busan.status_code == 200
            busan_grants = sync_busan.json()["grants"]
            busan_ids = {g["id"] for g in busan_grants}
            assert "BSN-2026-224" in busan_ids
            assert "LIVE-BSN-9001" in busan_ids
            assert "SBA-2026-312" not in busan_ids
            assert "LIVE-EXP-0001" not in busan_ids
            assert next(g for g in busan_grants if g["id"] == "KST-2026-0881")["apply"] is True

            live_item = next(g for g in busan_grants if g["id"] == "LIVE-BSN-9001")
            assert "부산" in live_item["summary"]
            assert live_item["score"] >= 80

            # 4. bootstrap 마스킹 및 backup export 비밀키 제외 검증
            boot = client.get("/api/bootstrap").json()
            assert boot["companyProfile"]["region"] == "부산"
            assert boot["grantSyncMeta"]["bizinfoKeySet"] is True
            assert secret_biz_key not in str(boot)

            backup = client.get("/api/backup/export").json()
            assert "bizinfo_api_key" not in backup["company"]
            assert secret_biz_key not in str(backup)
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_multisite_grant_matching_and_jeolse_ai_verification(monkeypatch):
    """Verify HQ/lab/factory multi-site matching, deterministic detail, and JeolseAI 2nd-stage review & scoring."""
    import json

    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine
    from app.services import grant_service

    get_settings.cache_clear()

    async def _no_live_feed(*args, **kwargs):
        return [], False

    monkeypatch.setattr(grant_service, "fetch_live_bizinfo_grants", _no_live_feed)

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            # 1. 본사=경기, 연구소=서울, 공장=부산 다중 소재지 설정 및 비-AI 상세 검증 확인
            upd = client.put(
                "/api/company",
                json={"hqRegion": "경기", "labRegion": "서울", "factoryRegion": "부산"},
            )
            assert upd.status_code == 200

            non_ai_sync = client.post("/api/grants/sync")
            assert non_ai_sync.status_code == 200
            non_ai_data = non_ai_sync.json()
            assert non_ai_data["aiVerified"] is False
            non_ai_ids = {g["id"] for g in non_ai_data["grants"]}
            assert "GBSA-2026-415" in non_ai_ids  # 본사(경기)
            assert "SBA-2026-312" in non_ai_ids   # 연구소(서울)
            assert "BSN-2026-224" in non_ai_ids   # 공장(부산)

            gbsa = next(g for g in non_ai_data["grants"] if g["id"] == "GBSA-2026-415")
            assert gbsa["detail"]["aiVerified"] is False
            assert len(gbsa["detail"]["eligibilityChecks"]) >= 3
            assert len(gbsa["detail"]["requiredDocs"]) >= 2
            assert gbsa["detail"]["taxImpactDetail"]
            assert any("본사(경기)" in s for s in gbsa["detail"]["matchedSites"])

            # 2. AI 키 등록 후 절세AI 2차 검증 + 점수 산정 반영 확인 (부적격 1건 제외, 점수 반영)
            save_ai = client.put(
                "/api/settings/ai",
                json={"provider": "gemini", "model": "gemini-2.5-flash", "keys": {"gemini": "AIza-fake-key-for-grant-check"}},
            )
            assert save_ai.status_code == 200

            async def _fake_answer_jeolse_ai(question, context=None, runtime_ai=None):
                return {
                    "source": "Gemini (gemini-2.5-flash)",
                    "answer": "```json\n" + json.dumps(
                        [
                            {
                                "id": "GBSA-2026-415",
                                "eligible": True,
                                "score": 97,
                                "scoreBasis": "절세AI 검증: 본사 경기 소재 + 기업부설연구소 R&D 업종 정합",
                                "opinion": "본사 경기도 소재 및 연구소 인증으로 최대 3천만 원 R&D 사업화 지원 대상에 완벽 부합합니다.",
                                "checks": ["본사 경기도 소재 확인", "기업부설연구소 인증 충족", "SW 개발 업종 적합"],
                                "requiredDocs": ["경기도 법인등기부등본", "기업부설연구소 인정서", "R&D 과제계획서"],
                            },
                            {
                                "id": "SEMAS-2026-308",
                                "eligible": False,
                                "score": 30,
                                "scoreBasis": "절세AI 제외: 상시근로자 및 법인 조건 상이",
                                "opinion": "소상공인 5인 미만 요건 검토 필요로 1차 필터에서 제외합니다.",
                                "checks": ["소상공인 요건 미충족"],
                                "requiredDocs": [],
                            },
                        ],
                        ensure_ascii=False,
                    ) + "\n```",
                }

            monkeypatch.setattr(grant_service, "answer_jeolse_ai", _fake_answer_jeolse_ai)

            ai_sync = client.post("/api/grants/sync")
            assert ai_sync.status_code == 200
            ai_data = ai_sync.json()
            assert ai_data["aiVerified"] is True
            assert ai_data["grantSyncMeta"]["aiVerified"] is True
            assert "외부 피드 미응답" not in ai_data["grantSyncMeta"]["lastSyncStatus"]

            ai_ids = {g["id"] for g in ai_data["grants"]}
            assert "SEMAS-2026-308" not in ai_ids  # eligible=False 제외 확인

            gbsa_ai = next(g for g in ai_data["grants"] if g["id"] == "GBSA-2026-415")
            assert gbsa_ai["score"] == 97
            assert gbsa_ai["detail"]["aiVerified"] is True
            assert "절세AI 검증" in gbsa_ai["detail"]["scoreBasis"]
            assert "3천만 원" in gbsa_ai["detail"]["opinion"]

            # 3. bootstrap에서도 다중 소재지 및 AI 상세가 그대로 복원되는지 검증
            boot = client.get("/api/bootstrap").json()
            assert boot["companyProfile"]["hqRegion"] == "경기"
            assert boot["companyProfile"]["labRegion"] == "서울"
            assert boot["companyProfile"]["factoryRegion"] == "부산"
            gbsa_boot = next(g for g in boot["grants"] if g["id"] == "GBSA-2026-415")
            assert gbsa_boot["score"] == 97
            assert gbsa_boot["detail"]["aiVerified"] is True
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_company_products_field_stage_and_10_category_grant_matching(monkeypatch):
    """Verify mainProducts, businessField, companyStage persistence and 10-category grant coverage & stage gating."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine
    from app.services import grant_service

    get_settings.cache_clear()

    async def _no_live_feed(*args, **kwargs):
        return [], False

    monkeypatch.setattr(grant_service, "fetch_live_bizinfo_grants", _no_live_feed)

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            # 1. 초기창업 + AI/기술창업/재창업 분야 + 주요 제품 설정 -> 10대 카테고리 전수 매칭 검증
            upd = client.put(
                "/api/company",
                json={
                    "mainProducts": "AI 세무 ERP, 클라우드 SaaS",
                    "businessField": "AI, 기술창업, 재창업",
                    "companyStage": "EARLY_STARTUP",
                    "hqRegion": "서울",
                },
            )
            assert upd.status_code == 200

            boot = client.get("/api/bootstrap").json()
            cp = boot["companyProfile"]
            assert cp["mainProducts"] == "AI 세무 ERP, 클라우드 SaaS"
            assert cp["businessField"] == "AI, 기술창업, 재창업"
            assert cp["companyStage"] == "EARLY_STARTUP"

            sync_early = client.post("/api/grants/sync")
            assert sync_early.status_code == 200
            early_grants = sync_early.json()["grants"]
            cats = {g["category"] for g in early_grants}
            expected_10 = {
                "창업",
                "초기창업",
                "재창업",
                "기술창업",
                "국가R&D",
                "지자체R&D",
                "세제혜택",
                "근로자혜택",
                "복지혜택",
                "정부 지원",
                "지자체 지원",
            }
            assert expected_10.issubset(cats)
            for g in early_grants:
                assert g["detail"]["category"] == g["category"]
                if g["category"] == "지자체 지원":
                    assert g["detail"]["region"] != "전국"
            for central_id in ("MSS-2026-210", "KOTRA-2026-119", "SEMAS-2026-308"):
                matched = next((g for g in early_grants if g["id"] == central_id), None)
                if matched:
                    assert matched["category"] == "정부 지원"

            # 2. 일반 중소기업(GENERAL_SME) + 일반 사업분야 변경 시 재창업 제외 및 R&D/세제/근로자/복지/정부/지자체 유지 검증
            client.put(
                "/api/company",
                json={
                    "mainProducts": "스마트 센서, 산업용 장비",
                    "businessField": "제조, R&D",
                    "companyStage": "GENERAL_SME",
                    "hqRegion": "경기",
                },
            )
            sync_gen = client.post("/api/grants/sync")
            assert sync_gen.status_code == 200
            gen_grants = sync_gen.json()["grants"]
            gen_cats = {g["category"] for g in gen_grants}
            assert "재창업" not in gen_cats
            assert {"국가R&D", "지자체R&D", "세제혜택", "근로자혜택", "복지혜택", "정부 지원", "지자체 지원"}.issubset(gen_cats)
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_rbac_admin_vs_user_selective_permissions(monkeypatch):
    """Verify ADMIN full access vs USER selective permission enforcement and dynamic updates."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200
            admin_user = login.json()["user"]
            assert admin_user["accessLevel"] == "ADMIN"
            assert admin_user["isAdmin"] is True
            assert "payroll" in admin_user["permissions"]

            # 1. 제한된 일반 사용자 생성 (dashboard + ledger_view 만 허용)
            create_u = client.post(
                "/api/auth/users",
                json={
                    "email": "viewer@company.kr",
                    "name": "김조회",
                    "role": "경리담당",
                    "accessLevel": "USER",
                    "permissions": ["dashboard", "ledger_view"],
                    "password": "viewer-pass-111",
                },
            )
            assert create_u.status_code == 200
            u_obj = create_u.json()["user"]
            uid = u_obj["id"]
            assert u_obj["accessLevel"] == "USER"
            assert u_obj["isAdmin"] is False
            assert set(u_obj["permissions"]) == {"dashboard", "ledger_view"}

            # 2. 제한된 사용자로 로그인 시 허용 외 기능·데이터는 차단(403 / 빈 목록)
            assert client.post(
                "/api/auth/login",
                json={"email": "viewer@company.kr", "password": "viewer-pass-111"},
            ).status_code == 200

            boot_u = client.get("/api/bootstrap").json()
            assert boot_u["user"]["accessLevel"] == "USER"
            assert boot_u["user"]["isAdmin"] is False
            assert len(boot_u["ledgerRows"]) > 0
            assert boot_u["employees"] == []
            assert boot_u["aiSettings"]["maskedKeys"]["openai"] == ""
            assert boot_u["serverInfo"]["maskedKeys"]["gemini"] == ""

            # 관리자 전용 기능 차단 확인
            assert client.put("/api/settings/ai", json={"provider": "openai"}).status_code == 403
            assert client.post("/api/ai/test", json={"provider": "openai"}).status_code == 403
            assert client.get("/api/backup/export").status_code == 403
            assert client.post("/api/auth/users", json={"email": "x@y.kr", "name": "x", "password": "pass-1234"}).status_code == 403

            # 미부여 기능 차단 확인
            assert client.post("/api/ai/chat", json={"question": "매출 알려줘"}).status_code == 403
            assert client.put("/api/company", json={"name": "변조회사"}).status_code == 403
            assert client.post(
                "/api/ledger",
                json={"date": "2026-12-15", "evidence": "법인카드", "type": "비용", "vendor": "테스트", "supply": 10000, "vat": 1000},
            ).status_code == 403
            assert client.post(
                "/api/employees",
                json={"name": "신입", "rawType": "REGULAR", "base": 3000000},
            ).status_code == 403

            # 3. 관리자로 재로그인하여 급여·전표수정 권한 부여 후 접근 허용 확인 (관리자 전용은 여전히 403)
            assert client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            ).status_code == 200
            grant_res = client.patch(
                f"/api/auth/users/{uid}",
                json={"accessLevel": "USER", "permissions": ["dashboard", "ledger_edit", "payroll"]},
            )
            assert grant_res.status_code == 200
            assert "ledger_view" in grant_res.json()["user"]["permissions"]
            assert "payroll" in grant_res.json()["user"]["permissions"]

            assert client.post(
                "/api/auth/login",
                json={"email": "viewer@company.kr", "password": "viewer-pass-111"},
            ).status_code == 200
            boot_u2 = client.get("/api/bootstrap").json()
            assert len(boot_u2["employees"]) > 0
            assert client.post(
                "/api/ledger",
                json={"date": "2026-12-15", "evidence": "법인카드", "type": "비용", "vendor": "허용거래처", "supply": 10000, "vat": 1000},
            ).status_code == 200
            assert client.post(
                "/api/employees",
                json={"name": "허용신규직원", "rawType": "REGULAR", "base": 3500000},
            ).status_code == 200
            assert client.put("/api/settings/ai", json={"provider": "openai"}).status_code == 403
            assert client.get("/api/backup/export").status_code == 403

            # 4. 관리자로 승격 시 모든 데이터·관리 기능 접근 가능
            assert client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            ).status_code == 200
            promo = client.patch(f"/api/auth/users/{uid}", json={"accessLevel": "ADMIN"})
            assert promo.status_code == 200
            assert promo.json()["user"]["isAdmin"] is True

            assert client.post(
                "/api/auth/login",
                json={"email": "viewer@company.kr", "password": "viewer-pass-111"},
            ).status_code == 200
            assert client.put("/api/settings/ai", json={"provider": "gemini"}).status_code == 200
            assert client.get("/api/backup/export").status_code == 200
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_jeolse_ai_live_ledger_quarter_and_admin_expense_context(monkeypatch):
    """Verify JeolseAI receives live quarterly/account/item ledger context and answers accurately."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine
    from app.services import llm_router

    get_settings.cache_clear()
    captured_prompts: list[dict[str, str]] = []

    async def fake_single_provider(client, provider, api_key, model_override, endpoint_override, sys_prompt, user_prompt):
        captured_prompts.append({"sys": sys_prompt, "user": user_prompt})
        return f"OPENAI ({model_override or 'gpt-4.1-mini'})", "실제 원장 기반 분석 응답"

    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/auth/login",
                json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
            )
            assert login.status_code == 200

            # 1. 내장 엔진 폴백에서도 이번 분기 비용 & 관리비 항목 목록이 정확히 응답되는지 검증
            r_cost = client.post(
                "/api/ai/chat",
                json={
                    "question": "이번 분기 비용 중 주된 비용 발생 부분은?",
                    "context": {"selectedYear": 2026, "selectedMonths": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]},
                },
            )
            assert r_cost.status_code == 200
            ans_cost = r_cost.json()["answer"]
            assert "비용 분류별 비중" in ans_cost
            assert "확인할 수 없습니다" not in ans_cost

            r_mgmt = client.post(
                "/api/ai/chat",
                json={
                    "question": "이번 분기 관리비 항목 목록 분석해줘",
                    "context": {"selectedYear": 2026, "selectedMonths": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]},
                },
            )
            assert r_mgmt.status_code == 200
            ans_mgmt = r_mgmt.json()["answer"]
            assert "일반관리비·지급수수료 세부 계정" in ans_mgmt
            assert "관리비" in ans_mgmt
            assert "강남빌딩관리단" in ans_mgmt

            # 2. 외부 LLM 호출 시에도 liveLedger 분기별·계정별·거래처 전표 목록이 24KB 한도 내 온전히 전달되는지 검증
            monkeypatch.setattr(llm_router, "_call_single_provider", fake_single_provider)
            r_ext = client.post(
                "/api/ai/chat",
                json={
                    "question": "이번 분기 관리비 항목 목록 분석해줘",
                    "history": [{"role": "user", "text": "이번 분기 비용 중 주된 비용 발생 부분은?"}],
                    "context": {"selectedYear": 2026},
                    "aiConfig": {"provider": "openai", "model": "gpt-4.1-mini", "keys": {"openai": "sk-test-1234"}},
                },
            )
            assert r_ext.status_code == 200
            assert len(captured_prompts) == 1
            prompt_txt = captured_prompts[0]["user"]
            assert '"liveLedger"' in prompt_txt
            assert '"quarterlyBreakdown"' in prompt_txt
            assert '"adminExpenseSummary"' in prompt_txt
            assert "강남빌딩관리단" in prompt_txt
            assert "최근 대화 맥락" in prompt_txt

            # 3. 원장 조회 권한이 없는 일반 사용자(ai_chat만 허용)에게는 liveLedger 원장 상세를 주입하지 않는지 검증
            create_u = client.post(
                "/api/auth/users",
                json={
                    "email": "chatonly@company.kr",
                    "name": "챗전용",
                    "role": "경리담당",
                    "accessLevel": "USER",
                    "permissions": ["ai_chat"],
                    "password": "chat-only-1234",
                },
            )
            assert create_u.status_code == 200
            assert client.post(
                "/api/auth/login",
                json={"email": "chatonly@company.kr", "password": "chat-only-1234"},
            ).status_code == 200

            captured_prompts.clear()
            r_restricted = client.post(
                "/api/ai/chat",
                json={
                    "question": "이번 분기 관리비 항목 목록 분석해줘",
                    "aiConfig": {"provider": "openai", "model": "gpt-4.1-mini", "keys": {"openai": "sk-test-1234"}},
                },
            )
            assert r_restricted.status_code == 200
            assert '"liveLedger"' not in captured_prompts[0]["user"]
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
