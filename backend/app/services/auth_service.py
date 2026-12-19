"""Authentication service: PBKDF2 password hashing, 5-attempt lockout, Gmail reset, signed tokens, Google OAuth."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import smtplib
import time
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuthSecurityState, CompanyConfig, User

SESSION_COOKIE_NAME = "jeolsemiein_session"
SESSION_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days
MAX_PASSWORD_ATTEMPTS = 5
LOCKOUT_SECONDS = 15 * 60
RESET_CODE_TTL_SECONDS = 10 * 60

ADMIN_ROLES = {"대표자", "관리임원", "CFO"}

ASSIGNABLE_PERMISSIONS: list[dict[str, str]] = [
    {"key": "dashboard", "label": "경영 대시보드 조회", "group": "조회", "desc": "손익 KPI, 월별 차트, 세무조정 점검 및 재무제표 열람"},
    {"key": "ledger_view", "label": "매입·매출·비용 조회", "group": "전표", "desc": "세금계산서·법인카드·현금영수증 원장 목록 열람"},
    {"key": "ledger_edit", "label": "매입·매출·비용 입력·수정", "group": "전표", "desc": "신규 전표 등록, CSV·엑셀 업로드, 계정과목·공제여부 변경"},
    {"key": "payroll", "label": "급여·보너스 관리", "group": "경영·세무·회계", "desc": "직원 급여명세·4대보험·인원 변동·보너스 배분 및 원장 반영"},
    {"key": "hr_self", "label": "인사 셀프서비스 (ESS·본인)", "group": "경영·세무·회계", "desc": "인사·HR 메뉴 열람, 조직도 확인 및 본인 출퇴근·휴가·증명서 신청"},
    {"key": "hr_team", "label": "팀·부서 인사 결재 (MSS·팀장)", "group": "경영·세무·회계", "desc": "소속 부서·팀원 근태·휴가 조회 및 1차 승인·반려"},
    {"key": "hr_admin", "label": "전사 인사·조직·직무 관리 (HR)", "group": "경영·세무·회계", "desc": "회사별 직무 역할 편집, 부서 조직도, 전사 인사기록·발령 관리"},
    {"key": "expense", "label": "경비 지출결의 (개인별)", "group": "경영·세무·회계", "desc": "경영·세무·회계 메뉴의 본인 법인·개인카드·영수증·차량·출장 경비 지출결의 작성·상신·조회"},
    {"key": "taxrates_view", "label": "세율·4대보험 조회", "group": "세율", "desc": "현재 적용 세율·4대보험 기준표 열람"},
    {"key": "taxrates_edit", "label": "세율·4대보험 등록·승인", "group": "세율", "desc": "개정 세율 초안 승인 및 신규 세율 등록"},
    {"key": "grants", "label": "지원사업 조회·반영", "group": "지원사업", "desc": "정부·지자체 매칭 공고 열람, 동기화 및 결산 반영"},
    {"key": "company_edit", "label": "기업 기본 정보 수정", "group": "설정", "desc": "설정 탭의 기업 기본 정보, 로고, 업종·소재지 변경"},
    {"key": "ai_chat", "label": "절세AI 챗봇 사용", "group": "AI", "desc": "절세AI 어시스턴트 질의 및 실적·세무 분석 요청"},
    {"key": "workflow_use", "label": "워크플로우 조회·결재", "group": "ERP", "desc": "워크플로우 진행현황·병목 레이더 열람 및 배정 태스크 승인·반려"},
    {"key": "mdm_view", "label": "기준정보(품목·거래처) 조회", "group": "ERP", "desc": "품목·거래처 마스터, 환율 및 기간마감 현황 열람"},
    {"key": "mdm_edit", "label": "기준정보(품목·거래처) 수정", "group": "ERP", "desc": "품목·거래처 등록·수정 및 환율 변경"},
    {"key": "eng_view", "label": "설계·BOM·ECO 조회", "group": "ERP", "desc": "Flexible BOM(EBOM·MBOM·SBOM), 영향도 분석 및 설계변경 이력 열람"},
    {"key": "eng_edit", "label": "설계·BOM·ECO 편집·동기화", "group": "ERP", "desc": "BOM 베이스라인 파생, ECR/ECO 기안·릴리즈 및 TechMentor 동기화"},
    {"key": "inv_view", "label": "자재·재고 조회", "group": "ERP", "desc": "창고별 재고·Lot 추적 및 DDMRP 안전재고 경보 열람"},
    {"key": "inv_edit", "label": "자재 입출고·조정·폐기", "group": "ERP", "desc": "재고 입출고·이동·조정·폐기 전표 처리 및 부족자재 PR 생성"},
    {"key": "purch_view", "label": "구매·발주 조회", "group": "ERP", "desc": "구매요청(PR), 발주서(PO) 및 3-Way 매칭 현황 열람"},
    {"key": "purch_edit", "label": "구매요청·발주·3-Way 매칭", "group": "ERP", "desc": "PR/PO 발행, 입고 확인 및 세금계산서 3-Way 매칭 원장 반영"},
    {"key": "sales_view", "label": "영업·견적·수주·채권 조회", "group": "ERP", "desc": "견적·수주 잔고, 가용재고(ATP) 및 매출채권 현황 열람"},
    {"key": "sales_edit", "label": "견적·수주·출하·매출확정·수금", "group": "ERP", "desc": "견적·수주 등록, 출하, 매출확정 원장 반영 및 수금 처리"},
    {"key": "prod_view", "label": "생산·MRP·작업지시 조회", "group": "ERP", "desc": "MRP 자재소요 전개, 작업지시 및 공정실적(MES) 현황 열람"},
    {"key": "prod_edit", "label": "MRP 전개·작업지시·공정실적·완료입고", "group": "ERP", "desc": "작업지시 생성, 자재불출, MES 보고 및 완제품 입고"},
    {"key": "qc_view", "label": "품질·검사·NCR·CAPA 조회", "group": "ERP", "desc": "수입/공정/출하 검사, NCR, CAPA 8D 및 계측기 교정 현황 열람"},
    {"key": "qc_edit", "label": "품질검사·NCR·CAPA·교정 처리", "group": "ERP", "desc": "품질검사 등록, NCR 처분, CAPA 조치 및 설계 ECR 승격"},
    {"key": "as_view", "label": "AS·시리얼·보증·RMA 조회", "group": "ERP", "desc": "고객 시리얼 자산, 보증 기간, RMA 접수 및 S-BOM 부품 현황 열람"},
    {"key": "as_edit", "label": "AS 접수·S-BOM 부품출고·유상정산", "group": "ERP", "desc": "시리얼 등록, RMA 수리 부품 출고, 유상 매출확정 및 NCR 연계"},
]
ALL_ASSIGNABLE_PERM_KEYS: list[str] = [p["key"] for p in ASSIGNABLE_PERMISSIONS]
DEFAULT_USER_PERMISSIONS: list[str] = [
    "dashboard",
    "ledger_view",
    "ledger_edit",
    "hr_self",
    "expense",
    "taxrates_view",
    "grants",
    "ai_chat",
    "workflow_use",
    "mdm_view",
    "eng_view",
    "inv_view",
    "purch_view",
    "sales_view",
    "prod_view",
    "qc_view",
    "as_view",
]


def normalize_permissions(perms: list[str] | None) -> list[str]:
    if not perms:
        return []
    selected = {str(p).strip() for p in perms if str(p).strip() in ALL_ASSIGNABLE_PERM_KEYS}
    if "ledger_edit" in selected:
        selected.add("ledger_view")
    if "taxrates_edit" in selected:
        selected.add("taxrates_view")
    if "mdm_edit" in selected:
        selected.add("mdm_view")
    if "eng_edit" in selected:
        selected.add("eng_view")
    if "inv_edit" in selected:
        selected.add("inv_view")
    if "purch_edit" in selected:
        selected.add("purch_view")
    if "sales_edit" in selected:
        selected.add("sales_view")
    if "prod_edit" in selected:
        selected.add("prod_view")
    if "qc_edit" in selected:
        selected.add("qc_view")
    if "as_edit" in selected:
        selected.add("as_view")
    if "hr_admin" in selected:
        selected.add("hr_team")
        selected.add("hr_self")
    if "hr_team" in selected:
        selected.add("hr_self")
    return [k for k in ALL_ASSIGNABLE_PERM_KEYS if k in selected]


def resolve_access_level(db: Session | None, user: User) -> str:
    explicit = (getattr(user, "access_level", "") or "").strip().upper()
    if explicit in {"ADMIN", "USER"}:
        return explicit
    if (user.role or "").strip() in ADMIN_ROLES:
        return "ADMIN"
    if user.email.strip().lower() == "admin@jeolsemiein.local":
        return "ADMIN"
    if db is not None:
        row = db.query(CompanyConfig).filter(CompanyConfig.key == "admin_email").first()
        if row and row.value and user.email.strip().lower() == row.value.strip().lower():
            return "ADMIN"
    return "USER"


def resolve_user_permissions(db: Session | None, user: User) -> list[str]:
    if resolve_access_level(db, user) == "ADMIN":
        return list(ALL_ASSIGNABLE_PERM_KEYS)
    raw = (getattr(user, "permissions_json", "") or "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return normalize_permissions([str(x) for x in parsed])
        except Exception:
            pass
    return list(DEFAULT_USER_PERMISSIONS)


def user_has_permission(db: Session | None, user: User, perm: str) -> bool:
    if resolve_access_level(db, user) == "ADMIN":
        return True
    perms = resolve_user_permissions(db, user)
    if perm in {"payroll_view", "payroll_edit"} and "payroll" in perms:
        return True
    if perm == "hr_self" and ("hr_team" in perms or "hr_admin" in perms):
        return True
    if perm == "hr_team" and "hr_admin" in perms:
        return True
    return perm in perms


class AuthError(Exception):
    """Structured authentication or password-recovery error mapped to HTTP status codes."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def hash_password(password: str, salt: str | None = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000)
    return f"{salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash or "$" not in stored_hash:
        return False
    salt_hex, expected_hex = stored_hash.split("$", 1)
    candidate = hash_password(password, salt_hex).split("$", 1)[1]
    return hmac.compare_digest(candidate, expected_hex)


