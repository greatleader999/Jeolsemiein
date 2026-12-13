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
    corp = calculate_income_or_corp_tax(250_000_000, entity_type="CORP", is_sme=True)
    # 2억 * 9% + 5천만 * 19% = 1,800만 + 950만 = 2,750만; 지방세 275만 -> 3,025만
    assert corp["national"] == 27_500_000
    assert corp["local"] == 2_750_000
    assert corp["total"] == 30_250_000

    indiv = calculate_income_or_corp_tax(100_000_000, entity_type="INDIVIDUAL", is_sme=True)
    # 100M * 0.35 - 15.44M = 19.56M
    assert indiv["taxLabel"] == "종합소득세"
    assert indiv["national"] == 19_560_000

    ent_sme = calc_entertainment_limit(1_500_000_000, is_sme=True, months_count=12)
    assert ent_sme["annualLimit"] == 36_000_000 + 4_500_000

    car = calc_vehicle_limit(vehicle_count=2, log_written=False, months_count=12)
    assert car["annualLimit"] == 30_000_000


def test_sme_minimum_tax_floor_and_vat_rules():
    # 중소기업 최저한세 7%: 과세표준 2억 산출세액 1,800만, 최저한세 1,400만 -> 일반 공제 최대 400만 제한
    res_gen = calculate_income_or_corp_tax(200_000_000, entity_type="CORP", is_sme=True, general_credits=10_000_000)
    assert res_gen["calculatedNational"] == 18_000_000
    assert res_gen["minTaxFloor"] == 14_000_000
    assert res_gen["national"] == 14_000_000

    # R&D 등 최저한세 적용 제외 세액공제(exempt_credits)는 1,400만 하한 아래로도 추가 공제 가능
    res_ex = calculate_income_or_corp_tax(200_000_000, entity_type="CORP", is_sme=True, exempt_credits=10_000_000)
    assert res_ex["national"] == 8_000_000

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
        assert len(data["draftRates"]) == 2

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

        app_res = client.post("/api/tax-rates/NPS_2026_07/approve")
        assert app_res.status_code == 200
        assert app_res.json()["closedDate"] == "2026-06-30"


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
        # 1. 신규 Gmail 사용자 등록 + 로그인 상태에서 Gmail 발신 SMTP 설정 저장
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