def create_session_token(user_id: int, email: str) -> str:
    settings = get_settings()
    payload = {"uid": user_id, "email": email, "exp": int(time.time()) + SESSION_TTL_SECONDS}
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(settings.app_secret_key.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_session_token(token: str | None) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    raw, sig = token.rsplit(".", 1)
    settings = get_settings()
    expected = hmac.new(settings.app_secret_key.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def serialize_user(u: User, db: Session | None = None) -> dict[str, Any]:
    level = resolve_access_level(db, u)
    return {
        "id": u.id,
        "email": u.email,
        "name": u.name,
        "role": u.role,
        "roleId": getattr(u, "role_id", "") or "",
        "kind": u.kind,
        "accessLevel": level,
        "isAdmin": level == "ADMIN",
        "permissions": resolve_user_permissions(db, u),
        "color": u.avatar_color or "#0F766E",
        "avatarIcon": u.avatar_icon or "",
        "avatarImg": u.avatar_img or "",
        "hasPassword": bool(u.password_hash),
        "googleLinked": bool(u.google_sub or u.kind in ("개인 Gmail", "Google")),
    }


def _get_or_create_security_state(db: Session, normalized_email: str) -> AuthSecurityState:
    state = db.query(AuthSecurityState).filter(AuthSecurityState.email == normalized_email).first()
    if not state:
        state = AuthSecurityState(email=normalized_email)
        db.add(state)
        db.flush()
    return state


def clear_login_failures(db: Session, email: str) -> None:
    normalized = email.strip().lower()
    if not normalized:
        return
    state = db.query(AuthSecurityState).filter(AuthSecurityState.email == normalized).first()
    if state:
        state.failed_attempts = 0
        state.locked_until = 0


def authenticate_user_with_policy(db: Session, email: str, password: str) -> User:
    """Authenticate user with a 5-attempt consecutive failure lockout policy."""
    normalized = email.strip().lower()
    if not normalized:
        raise AuthError(400, "이메일 주소를 입력하세요.")

    now = int(time.time())
    state = _get_or_create_security_state(db, normalized)
    if state.locked_until > now:
        remain_min = max(1, (state.locked_until - now + 59) // 60)
        raise AuthError(
            429,
            f"비밀번호 5회 오류로 로그인이 {remain_min}분간 일시 잠겼습니다. '비밀번호 찾기 (Gmail)'로 즉시 재설정하거나 Google 로그인을 이용하세요.",
        )
    if state.locked_until and state.locked_until <= now:
        state.failed_attempts = 0
        state.locked_until = 0

    user = db.query(User).filter(User.email == normalized, User.is_active.is_(True)).first()
    if not user or not verify_password(password, user.password_hash):
        state.failed_attempts = min(MAX_PASSWORD_ATTEMPTS, state.failed_attempts + 1)
        attempts_now = state.failed_attempts
        if attempts_now >= MAX_PASSWORD_ATTEMPTS:
            state.locked_until = now + LOCKOUT_SECONDS
            db.commit()
            raise AuthError(
                429,
                "비밀번호 오류 5회 초과로 계정이 15분간 보호 잠금되었습니다. 아래 '비밀번호 찾기 (Gmail)'로 비밀번호를 재설정하세요.",
            )
        db.commit()
        raise AuthError(
            401,
            f"이메일 또는 비밀번호가 일치하지 않습니다. (오류 {attempts_now}/{MAX_PASSWORD_ATTEMPTS}회 — 5회 실패 시 잠금, Gmail로 재설정 가능)",
        )

    state.failed_attempts = 0
    state.locked_until = 0
    db.commit()
    return user


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    try:
        return authenticate_user_with_policy(db, email, password)
    except AuthError:
        return None


def get_gmail_smtp_credentials(db: Session | None) -> dict[str, str]:
    """Resolve Gmail SMTP credentials from .env first, falling back to CompanyConfig."""
    settings = get_settings()
    smtp_user = (settings.smtp_gmail_user or "").strip()
    smtp_app_pw = (settings.smtp_gmail_app_password or "").replace(" ", "").strip()

    if db is not None:
        rows = {
            r.key: r.value
            for r in db.query(CompanyConfig)
            .filter(CompanyConfig.key.in_(["smtp_gmail_user", "smtp_gmail_app_password"]))
            .all()
        }
        smtp_user = smtp_user or str(rows.get("smtp_gmail_user") or "").strip()
        smtp_app_pw = smtp_app_pw or str(rows.get("smtp_gmail_app_password") or "").replace(" ", "").strip()

    return {"user": smtp_user, "app_password": smtp_app_pw}


def send_gmail_reset_email(smtp_user: str, smtp_app_pw: str, to_email: str, user_name: str, code: str) -> None:
    """Send a 6-digit password reset verification code through Gmail STARTTLS SMTP."""
    msg = EmailMessage()
    msg["Subject"] = f"[절세미인] 비밀번호 재설정 인증코드 ({code})"
    msg["From"] = smtp_user
    msg["To"] = to_email
    msg.set_content(
        f"안녕하세요, {user_name}님.\n\n"
        f"절세미인(節稅美人) 계정 비밀번호 재설정 인증코드입니다.\n\n"
        f"  인증코드: {code}\n"
        f"  유효시간: 10분\n\n"
        f"로그인 화면의 '비밀번호 찾기 (Gmail)' 입력란에 위 6자리 숫자를 입력해 새 비밀번호를 설정하세요.\n"
        f"본인이 요청하지 않으셨다면 이 메일을 무시해 주세요.\n\n"
        f"--\n"
        f"Jeolsemiein Tax & Accounting ERP\n"
        f"Verification Code: {code} (valid for 10 minutes)\n"
    )
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=15) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(smtp_user, smtp_app_pw)
        smtp.send_message(msg)


def request_password_reset(db: Session, email: str, is_loopback: bool = False) -> dict[str, Any]:
    """Generate and deliver a 6-digit password reset code via Gmail SMTP (or local console on loopback)."""
    normalized = email.strip().lower()
    if not normalized:
        raise AuthError(400, "비밀번호를 재설정할 이메일 주소를 입력하세요.")

    user = db.query(User).filter(User.email == normalized, User.is_active.is_(True)).first()
    if not user:
        raise AuthError(404, "등록되지 않은 이메일 계정입니다. 이메일 주소를 확인하거나 새 계정을 등록하세요.")

    code = f"{secrets.randbelow(900_000) + 100_000}"
    state = _get_or_create_security_state(db, normalized)
    state.reset_code_hash = hash_password(code)
    state.reset_expires_at = int(time.time()) + RESET_CODE_TTL_SECONDS
    state.reset_attempts = 0
    db.commit()

    creds = get_gmail_smtp_credentials(db)
    if creds["user"] and creds["app_password"]:
        try:
            send_gmail_reset_email(creds["user"], creds["app_password"], user.email, user.name, code)
        except (smtplib.SMTPException, OSError) as exc:
            raise AuthError(
                502,
                f"Gmail 발송에 실패했습니다. 설정 탭 또는 .env의 Gmail 주소와 16자리 앱 비밀번호를 확인하세요. ({exc.__class__.__name__})",
            ) from exc
        return {
            "ok": True,
            "delivery": "gmail",
            "message": f"{user.email} 주소로 Gmail 6자리 인증코드를 발송했습니다. (유효시간 10분)",
        }

    if is_loopback:
        print(f"[Jeolsemiein Local Recovery] Password reset code for {user.email}: {code} (valid 10m)", flush=True)
        return {
            "ok": True,
            "delivery": "local_console",
            "message": "Gmail 발송 계정이 아직 미설정되어 로컬 서버 콘솔(터미널 창)에 6자리 인증코드를 출력했습니다. 실제 Gmail 발송은 설정 탭 또는 .env에 Gmail 앱 비밀번호를 등록하세요.",
        }

    raise AuthError(
        400,
        "서버에 Gmail 발송 설정(SMTP_GMAIL_USER / 앱 비밀번호)이 등록되지 않았습니다. 관리자에게 문의하거나 서버 PC에서 재설정하세요.",
    )


def confirm_password_reset(db: Session, email: str, code: str, new_password: str) -> User:
    """Verify the 6-digit code (max 5 attempts) and update the user password while clearing lockout."""
    normalized = email.strip().lower()
    clean_code = code.strip()
    user = db.query(User).filter(User.email == normalized, User.is_active.is_(True)).first()
    if not user:
        raise AuthError(404, "등록되지 않은 이메일 계정입니다.")

    state = _get_or_create_security_state(db, normalized)
    now = int(time.time())
    if not state.reset_code_hash or state.reset_expires_at < now:
        raise AuthError(400, "인증코드가 만료되었거나 요청 내역이 없습니다. 인증코드를 다시 발송해 주세요.")

    if state.reset_attempts >= MAX_PASSWORD_ATTEMPTS:
        state.reset_code_hash = ""
        db.commit()
        raise AuthError(429, "인증코드 입력 오류 5회 초과로 코드가 무효화되었습니다. 인증코드를 다시 발송해 주세요.")

    if not verify_password(clean_code, state.reset_code_hash):
        state.reset_attempts += 1
        attempts_now = state.reset_attempts
        if attempts_now >= MAX_PASSWORD_ATTEMPTS:
            state.reset_code_hash = ""
            db.commit()
            raise AuthError(429, "인증코드 오류 5회 초과로 코드가 무효화되었습니다. 새 인증코드를 발송해 주세요.")
        db.commit()
        raise AuthError(401, f"인증코드가 일치하지 않습니다. (오류 {attempts_now}/{MAX_PASSWORD_ATTEMPTS}회)")

    user.password_hash = hash_password(new_password)
    state.failed_attempts = 0
    state.locked_until = 0
    state.reset_code_hash = ""
    state.reset_expires_at = 0
    state.reset_attempts = 0
    db.commit()
    db.refresh(user)
    return user


def create_oauth_state(popup: bool = False) -> str:
    settings = get_settings()
    ts = str(int(time.time()))
    nonce = f"p_{secrets.token_hex(8)}" if popup else secrets.token_urlsafe(12)
    body = f"{ts}.{nonce}"
    sig = hmac.new(settings.app_secret_key.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{body}.{sig}"


def parse_oauth_state(state: str | None) -> tuple[bool, bool]:
    if not state or state.count(".") != 2:
        return False, False
    ts_str, nonce, sig = state.split(".")
    is_popup = nonce.startswith("p_")
    settings = get_settings()
    expected = hmac.new(
        settings.app_secret_key.encode("utf-8"), f"{ts_str}.{nonce}".encode("utf-8"), hashlib.sha256
    ).hexdigest()[:24]
    if not hmac.compare_digest(sig, expected):
        return False, is_popup
    try:
        return abs(int(time.time()) - int(ts_str)) <= 600, is_popup
    except ValueError:
        return False, is_popup


def verify_oauth_state(state: str | None) -> bool:
    valid, _ = parse_oauth_state(state)
    return valid


def get_google_oauth_credentials(db: Session | None, default_redirect_uri: str = "") -> dict[str, str]:
    settings = get_settings()
    cid = (settings.google_client_id or "").strip()
    csec = (settings.google_client_secret or "").strip()
    ruri = (settings.google_redirect_uri or "").strip()

    if db is not None:
        rows = {
            r.key: r.value
            for r in db.query(CompanyConfig)
            .filter(CompanyConfig.key.in_(["google_client_id", "google_client_secret", "google_redirect_uri"]))
            .all()
        }
        cid = cid or str(rows.get("google_client_id") or "").strip()
        csec = csec or str(rows.get("google_client_secret") or "").strip()
        ruri = ruri or str(rows.get("google_redirect_uri") or "").strip()

    return {
        "client_id": cid,
        "client_secret": csec,
        "redirect_uri": ruri or default_redirect_uri or "http://localhost:8000/api/auth/google/callback",
    }


def bind_google_admin_email(db: Session, email: str) -> None:
    """Bind primary company admin_email to the signed-in Google account when still unset/default."""
    normalized = email.strip().lower()
    if not normalized:
        return
    row = db.query(CompanyConfig).filter(CompanyConfig.key == "admin_email").first()
    if not row:
        db.add(CompanyConfig(key="admin_email", value=normalized, description="주간 브리핑·승인 알림 이메일"))
    elif not row.value or row.value == "admin@jeolsemiein.local":
        row.value = normalized


def build_google_auth_url(db: Session | None = None, default_redirect_uri: str = "", popup: bool = False) -> str | None:
    creds = get_google_oauth_credentials(db, default_redirect_uri=default_redirect_uri)
    if not creds["client_id"] or not creds["client_secret"]:
        return None
    params = {
        "client_id": creds["client_id"],
        "redirect_uri": creds["redirect_uri"],
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "online",
        "prompt": "select_account",
        "state": create_oauth_state(popup=popup),
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)


async def exchange_google_code(db: Session, code: str, default_redirect_uri: str = "") -> User:
    creds = get_google_oauth_credentials(db, default_redirect_uri=default_redirect_uri)
    if not creds["client_id"] or not creds["client_secret"]:
        raise ValueError("Google OAuth Client ID or Secret is not configured.")
    async with httpx.AsyncClient(timeout=15.0) as client:
        token_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": creds["client_id"],
                "client_secret": creds["client_secret"],
                "redirect_uri": creds["redirect_uri"],
                "grant_type": "authorization_code",
            },
        )
        token_resp.raise_for_status()
        access_token = token_resp.json()["access_token"]
        info_resp = await client.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        info_resp.raise_for_status()
        info = info_resp.json()

    email = str(info.get("email", "")).strip().lower()
    if not email:
        raise ValueError("Google profile did not include an email address.")
    name = str(info.get("name") or email.split("@")[0])
    sub = str(info.get("sub", ""))
    picture = str(info.get("picture", ""))

    user = db.query(User).filter(User.email == email).first()
    if not user:
        kind = "개인 Gmail" if email.endswith("@gmail.com") else "Google"
        # 처음 쓰는 회사(활성 관리자 없음)의 첫 계정만 관리자로 만들고, 그 뒤 새 Google 계정은 일반 권한으로 만든다
        has_admin = any(resolve_access_level(db, u) == "ADMIN" for u in db.query(User).filter(User.is_active.is_(True)).all())
        user = User(
            email=email,
            name=name,
            role="대표자" if not has_admin else "경리담당",
            kind=kind,
            password_hash="",
            avatar_color="#0F766E",
            avatar_img=picture,
            google_sub=sub,
            is_active=True,
            access_level="" if not has_admin else "USER",
            permissions_json="" if not has_admin else json.dumps(DEFAULT_USER_PERMISSIONS, ensure_ascii=False),
        )
        db.add(user)
    else:
        if sub:
            user.google_sub = sub
        if picture and not user.avatar_img:
            user.avatar_img = picture
    clear_login_failures(db, email)
    bind_google_admin_email(db, email)
    db.commit()
    db.refresh(user)
    return user
