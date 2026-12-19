"""FastAPI REST API routes for Jeolsemiein ERP."""

from __future__ import annotations

import hmac
import json
import os
import re
import signal
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Cookie, Depends, File, Form, Header, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings, mask_secret
from app.database import check_db_health, get_db, get_engine
from app.models import (
    AiChatSession,
    CompanyConfig,
    ConfigTaxRate,
    ErpAsAsset,
    ErpAsTicket,
    ErpAttendanceLog,
    ErpBomBaseline,
    ErpBomOccurrence,
    ErpCapaAction,
    ErpCurrencyRate,
    ErpDepartment,
    ErpEcoChangeOrder,
    ErpItem,
    ErpJobRole,
    ErpNcrReport,
    ErpPartner,
    ErpPeriodLock,
    ErpPlmSyncOutbox,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpStockLot,
    ErpUserIdentityMap,
    ErpWorkflowBlueprint,
    ErpWorkflowCase,
    ErpWorkflowVersion,
    ErpWorkOrder,
    GrantMatched,
    MasterEmployee,
    TxLedger,
    ErpArPayment,
    ErpApPayment,
    User,
)
from app.services.plm_bridge_service import (
    dispatch_pending_outbox_events,
    get_or_create_binding,
    receive_techmentor_handoff,
    retry_outbox_event,
    serialize_binding,
    serialize_outbox,
    test_techmentor_connection,
    verify_plm_signature,
)
from app.services.workflow_service import (
    WorkflowConflictError,
    act_on_task,
    build_workflow_radar,
    create_blueprint,
    create_workflow_case,
    delete_blueprint,
    delete_completed_workflow_admin,
    evaluate_case_detail,
    insert_case_adhoc_node,
    is_workflow_case_visible,
    list_blueprints,
    list_completed_workflows,
    list_workflow_directory,
    publish_blueprint,
    remove_case_node,
    resubmit_workflow_case,
    retire_blueprint,
    return_case_to_node,
    update_blueprint_draft,
    update_completed_workflow_admin,
)
from app.services.bom_service import (
    compare_baselines,
    create_bom_baseline,
    create_eco_order,
    derive_view_baseline,
    get_engineering_overview,
    release_eco_order,
    run_change_impact,
    sync_bom_with_techmentor,
)
from app.services.inventory_service import (
    approve_transfer_order,
    batch_import_inventory_txns,
    create_transfer_order,
    create_warehouse_bin,
    generate_auto_prs_for_shortages,
    get_inventory_overview,
    list_transfer_orders,
    list_warehouse_bins,
    process_barcode_scan,
    receive_transfer_order,
    record_inventory_txn,
    ship_transfer_order,
    trace_lot,
)
from app.services.purchasing_service import (
    create_purchase_order,
    create_purchase_request,
    get_purchasing_overview,
    match_po_invoice_3way,
    receive_purchase_order,
)
from app.services.sales_service import (
    approve_so_credit_hold,
    bill_sales_order,
    create_sales_order,
    create_sales_quote,
    get_sales_overview,
    record_ar_payment,
    ship_sales_order,
)
from app.services.production_service import (
    complete_work_order,
    create_prs_from_mrp,
    create_work_order,
    execute_mrp_planned_orders,
    get_production_overview,
    issue_work_order_materials,
    list_mrp_runs,
    list_wo_routing_steps,
    process_pop_terminal_action,
    record_mes_progress,
    run_mrp_explosion,
    run_multilevel_mrp_pegging,
)
from app.services.finance_connector_service import (
    cancel_etax_invoice,
    get_connector_hub,
    issue_etax_invoice,
    process_payment_batch,
    create_payment_transfer_batch,
    sync_external_transactions,
    test_connector,
    update_connector_config,
)
from app.services.consolidation_service import (
    auto_detect_intercompany_eliminations,
    create_elimination_entry,
    delete_elimination_entry,
    delete_legal_entity,
    get_consolidated_statements,
    list_eliminations,
    list_legal_entities,
    upsert_legal_entity,
)
from app.services.smart_intake_service import (
    apply_doc_template,
    bulk_action_ledger,
    bulk_paste_ledger,
    bulk_paste_orders,
    commit_smart_intake,
    create_doc_template,
    delete_doc_template,
    list_doc_templates,
    parse_smart_intake,
)
from app.services.enterprise_ops_v5_service import (
    bulk_action_expense_claims,
    check_budget_status,
    create_expense_claim,
    create_leave_request,
    decide_expense_claim,
    decide_leave_request,
    delete_budget,
    delete_expense_claim,
    delete_project,
    get_hr_attendance_overview,
    list_budgets_bva,
    list_expense_claims,
    list_projects_pnl,
    update_expense_claim,
    upsert_attendance_log,
    upsert_budget,
    upsert_project,
)
from app.services.closing_dispatch_service import (
    compute_fx_revaluation,
    dispatch_erp_document,
    get_closing_cockpit,
    list_doc_dispatches,
    post_fx_revaluation_to_ledger,
    preview_doc_dispatch,
)
from app.services.ai_analytics_v5_service import (
    detect_enterprise_anomalies,
    run_what_if_simulation,
)
from app.services.expense_v6_service import (
    commit_expense_batch,
    delete_expense_card,
    import_card_statement_batch,
    list_expense_batches,
    list_expense_cards,
    mark_expense_reimbursed,
    update_expense_batch,
    upsert_expense_card,
)
from app.services.hr_org_role_service import (
    create_department,
    create_job_role,
    delete_department,
    delete_job_role,
    ensure_default_job_roles_and_departments,
    get_hr_overview,
    list_departments,
    list_job_roles,
    update_department,
    update_job_role,
)
from app.services.hr_profile_doc_service import (
    create_hr_appointment,
    delete_hr_appointment,
    delete_hr_document,
    get_employee_hr_profile,
    issue_hr_document,
    list_hr_appointments,
    list_hr_documents,
    sign_hr_document,
    update_employee_hr_profile,
)
from app.services.hr_time_52h_service import (
    decide_hr_leave_scoped,
    decide_overtime_request,
    get_hr_time_52h_overview,
    record_clock_in,
    record_clock_out,
    record_leave_promotion_notices,
    submit_hr_leave_scoped,
    submit_overtime_request,
    upsert_manual_punch,
)
from app.services.hr_retire_guard_service import (
    post_severance_accrual,
    complete_insurance_task,
    get_hr_compliance_overview,
    get_retirement_simulation,
)
from app.services.hr_talent_service import (
    add_training,
    apply_bonus_recommendation,
    approve_evaluation,
    delete_training,
    get_bonus_recommendation,
    list_evaluations,
    list_trainings,
    save_evaluation_goals,
    submit_lead_evaluation,
    submit_self_evaluation,
)
from app.services.quality_service import (
    calibrate_gauge,
    create_capa_from_ncr,
    create_ncr_report,
    dispose_ncr,
    escalate_ncr_to_ecr,
    get_quality_overview,
    record_qc_inspection,
    update_capa_progress,
)
from app.services.as_service import (
    bill_as_ticket,
    consume_as_parts,
    create_as_ticket,
    escalate_ticket_to_ncr,
    get_as_overview,
    register_as_asset,
)
from app.services.erp_ai_search_service import (
    build_erp_ai_intelligence,
    global_erp_search,
)
from app.services.erp_doc_service import (
    cancel_purchase_order,
    cancel_sales_order,
    cancel_sales_quote,
    cancel_work_order,
    get_document_flow,
    get_picker_catalog,
)
from app.services.erp_finance_ops_service import (
    create_fixed_asset,
    create_return_order,
    get_13week_cashflow,
    get_ap_overview,
    get_monthly_stock_ledger,
    get_vendor_scorecard,
    list_fixed_assets,
    list_return_orders,
    list_stock_counts,
    post_monthly_depreciation,
    record_ap_payment,
    record_stock_count,
    upsert_vendor_price_list,
)
from app.services.erp_mfg_ops_service import (
    add_bom_occurrence,
    add_qc_spec_measurements,
    clone_baseline_to_draft,
    complete_as_pm_schedule,
    complete_subcontract_order,
    create_as_pm_schedule,
    create_qc_spec,
    create_subcontract_order,
    delete_bom_occurrence,
    delete_qc_spec,
    export_bom_csv,
    get_production_schedule_crp,
    get_quality_analytics,
    get_serial_lifecycle_timeline,
    import_bom_from_bytes,
    issue_subcontract_materials,
    list_as_pm_schedules,
    list_subcontract_orders,
    update_bom_occurrence,
)
from app.services.erp_crud_service import (
    build_erp_data_alerts,
    delete_as_pm_schedule,
    delete_fixed_asset,
    delete_purchase_order,
    delete_sales_order,
    delete_sales_quote,
    delete_subcontract_order,
    delete_work_order,
    duplicate_purchase_order,
    duplicate_sales_order,
    quick_create_item,
    quick_create_partner,
    quick_update_item,
    quick_update_partner,
    sync_item_name_references,
    sync_partner_name_references,
    update_as_pm_schedule,
    update_fixed_asset,
    update_purchase_order,
    update_sales_order,
    update_sales_quote,
    update_work_order,
)
from app.services.erp_doc_import_service import (
    build_sample_csv,
    commit_erp_doc_import,
    preview_erp_doc_import,
    remap_erp_doc_import,
)
from app.services.erp_enterprise_ops_service import (
    delete_customer_price,
    get_export_doc_payload,
    get_inventory_aging_analysis,
    get_unified_notifications,
    list_audit_logs,
    list_customer_prices,
    lookup_customer_price,
    record_audit_log,
    upsert_customer_price,
)
from app.services.auth_service import (
    ADMIN_ROLES,
    ASSIGNABLE_PERMISSIONS,
    DEFAULT_USER_PERMISSIONS,
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    AuthError,
    authenticate_user_with_policy,
    bind_google_admin_email,
    build_google_auth_url,
    clear_login_failures,
    confirm_password_reset,
    create_session_token,
    exchange_google_code,
    get_gmail_smtp_credentials,
    get_google_oauth_credentials,
    hash_password,
    normalize_permissions,
    parse_oauth_state,
    request_password_reset,
    resolve_access_level,
    resolve_user_permissions,
    serialize_user,
    user_has_permission,
    verify_password,
    verify_session_token,
)
from app.services.ledger_service import (
    add_ledger_entry,
    classify_pending_transactions,
    import_csv_transactions,
    import_ledger_file,
    ledger_lock_reason,
    serialize_ledger_row,
    update_ledger_entry,
)
from app.services.expense_compliance_v6_service import (
    create_trip_settlement,
    create_vehicle_log,
    delete_trip_settlement,
    delete_vehicle_log,
    evaluate_expense_tax_risks,
    execute_reimburse_batch,
    list_reimburse_batches,
    list_trip_settlements,
    list_vehicle_logs,
    submit_trip_to_expense_claim,
)
from app.services.expense_ocr_service import (
    get_receipt_file_for_user,
    reparse_receipt_item,
    scan_receipt_images_to_batch,
)
from app.services.expense_pdf_service import (
    scan_pdf_statement_to_batch,
    split_expense_batch_row,
)
from app.services.grant_service import (
    get_grant_sync_meta,
    load_grant_detail_map,
    normalize_optional_region,
    serialize_grant,
    sync_grants_for_company,
)
from app.services.llm_router import answer_jeolse_ai, build_live_ledger_ai_context, test_jeolse_ai_connection
from app.services.payroll_service import calculate_monthly_payroll_settlement, simulate_year_end_bonus
from app.services.rate_service import add_active_rate, approve_draft_rate, serialize_rate

router = APIRouter(prefix="/api")


def get_current_user(
    jeolsemiein_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> User:
    payload = verify_session_token(jeolsemiein_session)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="로그인이 필요합니다.")
    user = db.query(User).filter(User.id == payload.get("uid"), User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="유효하지 않은 계정입니다.")
    return user


class LoginRequest(BaseModel):
    email: str
    password: str
    remember: bool = True


class RegisterRequest(BaseModel):
    email: str
    password: str = Field(min_length=4)
    name: str
    role: str = "대표자"


class ProfilePatchRequest(BaseModel):
    name: str | None = None
    avatarColor: str | None = None
    avatarIcon: str | None = None
    avatarImg: str | None = None


class CompanyPatchRequest(BaseModel):
    name: str | None = None
    logoImg: str | None = None
    bizType: Literal["CORP", "INDIVIDUAL"] | None = None
    vatType: Literal["GENERAL", "SIMPLIFIED", "EXEMPT"] | None = None
    isSme: bool | None = None
    targetOpMarginPct: float | None = Field(default=None, gt=0, le=100)
    vehicleCount: int | None = Field(default=None, ge=0, le=500)
    vehicleLogWritten: bool | None = None
    businessCode: str | None = None
    mainProducts: str | None = None
    businessField: str | None = None
    companyStage: str | None = None
    certifications: str | None = None
    region: str | None = None
    hqRegion: str | None = None
    labRegion: str | None = None
    factoryRegion: str | None = None
    bizinfoApiKey: str | None = None
    adminEmail: str | None = None
    insSizeTier: str | None = None
    iaciRatePct: float | None = None
    otPremiumPolicy: str | None = None


class LedgerCreateRequest(BaseModel):
    date: str
    evidence: str
    type: Literal["매출", "매입", "비용", "경비", "매출취소", "매입취소"]
    vendor: str
    desc: str = ""
    supply: int
    vat: int
    acct: str = "관리비"
    deduct: Literal["Y", "N", "y", "n"] = "Y"
    entityCode: str = "HQ"
    counterpartyEntityCode: str = ""
    isIntercompany: bool = False
    projectCode: str = ""
    vehicleNo: str = ""


class LedgerPatchRequest(BaseModel):
    date: str | None = None
    evidence: str | None = None
    type: Literal["매출", "매입", "비용", "경비", "매출취소", "매입취소"] | None = None
    vendor: str | None = None
    desc: str | None = None
    supply: int | None = None
    vat: int | None = None
    acct: str | None = None
    deduct: Literal["Y", "N", "y", "n"] | None = None
    confirmed: Literal["Y", "N", "y", "n"] | None = None
    projectCode: str | None = None
    vehicleNo: str | None = None


class CsvImportRequest(BaseModel):
    csvText: str
    sourceType: str = "HOMETAX"


class EmployeeCreateRequest(BaseModel):
    name: str
    rawType: Literal["REGULAR", "EXECUTIVE", "CORP_CEO", "SOLE_OWNER", "CONTRACT"] = "REGULAR"
    youth: Literal["Y", "N", "y", "n"] = "N"
    dep: int = Field(default=1, ge=1, le=20)
    base: int = Field(ge=0)
    meal: int = Field(ge=0, default=200000)
    carAllowance: int = Field(ge=0, default=0)
    childcareAllowance: int = Field(ge=0, default=0)
    childcareKids: int = Field(ge=0, le=10, default=1)
    researchAllowance: int = Field(ge=0, default=0)
    customBonus: int = Field(ge=0, default=0)
    hireDate: str = ""
    resignDate: str = ""


class EmployeeUpdateRequest(BaseModel):
    name: str
    rawType: Literal["REGULAR", "EXECUTIVE", "CORP_CEO", "SOLE_OWNER", "CONTRACT"] = "REGULAR"
    youth: Literal["Y", "N", "y", "n"] = "N"
    dep: int = Field(default=1, ge=1, le=20)
    base: int = Field(ge=0)
    meal: int = Field(ge=0, default=200000)
    carAllowance: int = Field(ge=0, default=0)
    childcareAllowance: int = Field(ge=0, default=0)
    childcareKids: int = Field(ge=0, le=10, default=1)
    researchAllowance: int = Field(ge=0, default=0)
    customBonus: int = Field(ge=0, default=0)
    hireDate: str = ""
    resignDate: str = ""


class BonusScheduleRequest(BaseModel):
    month: int = Field(ge=1, le=12)
    mode: Literal["PROPORTIONAL", "EQUAL", "STAFF_ONLY", "INDIVIDUAL"] = "PROPORTIONAL"
    total: int = Field(ge=0, default=0)


class PayrollPostLedgerRequest(BaseModel):
    year: int = Field(ge=2020, le=2100)
    month: int = Field(ge=1, le=12)
    bonusMode: Literal["PROPORTIONAL", "EQUAL", "STAFF_ONLY", "INDIVIDUAL"] = "PROPORTIONAL"
    bonusTotal: int = Field(ge=0, default=0)


class PayrollPostYearRequest(BaseModel):
    year: int = Field(ge=2020, le=2100)
    # 이미 결산 반영한 달도 현재 인사 기준으로 다시 계산할지 (기본: 건드리지 않음)
    overwrite: bool = False


class BonusSimRequest(BaseModel):
    bonusTotal: int = Field(ge=0)
    distributionMode: str = "PROPORTIONAL"
    targetHeadCount: int = Field(ge=1, default=20)
    profitBefore: int = Field(ge=0, default=0)


class GrantPatchRequest(BaseModel):
    apply: bool


class RateCreateRequest(BaseModel):
    id: str
    cat: str
    effFrom: str
    val: str
    basis: str
    rateValue: float = Field(default=0.0, ge=0.0)


class AiChatRequest(BaseModel):
    question: str
    context: dict[str, Any] = {}
    aiConfig: dict[str, Any] = {}
    history: list[dict[str, str]] = []
    sessionId: str | None = None


class AiSettingsPatchRequest(BaseModel):
    provider: str | None = None
    fallback: str | None = None
    model: str | None = None
    fallbackModel: str | None = None
    endpoint: str | None = None
    keys: dict[str, str] | None = None
    clearKeys: list[str] | None = None


class GoogleOAuthConfigRequest(BaseModel):
    clientId: str = ""
    clientSecret: str = ""
    redirectUri: str = ""


class GoogleQuickLoginRequest(BaseModel):
    email: str
    name: str = ""


class GmailSmtpConfigRequest(BaseModel):
    smtpUser: str = ""
    smtpAppPassword: str = ""


class PasswordResetRequest(BaseModel):
    email: str


class PasswordResetConfirmRequest(BaseModel):
    email: str
    code: str = Field(min_length=4, max_length=12)
    newPassword: str = Field(min_length=4)


class PasswordChangeRequest(BaseModel):
    currentPassword: str = ""
    newPassword: str = Field(min_length=4)


class AdminUserCreateRequest(BaseModel):
    email: str
    name: str
    role: str = "경리담당"
    password: str = Field(min_length=4)
    accessLevel: Literal["ADMIN", "USER"] | None = None
    permissions: list[str] | None = None
    # 연결할 임직원 사번 (외부 세무사처럼 임직원이 아닌 계정은 비움)
    empId: str | None = None


class AdminUserPatchRequest(BaseModel):
    name: str | None = None
    role: str | None = None
    isActive: bool | None = None
    newPassword: str | None = Field(default=None, min_length=4)
    accessLevel: Literal["ADMIN", "USER"] | None = None
    permissions: list[str] | None = None
    # "" 이면 연결 해제, None 이면 그대로
    empId: str | None = None


def _google_popup_html(ok: bool, error: str = "") -> HTMLResponse:
    payload = json.dumps({"type": "jeolsemiein-google-auth", "ok": ok, "error": error}, ensure_ascii=False)
    fallback_url = "/" if ok else "/?google_error=" + quote(error or "google_auth_failed")
    html = (
        "<!doctype html><html lang='ko'><head><meta charset='utf-8'><title>Google 로그인</title></head>"
        "<body style='font-family:sans-serif;background:#121316;color:#f8fafc;display:flex;align-items:center;"
        "justify-content:center;height:100vh;margin:0'>"
        "<p>Google 인증 처리 중입니다...</p>"
        f"<script>try{{if(window.opener){{window.opener.postMessage({payload},window.location.origin);window.close();}}"
        f"else{{window.location.replace({json.dumps(fallback_url)});}}}}catch(e){{window.location.replace({json.dumps(fallback_url)});}}</script>"
        "</body></html>"
    )
    return HTMLResponse(content=html)


def _set_session_cookie(response: Response, token: str, remember: bool = True) -> None:
    kwargs: dict[str, Any] = {
        "key": SESSION_COOKIE_NAME,
        "value": token,
        "httponly": True,
        "samesite": "lax",
        "path": "/",
    }
    if remember:
        kwargs["max_age"] = SESSION_TTL_SECONDS
    response.set_cookie(**kwargs)


@router.get("/health")
def health_check():
    ok, detail = check_db_health()
    return {"status": "ok" if ok else "error", "database": detail}


def _derive_google_redirect_uri(request: Request) -> str:
    return f"{str(request.base_url).rstrip('/')}/api/auth/google/callback"


@router.get("/auth/google/status")
def google_oauth_status(request: Request, db: Session = Depends(get_db)):
    creds = get_google_oauth_credentials(db, default_redirect_uri=_derive_google_redirect_uri(request))
    return {
        "enabled": bool(creds["client_id"] and creds["client_secret"]),
        "redirectUri": creds["redirect_uri"],
    }


@router.put("/auth/google/config")
def save_google_oauth_config(
    req: GoogleOAuthConfigRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, _user)
    updates = {
        "google_client_id": req.clientId.strip(),
        "google_redirect_uri": req.redirectUri.strip(),
    }
    secret = req.clientSecret.strip()
    if secret and "****" not in secret:
        updates["google_client_secret"] = secret
    for k, v in updates.items():
        row = db.query(CompanyConfig).filter(CompanyConfig.key == k).first()
        if row:
            row.value = v
        else:
            db.add(CompanyConfig(key=k, value=v, description=k))
    db.commit()
    creds = get_google_oauth_credentials(db)
    return {
        "enabled": bool(creds["client_id"] and creds["client_secret"]),
        "clientId": creds["client_id"],
        "maskedClientSecret": mask_secret(creds["client_secret"]),
    }


@router.get("/auth/google/start")
def google_oauth_start(
    request: Request,
    popup: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    url = build_google_auth_url(db, default_redirect_uri=_derive_google_redirect_uri(request), popup=popup)
    if not url:
        err_msg = "GOOGLE_CLIENT_ID가 설정되지 않았습니다. 로그인 후 설정 탭 또는 .env에서 등록하세요."
        if popup:
            return _google_popup_html(False, err_msg)
        return RedirectResponse(url="/?google_error=" + quote(err_msg))
    return RedirectResponse(url=url)


@router.post("/auth/google/quick-login")
def google_quick_login(
    req: GoogleQuickLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    creds = get_google_oauth_credentials(db)
    if creds["client_id"] and creds["client_secret"]:
        raise HTTPException(
            status_code=400,
            detail="Google OAuth가 이미 활성화되어 있습니다. 'Sign in with Google' OAuth 인증을 사용하세요.",
        )

    email = req.email.strip().lower()
    if "@" not in email or not email.split("@", 1)[0] or "." not in email.split("@", 1)[1]:
        raise HTTPException(status_code=400, detail="올바른 Gmail 또는 이메일 주소를 입력하세요.")

    user = db.query(User).filter(User.email == email).first()
    if user:
        if not user.is_active:
            raise HTTPException(status_code=403, detail="비활성화된 계정입니다.")
        if user.password_hash:
            raise HTTPException(
                status_code=409,
                detail="이미 비밀번호가 설정된 계정입니다. 일반 로그인 또는 '비밀번호 찾기 (Gmail)'를 이용하세요.",
            )
    else:
        user = User(
            email=email,
            name=req.name.strip() or email.split("@")[0],
            role="대표자",
            kind=("개인 Gmail" if email.endswith("@gmail.com") else "Google"),
            password_hash="",
            avatar_color="#0F766E",
            is_active=True,
        )
        db.add(user)
        db.flush()

    bind_google_admin_email(db, user.email)
    db.commit()
    db.refresh(user)

    token = create_session_token(user.id, user.email)
    _set_session_cookie(response, token, remember=True)
    return {"user": serialize_user(user, db)}


@router.get("/auth/google/callback")
async def google_oauth_callback(
    request: Request,
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    valid, is_popup = parse_oauth_state(state)
    if error:
        return _google_popup_html(False, error) if is_popup else RedirectResponse(url="/?google_error=" + quote(error))
    if not code or not valid:
        return (
            _google_popup_html(False, "invalid_oauth_state")
            if is_popup
            else RedirectResponse(url="/?google_error=" + quote("invalid_oauth_state"))
        )
    try:
        user = await exchange_google_code(db, code, default_redirect_uri=_derive_google_redirect_uri(request))
    except Exception:
        return (
            _google_popup_html(False, "google_token_exchange_failed")
            if is_popup
            else RedirectResponse(url="/?google_error=" + quote("google_token_exchange_failed"))
        )
    token = create_session_token(user.id, user.email)
    resp: Response = _google_popup_html(True) if is_popup else RedirectResponse(url="/")
    _set_session_cookie(resp, token, remember=True)
    return resp


@router.get("/auth/me")
def get_me(
    jeolsemiein_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    payload = verify_session_token(jeolsemiein_session)
    if not payload:
        return {"authenticated": False, "user": None}
    user = db.query(User).filter(User.id == payload.get("uid"), User.is_active.is_(True)).first()
    if not user:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": serialize_user(user, db)}


@router.post("/auth/login")
def login(req: LoginRequest, response: Response, db: Session = Depends(get_db)):
    try:
        user = authenticate_user_with_policy(db, req.email, req.password)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    token = create_session_token(user.id, user.email)
    _set_session_cookie(response, token, remember=req.remember)
    return {"user": serialize_user(user, db)}


@router.get("/auth/password-reset/status")
def password_reset_status(db: Session = Depends(get_db)):
    creds = get_gmail_smtp_credentials(db)
    return {
        "gmailConfigured": bool(creds["user"] and creds["app_password"]),
        "smtpUser": creds["user"],
    }


@router.put("/auth/smtp/config")
def save_gmail_smtp_config(
    req: GmailSmtpConfigRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, _user)
    updates = {"smtp_gmail_user": req.smtpUser.strip()}
    app_pw = req.smtpAppPassword.replace(" ", "").strip()
    if app_pw and "****" not in app_pw:
        updates["smtp_gmail_app_password"] = app_pw
    for k, v in updates.items():
        row = db.query(CompanyConfig).filter(CompanyConfig.key == k).first()
        if row:
            row.value = v
        else:
            db.add(CompanyConfig(key=k, value=v, description=k))
    db.commit()
    creds = get_gmail_smtp_credentials(db)
    return {
        "enabled": bool(creds["user"] and creds["app_password"]),
        "smtpUser": creds["user"],
        "maskedAppPassword": mask_secret(creds["app_password"]),
    }


@router.post("/auth/password-reset/request")
def password_reset_request(req: PasswordResetRequest, request: Request, db: Session = Depends(get_db)):
    client_host = (request.client.host if request.client else "").strip().lower()
    is_loopback = client_host in {"127.0.0.1", "::1", "localhost", "testclient"}
    try:
        return request_password_reset(db, req.email, is_loopback=is_loopback)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post("/auth/password-reset/confirm")
def password_reset_confirm(req: PasswordResetConfirmRequest, response: Response, db: Session = Depends(get_db)):
    try:
        user = confirm_password_reset(db, req.email, req.code, req.newPassword)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    token = create_session_token(user.id, user.email)
    _set_session_cookie(response, token, remember=True)
    return {
        "ok": True,
        "user": serialize_user(user, db),
        "message": "비밀번호가 재설정되어 자동 로그인되었습니다.",
    }


@router.post("/auth/register")
def register(req: RegisterRequest, response: Response, db: Session = Depends(get_db)):
    email = req.email.strip().lower()
    if "@" not in email or not email.split("@", 1)[0] or "." not in email.split("@", 1)[1]:
        raise HTTPException(status_code=400, detail="올바른 이메일 주소를 입력하세요.")
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        if existing.password_hash:
            raise HTTPException(
                status_code=409,
                detail="이미 비밀번호가 등록된 이메일 계정입니다. 로그인하거나 '비밀번호 찾기 (Gmail)'를 이용하세요.",
            )
        # Google로 로그인해 온 계정이나 잠긴 계정(퇴사 등)은 이메일만 알면 가로챌 수 있으므로 여기서 비밀번호를 정할 수 없다
        if existing.google_sub or not existing.is_active:
            raise HTTPException(
                status_code=409,
                detail="이미 등록된 계정입니다. Google 로그인을 이용하거나 관리자에게 비밀번호 설정을 요청하세요.",
            )
        existing.password_hash = hash_password(req.password)
        existing.name = req.name.strip() or existing.name
        # 관리자가 미리 등록한 계정의 직책·권한은 가입자가 바꿀 수 없다
        existing.is_active = True
        clear_login_failures(db, email)
        db.commit()
        db.refresh(existing)
        token = create_session_token(existing.id, existing.email)
        _set_session_cookie(response, token, remember=True)
        return {"user": serialize_user(existing, db)}

    kind = "개인 Gmail" if email.endswith("@gmail.com") else "사내"
    role_val = req.role.strip() or "대표자"
    # 관리자가 이미 있으면 스스로 가입한 계정은 직책과 상관없이 일반 권한으로 만든다. 관리자 권한은 관리자가 계정 관리에서 준다.
    has_admin = any(resolve_access_level(db, u) == "ADMIN" for u in db.query(User).filter(User.is_active.is_(True)).all())
    grant_admin = role_val in ADMIN_ROLES and not has_admin
    user = User(
        email=email,
        name=req.name.strip() or email.split("@")[0],
        role=role_val,
        kind=kind,
        password_hash=hash_password(req.password),
        avatar_color="#0F766E",
        access_level=("ADMIN" if grant_admin else "USER"),
        permissions_json=("" if grant_admin else json.dumps(DEFAULT_USER_PERMISSIONS, ensure_ascii=False)),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_session_token(user.id, user.email)
    _set_session_cookie(response, token, remember=True)
    return {"user": serialize_user(user, db)}


def _is_admin_user(db: Session, user: User) -> bool:
    return resolve_access_level(db, user) == "ADMIN"


def _require_admin_user(db: Session, user: User, detail: str = "") -> None:
    if not _is_admin_user(db, user):
        raise HTTPException(
            status_code=403,
            detail=detail or "관리자 권한(ADMIN)이 있는 계정만 접근할 수 있습니다.",
        )


def _require_permission(db: Session, user: User, perm: str, feature_label: str = "") -> None:
    if not user_has_permission(db, user, perm):
        label = feature_label or perm
        raise HTTPException(
            status_code=403,
            detail=f"접근 권한이 없습니다: '{label}' 기능은 관리자가 권한을 부여한 계정 또는 관리자만 사용할 수 있습니다.",
        )


def _require_any_permission(db: Session, user: User, perms: list[str], feature_label: str = "") -> None:
    if not any(user_has_permission(db, user, p) for p in perms):
        raise HTTPException(
            status_code=403,
            detail=f"접근 권한이 없습니다: '{feature_label or ', '.join(perms)}' 기능 권한이 필요합니다.",
        )


# ==================== 계정 ↔ 인사 임직원 연결 ====================
# 로그인 계정(User)과 인사 임직원(MasterEmployee)은 별도 기록이다. 임직원의 이메일이 계정 로그인 이메일과 같으면
# 같은 사람으로 본다 (본인 인사·급여명세서·휴가 신청이 모두 이 기준으로 본인을 찾는다).
def _employee_of_user(db: Session, user: User) -> MasterEmployee | None:
    em = (user.email or "").strip().lower()
    if not em:
        return None
    return next((e for e in db.query(MasterEmployee).all() if (e.email or "").strip().lower() == em), None)


def _link_user_employee(db: Session, user: User, emp_id: str) -> None:
    em = (user.email or "").strip().lower()
    emp_id = (emp_id or "").strip().upper()
    all_emps = db.query(MasterEmployee).all()
    if emp_id:
        target = next((e for e in all_emps if e.emp_id == emp_id), None)
        if target is None:
            raise HTTPException(status_code=404, detail=f"연결할 임직원({emp_id})을 찾을 수 없습니다.")
        cur = (target.email or "").strip().lower()
        if cur and cur != em and db.query(User).filter(User.email == cur).first():
            raise HTTPException(status_code=409, detail=f"{target.name} 임직원은 이미 다른 계정({cur})과 연결되어 있습니다.")
    # 한 계정은 임직원 한 명에게만 연결한다
    for e in all_emps:
        if (e.email or "").strip().lower() == em and e.emp_id != emp_id:
            e.email = ""
    if emp_id:
        target.email = user.email


def _account_employee_overview(db: Session, users: list[User]) -> dict[str, Any]:
    emps = db.query(MasterEmployee).order_by(MasterEmployee.emp_id.asc()).all()
    user_by_email = {(u.email or "").strip().lower(): u for u in users}
    rows = []
    for e in emps:
        u = user_by_email.get((e.email or "").strip().lower()) if (e.email or "").strip() else None
        rows.append(
            {
                "id": e.emp_id,
                "name": e.name,
                "status": e.status,
                "rawType": e.raw_type,
                "email": e.email or "",
                "linkedUserId": u.id if u else None,
                "linkedUserEmail": u.email if u else "",
            }
        )
    active = [r for r in rows if r["status"] == "ACTIVE"]
    linked_emails = {r["linkedUserEmail"].lower() for r in rows if r["linkedUserEmail"]}
    return {
        "employees": rows,
        "summary": {
            "activeEmployees": len(active),
            "linkedActive": sum(1 for r in active if r["linkedUserId"]),
            "activeWithoutAccount": sum(1 for r in active if not r["linkedUserId"]),
            "accounts": len(users),
            "accountsWithoutEmployee": sum(1 for u in users if (u.email or "").lower() not in linked_emails),
            "resignedWithActiveAccount": sum(
                1 for r in rows if r["status"] != "ACTIVE" and r["linkedUserId"] and next((u for u in users if u.id == r["linkedUserId"] and u.is_active), None)
            ),
        },
    }


@router.post("/auth/users/auto-link-employees")
def auto_link_users_to_employees(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """성명이 정확히 같은 임직원이 한 명뿐이고 아직 다른 계정과 연결되지 않았으면 연결한다."""
    _require_admin_user(db, current_user, "관리자 계정만 임직원 연결을 바꿀 수 있습니다.")
    users = db.query(User).order_by(User.id.asc()).all()
    user_emails = {(u.email or "").strip().lower() for u in users}
    emps = db.query(MasterEmployee).all()
    linked: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []
    for u in users:
        if _employee_of_user(db, u) is not None:
            continue
        cands = [
            e
            for e in emps
            if (e.name or "").strip() == (u.name or "").strip() and (e.email or "").strip().lower() not in user_emails
        ]
        if len(cands) == 1:
            _link_user_employee(db, u, cands[0].emp_id)
            user_emails.add((u.email or "").strip().lower())
            linked.append({"user": u.email, "empId": cands[0].emp_id, "empName": cands[0].name})
        else:
            skipped.append({"user": u.email, "reason": "같은 성명 임직원 없음" if not cands else "같은 성명 임직원이 여러 명"})
    db.commit()
    return {"linkedCount": len(linked), "linked": linked, "skipped": skipped}


@router.get("/auth/users")
def list_users(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    is_admin = _is_admin_user(db, current_user)
    rows = db.query(User).order_by(User.id.asc()).all() if is_admin else [current_user]
    overview = _account_employee_overview(db, rows) if is_admin else {"employees": [], "summary": {}}
    emp_by_email = {(r["linkedUserEmail"] or "").lower(): r for r in overview["employees"] if r["linkedUserEmail"]}
    if not is_admin:
        me = _employee_of_user(db, current_user)
        if me is not None:
            emp_by_email[(current_user.email or "").lower()] = {"id": me.emp_id, "name": me.name, "status": me.status}
    return {
        "isAdmin": is_admin,
        "employees": overview["employees"],
        "accountMatch": overview["summary"],
        "permissionCatalog": ASSIGNABLE_PERMISSIONS,
        "defaultUserPermissions": DEFAULT_USER_PERMISSIONS,
        "jobRoles": list_job_roles(db)["roles"],
        "users": [
            {
                **serialize_user(u, db),
                "isActive": bool(u.is_active),
                "isSelf": u.id == current_user.id,
                "empId": (emp_by_email.get((u.email or "").lower()) or {}).get("id", ""),
                "empName": (emp_by_email.get((u.email or "").lower()) or {}).get("name", ""),
                "empStatus": (emp_by_email.get((u.email or "").lower()) or {}).get("status", ""),
            }
            for u in rows
        ],
    }


@router.put("/auth/password")
def change_own_password(
    req: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.password_hash and not verify_password(req.currentPassword, current_user.password_hash):
        raise HTTPException(status_code=400, detail="현재 비밀번호가 일치하지 않습니다.")
    current_user.password_hash = hash_password(req.newPassword)
    clear_login_failures(db, current_user.email)
    db.commit()
    db.refresh(current_user)
    return {"ok": True, "user": serialize_user(current_user, db)}


@router.post("/auth/users")
def create_managed_user(
    req: AdminUserCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "관리자 계정만 사용자 계정을 생성·관리할 수 있습니다.")
    email = req.email.strip().lower()
    if "@" not in email or not email.split("@", 1)[0] or "." not in email.split("@", 1)[1]:
        raise HTTPException(status_code=400, detail="올바른 이메일 주소를 입력하세요.")
    ensure_default_job_roles_and_departments(db)
    role_val = req.role.strip() or "경리담당"
    matched_role = db.query(ErpJobRole).filter(ErpJobRole.name == role_val).first()
    inferred_level = (
        matched_role.default_access_level
        if matched_role
        else ("ADMIN" if role_val in ADMIN_ROLES else "USER")
    )
    level = req.accessLevel or inferred_level
    default_role_perms = (
        list(matched_role.default_permissions_json or [])
        if matched_role and matched_role.default_access_level == "USER" and matched_role.default_permissions_json
        else list(DEFAULT_USER_PERMISSIONS)
    )
    perms_list = normalize_permissions(req.permissions) if req.permissions is not None else default_role_perms
    perms_json = "" if level == "ADMIN" else json.dumps(perms_list, ensure_ascii=False)

    existing = db.query(User).filter(User.email == email).first()
    if existing:
        if existing.password_hash:
            raise HTTPException(status_code=409, detail="이미 등록된 이메일 계정입니다.")
        existing.password_hash = hash_password(req.password)
        existing.name = req.name.strip() or existing.name
        existing.role = role_val
        existing.role_id = matched_role.id if matched_role else ""
        existing.access_level = level
        existing.permissions_json = perms_json
        existing.is_active = True
        if req.empId is not None:
            _link_user_employee(db, existing, req.empId)
        clear_login_failures(db, email)
        db.commit()
        db.refresh(existing)
        return {"user": {**serialize_user(existing, db), "isActive": True, "isSelf": False}}

    kind = "개인 Gmail" if email.endswith("@gmail.com") else "사내"
    user = User(
        email=email,
        name=req.name.strip() or email.split("@")[0],
        role=role_val,
        role_id=matched_role.id if matched_role else "",
        kind=kind,
        password_hash=hash_password(req.password),
        avatar_color="#0F766E",
        access_level=level,
        permissions_json=perms_json,
        is_active=True,
    )
    db.add(user)
    db.flush()
    if req.empId:
        _link_user_employee(db, user, req.empId)
    db.commit()
    db.refresh(user)
    return {"user": {**serialize_user(user, db), "isActive": True, "isSelf": False}}


@router.patch("/auth/users/{user_id}")
def patch_managed_user(
    user_id: int,
    req: AdminUserPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "관리자 계정만 사용자 계정을 수정할 수 있습니다.")
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="계정을 찾을 수 없습니다.")
    if req.isActive is False and target.id == current_user.id:
        raise HTTPException(status_code=400, detail="현재 로그인한 본인 계정은 비활성화할 수 없습니다.")
    if req.accessLevel == "USER" and target.id == current_user.id:
        raise HTTPException(status_code=400, detail="현재 로그인한 본인 계정의 관리자 권한은 해제할 수 없습니다.")
    if req.name is not None and req.name.strip():
        target.name = req.name.strip()
    if req.role is not None and req.role.strip():
        target.role = req.role.strip()
        matched_role = db.query(ErpJobRole).filter(ErpJobRole.name == target.role).first()
        target.role_id = matched_role.id if matched_role else ""
        if req.accessLevel is None and not (target.access_level or "").strip():
            inferred = (
                matched_role.default_access_level
                if matched_role
                else ("ADMIN" if target.role in ADMIN_ROLES else "USER")
            )
            if target.id == current_user.id and inferred == "USER":
                inferred = "ADMIN"
            target.access_level = inferred
    if req.accessLevel is not None:
        target.access_level = req.accessLevel
        if req.accessLevel == "ADMIN":
            target.permissions_json = ""
        elif req.permissions is None and not (target.permissions_json or "").strip():
            target.permissions_json = json.dumps(DEFAULT_USER_PERMISSIONS, ensure_ascii=False)
    if req.permissions is not None:
        eff_level = resolve_access_level(db, target)
        target.permissions_json = "" if eff_level == "ADMIN" else json.dumps(normalize_permissions(req.permissions), ensure_ascii=False)
    if req.isActive is not None:
        if not req.isActive:
            _assert_no_open_workflow_tasks(db, target, "비활성화")
        target.is_active = req.isActive
    if req.newPassword is not None:
        target.password_hash = hash_password(req.newPassword)
        clear_login_failures(db, target.email)
    if req.empId is not None:
        _link_user_employee(db, target, req.empId)
    db.commit()
    db.refresh(target)
    return {
        "user": {
            **serialize_user(target, db),
            "isActive": bool(target.is_active),
            "isSelf": target.id == current_user.id,
        }
    }


def _assert_no_open_workflow_tasks(db: Session, target: User, action: str) -> None:
    """결재 대기 중인 업무가 있는 계정을 지우거나 끄면 결재가 멈추므로, 먼저 다른 사람에게 넘기게 한다."""
    from app.models import ErpWorkflowCaseTask

    n = (
        db.query(ErpWorkflowCaseTask)
        .filter(ErpWorkflowCaseTask.assignee_id == target.id, ErpWorkflowCaseTask.state.in_(["PENDING", "ON_HOLD", "WAITING"]))
        .count()
    )
    if n:
        raise HTTPException(
            status_code=409,
            detail=f"{target.name} 계정에 결재 대기 업무 {n}건이 있어 {action}할 수 없습니다. 워크플로우에서 담당자를 먼저 바꾸세요.",
        )


@router.delete("/auth/users/{user_id}")
def delete_managed_user(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user)
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="현재 로그인한 본인 계정은 삭제할 수 없습니다.")
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="계정을 찾을 수 없습니다.")
    _assert_no_open_workflow_tasks(db, target, "삭제")
    # 계정을 지워도 인사 기록은 남긴다. 연결 표시(로그인 이메일)만 풀어 다음 계정과 다시 연결할 수 있게 한다
    _link_user_employee(db, target, "")
    db.delete(target)
    db.commit()
    return {"ok": True}


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@router.put("/auth/profile")
def update_profile(
    req: ProfilePatchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if req.name is not None:
        user.name = req.name.strip() or user.name
    if req.avatarColor is not None:
        user.avatar_color = req.avatarColor
    if req.avatarIcon is not None:
        user.avatar_icon = req.avatarIcon
    if req.avatarImg is not None:
        if len(req.avatarImg) > 2_500_000:
            raise HTTPException(status_code=413, detail="프로필 이미지 크기가 너무 큽니다 (2MB 이하 권장).")
        user.avatar_img = req.avatarImg
    db.commit()
    db.refresh(user)
    return {"user": serialize_user(user, db)}


@router.get("/bootstrap")
def bootstrap(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.services.hr_profile_doc_service import refresh_employee_status

    refresh_employee_status(db)
    is_admin = _is_admin_user(db, user)
    perms = set(resolve_user_permissions(db, user))
    cfg_rows = db.query(CompanyConfig).all()
    cfg = {c.key: c.value for c in cfg_rows}
    hq_raw = cfg["company_region_hq"] if "company_region_hq" in cfg else cfg.get("company_region", "서울")
    hq_region = normalize_optional_region(hq_raw)
    lab_region = normalize_optional_region(cfg.get("company_region_lab", ""))
    factory_region = normalize_optional_region(cfg.get("company_region_factory", ""))
    company = {
        "name": cfg.get("company_name", "(주)퍼펙트텍"),
        "logoImg": cfg.get("company_logo", ""),
        "bizType": cfg.get("biz_type", "CORP"),
        "vatType": cfg.get("vat_type", "GENERAL"),
        "isSme": cfg.get("is_sme", "true").lower() == "true",
        "targetOpMarginPct": float(cfg.get("target_op_margin_pct", "15.0") or 15.0),
        "vehicleCount": int(cfg.get("vehicle_count", "2") or 0),
        "vehicleLogWritten": cfg.get("vehicle_log_written", "false").lower() == "true",
        "businessCode": cfg.get("business_code", "722000 (소프트웨어 개발)"),
        "mainProducts": cfg.get("company_main_products", ""),
        "businessField": cfg.get("company_business_field", ""),
        "companyStage": cfg.get("company_stage", "GENERAL_SME"),
        "certifications": cfg.get("certifications", "중소기업, 벤처기업, 기업부설연구소"),
        "region": hq_region,
        "hqRegion": hq_region,
        "labRegion": lab_region,
        "factoryRegion": factory_region,
        "adminEmail": cfg.get("admin_email", user.email) if is_admin else "",
        "insSizeTier": cfg.get("ins_size_tier", "AUTO") or "AUTO",
        "iaciRatePct": float(cfg.get("iaci_rate_pct", "1.47") or 1.47),
        "otPremiumPolicy": cfg.get("ot_premium_policy", "AUTO") or "AUTO",
    }

    can_ledger = is_admin or "dashboard" in perms or "ledger_view" in perms or "ledger_edit" in perms
    can_payroll = is_admin or "payroll" in perms
    can_grants = is_admin or "grants" in perms or "dashboard" in perms
    can_rates = is_admin or "taxrates_view" in perms or "taxrates_edit" in perms or "dashboard" in perms or "payroll" in perms

    ledger = (
        [
            serialize_ledger_row(r)
            for r in db.query(TxLedger).order_by(TxLedger.tx_date.desc(), TxLedger.tx_id.desc()).all()
        ]
        if can_ledger
        else []
    )
    employees = (
        [
            _serialize_employee(e)
            for e in db.query(MasterEmployee).order_by(MasterEmployee.emp_id.asc()).all()
        ]
        if can_payroll
        else []
    )
    bonus_schedule = _load_bonus_schedule(cfg) if can_payroll else {}
    detail_map = load_grant_detail_map(db) if can_grants else {}
    grants = (
        [
            serialize_grant(g, detail_map)
            for g in db.query(GrantMatched).order_by(GrantMatched.fit_score.desc()).all()
        ]
        if can_grants
        else []
    )
    grant_sync_meta = get_grant_sync_meta(db) if can_grants else {}
    all_rates = db.query(ConfigTaxRate).all() if can_rates else []
    active_rates = [serialize_rate(r) for r in all_rates if r.status == "ACTIVE"]
    draft_rates = [serialize_rate(r) for r in all_rates if r.status == "DRAFT"]

    ok, dialect = check_db_health()
    settings = get_settings()
    g_creds = get_google_oauth_credentials(db)
    smtp_creds = get_gmail_smtp_credentials(db)
    persisted_ai = _load_persisted_ai_config(db)
    ai_settings_payload = (
        _serialize_ai_settings(persisted_ai)
        if is_admin
        else {
            "provider": persisted_ai.get("provider", "gemini"),
            "fallback": persisted_ai.get("fallback", "openai"),
            "model": "",
            "fallbackModel": "",
            "endpoint": "",
            "hasKeys": {p: False for p in AI_PROVIDERS},
            "maskedKeys": {p: "" for p in AI_PROVIDERS},
        }
    )
    return {
        "user": serialize_user(user, db),
        "permissionCatalog": ASSIGNABLE_PERMISSIONS,
        "defaultUserPermissions": DEFAULT_USER_PERMISSIONS,
        "jobRoles": list_job_roles(db)["roles"],
        "usersCount": db.query(User).count() if is_admin else 1,
        "companyProfile": company,
        "ledgerRows": ledger,
        "employees": employees,
        "payrollBonusSchedule": bonus_schedule,
        "grants": grants,
        "grantSyncMeta": grant_sync_meta,
        "activeRates": active_rates,
        "draftRates": draft_rates,
        "aiSettings": ai_settings_payload,
        "serverInfo": {
            "dbConnected": ok,
            "dbDialect": dialect,
            "googleOAuthEnabled": bool(g_creds["client_id"] and g_creds["client_secret"]),
            "googleClientId": g_creds["client_id"] if is_admin else "",
            "googleRedirectUri": g_creds["redirect_uri"] if is_admin else "",
            "gmailSmtpEnabled": bool(smtp_creds["user"] and smtp_creds["app_password"]),
            "smtpGmailUser": smtp_creds["user"] if is_admin else "",
            "maskedKeys": (
                {
                    "gemini": mask_secret(persisted_ai["keys"].get("gemini") or settings.gemini_api_key),
                    "openai": mask_secret(persisted_ai["keys"].get("openai") or settings.openai_api_key),
                    "claude": mask_secret(persisted_ai["keys"].get("claude") or settings.claude_api_key),
                    "googleSecret": mask_secret(g_creds["client_secret"]),
                    "gmailAppPw": mask_secret(smtp_creds["app_password"]),
                    "bizinfo": mask_secret(cfg.get("bizinfo_api_key") or os.environ.get("BIZINFO_API_KEY", "")),
                }
                if is_admin
                else {
                    "gemini": "",
                    "openai": "",
                    "claude": "",
                    "googleSecret": "",
                    "gmailAppPw": "",
                    "bizinfo": "",
                }
            ),
        },
    }


@router.put("/company")
def update_company(
    req: CompanyPatchRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "company_edit", "기업 기본 정보 수정")
    if req.logoImg is not None and len(req.logoImg) > 2_500_000:
        raise HTTPException(status_code=413, detail="회사 로고 이미지 크기가 너무 큽니다 (2MB 이하 권장).")
    eff_hq = (
        normalize_optional_region(req.hqRegion)
        if req.hqRegion is not None
        else (normalize_optional_region(req.region) if req.region is not None else None)
    )
    mapping = {
        "company_name": req.name.strip() if req.name is not None else None,
        "company_logo": req.logoImg,
        "biz_type": req.bizType,
        "vat_type": req.vatType,
        "is_sme": ("true" if req.isSme else "false") if req.isSme is not None else None,
        "target_op_margin_pct": str(req.targetOpMarginPct) if req.targetOpMarginPct is not None else None,
        "vehicle_count": str(req.vehicleCount) if req.vehicleCount is not None else None,
        "vehicle_log_written": ("true" if req.vehicleLogWritten else "false") if req.vehicleLogWritten is not None else None,
        "business_code": req.businessCode,
        "company_main_products": req.mainProducts.strip() if req.mainProducts is not None else None,
        "company_business_field": req.businessField.strip() if req.businessField is not None else None,
        "company_stage": req.companyStage.strip().upper() if req.companyStage is not None else None,
        "certifications": req.certifications,
        "company_region": eff_hq,
        "company_region_hq": eff_hq,
        "company_region_lab": normalize_optional_region(req.labRegion) if req.labRegion is not None else None,
        "company_region_factory": normalize_optional_region(req.factoryRegion) if req.factoryRegion is not None else None,
        # 관리자 메일·외부 API 키는 관리자만 바꾼다. 비관리자 화면은 관리자 메일을 빈 값으로 받으므로 빈 값으로 덮어쓰지 않는다
        "bizinfo_api_key": req.bizinfoApiKey.strip() if (_is_admin_user(db, _user) and req.bizinfoApiKey is not None and req.bizinfoApiKey.strip()) else None,
        "admin_email": req.adminEmail.strip().lower() if (_is_admin_user(db, _user) and req.adminEmail and req.adminEmail.strip()) else None,
        "ins_size_tier": (req.insSizeTier.strip().upper() if req.insSizeTier.strip().upper() in {"AUTO", "UNDER150", "PRIORITY150", "TO999", "OVER1000"} else "AUTO")
        if req.insSizeTier is not None
        else None,
        "iaci_rate_pct": (str(round(float(req.iaciRatePct), 3)) if 0 < float(req.iaciRatePct) < 20 else None)
        if req.iaciRatePct is not None
        else None,
        "ot_premium_policy": (req.otPremiumPolicy.strip().upper() if req.otPremiumPolicy.strip().upper() in {"AUTO", "ALWAYS", "EXEMPT"} else "AUTO")
        if req.otPremiumPolicy is not None
        else None,
    }
    for k, v in mapping.items():
        if v is None:
            continue
        row = db.query(CompanyConfig).filter(CompanyConfig.key == k).first()
        if row:
            row.value = v
        else:
            db.add(CompanyConfig(key=k, value=v, description=k))
    db.commit()
    return {"ok": True}


def _assert_period_unlocked(db: Session, tx_date: str) -> None:
    ym = str(tx_date or "").strip()[:7]
    if len(ym) == 7:
        lock = db.query(ErpPeriodLock).filter(ErpPeriodLock.period_ym == ym, ErpPeriodLock.locked.is_(True)).first()
        if lock:
            raise HTTPException(
                status_code=409,
                detail=f"{ym} 기간은 회계 마감 잠금 상태입니다. 관리자가 기간 잠금을 해제한 후 입력·수정하세요.",
            )


@router.post("/ledger")
def create_ledger(
    req: LedgerCreateRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "ledger_edit", "매입·매출·비용 입력 및 수정")
    if not req.vendor.strip():
        raise HTTPException(status_code=400, detail="거래처명을 입력하세요.")
    try:
        date.fromisoformat(req.date.strip()[:10])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="거래일자는 YYYY-MM-DD 형식이어야 합니다.") from exc
    _assert_period_unlocked(db, req.date)
    budget_chk = None
    if req.type not in {"매출", "매출취소"} and req.supply > 0:
        yr_i = int(req.date.strip()[:4])
        budget_chk = check_budget_status(db, yr_i, req.acct, add_amt_krw=req.supply)
        if budget_chk and budget_chk.get("blockOverBudget") and budget_chk.get("isOver"):
            raise HTTPException(
                status_code=400,
                detail=f"[{req.acct}] 연간 예산 한도를 초과하여 원장 등록이 차단되었습니다 ({budget_chk.get('utilizationPct')}%).",
            )
    try:
        row = add_ledger_entry(db, req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"row": row, "budgetCheck": budget_chk}


@router.patch("/ledger/{tx_id}")
def patch_ledger(
    tx_id: str,
    req: LedgerPatchRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "ledger_edit", "매입·매출·비용 입력 및 수정")
    existing = db.query(TxLedger).filter(TxLedger.tx_id == tx_id).first()
    if not existing:
        raise HTTPException(status_code=404, detail="전표를 찾을 수 없습니다.")
    _assert_period_unlocked(db, existing.tx_date)
    patch = req.model_dump(exclude_none=True)
    # 원천 문서가 계정과목·공제 여부를 정하므로 잠긴 전표는 계정과목·공제도 원장에서 바꾸지 않는다
    core_keys = {"date", "evidence", "type", "vendor", "supply", "vat", "acct", "deduct"}
    changed_core = [
        k
        for k in core_keys & patch.keys()
        if str(patch[k]).strip()
        != str(
            {
                "date": existing.tx_date,
                "evidence": existing.evidence_type,
                "type": existing.tx_type,
                "vendor": existing.vendor,
                "supply": existing.supply_amt,
                "vat": existing.vat_amt,
                "acct": existing.account_code,
                "deduct": existing.vat_deductible,
            }[k]
        ).strip()
    ]
    lock_reason = ledger_lock_reason(existing)
    if changed_core and lock_reason:
        raise HTTPException(status_code=409, detail=f"{lock_reason} 일자·구분·증빙·거래처·금액·계정과목·공제는 여기서 바꿀 수 없습니다.")
    # 잠긴 전표의 확정을 풀면 원천 문서는 반영 완료인데 손익·세금에서만 빠지므로 막는다
    if lock_reason and str(patch.get("confirmed") or "").upper() == "N" and existing.confirmed != "N":
        raise HTTPException(status_code=409, detail=f"{lock_reason} 확정을 풀 수 없습니다.")
    if "date" in patch:
        try:
            date.fromisoformat(str(patch["date"]).strip()[:10])
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="거래일자는 YYYY-MM-DD 형식이어야 합니다.") from exc
        _assert_period_unlocked(db, patch["date"])
    if "vendor" in patch and not str(patch["vendor"]).strip():
        raise HTTPException(status_code=400, detail="거래처명을 입력하세요.")
    updated = update_ledger_entry(db, tx_id, patch)
    if not updated:
        raise HTTPException(status_code=404, detail="전표를 찾을 수 없습니다.")
    record_audit_log(
        db,
        actor_email=_user.email,
        actor_name=_user.name,
        module="LEDGER",
        action="UPDATE",
        entity_type="TX_LEDGER",
        entity_id=tx_id,
        summary=f"전표 수정 ({', '.join(sorted(patch.keys()))})",
    )
    return {"row": updated}


@router.get("/ledger/erp-pending")
def get_ledger_erp_pending(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """제조·운영 ERP에서 생겼지만 아직 매입·매출·비용 원장에 오르지 않은 문서."""
    _require_permission(db, _user, "ledger_view", "매입·매출·비용 조회")
    items: list[dict[str, Any]] = []
    for so in db.query(ErpSalesOrder).filter(ErpSalesOrder.state.in_(["SHIPPED", "PARTIAL_SHIPPED", "BILLED"])).all():
        # 출하한 금액 중 아직 매출 확정하지 않은 금액 (부분 출하 뒤 추가 출하분 포함)
        so_lines = db.query(ErpSalesOrderLine).filter(ErpSalesOrderLine.so_id == so.id).all()
        shipped_krw = round(sum(float(ln.qty_shipped or 0) * float(ln.unit_price or 0) for ln in so_lines) * float(so.exchange_rate or 1.0))
        billed_ids = {t.tx_id for t in db.query(TxLedger).filter(TxLedger.tx_type == "매출", TxLedger.source_doc_type == "SO", TxLedger.source_doc_id == so.so_no).all()}
        if (so.linked_tx_id or "").strip():
            billed_ids.add(so.linked_tx_id)
        billed_krw = sum(int(t.supply_amt or 0) for t in db.query(TxLedger).filter(TxLedger.tx_id.in_(list(billed_ids) + [f"{i}-CXL" for i in billed_ids])).all()) if billed_ids else 0
        unbilled = shipped_krw - billed_krw
        if unbilled <= 10:
            continue
        items.append(
            {
                "kind": "SO", "docNo": so.so_no, "partner": so.partner_name, "date": so.order_date, "state": so.state,
                "amountKrw": int(unbilled),
                "action": "영업 · 수주에서 매출확정(AR)을 누르면 매출 전표가 만들어집니다", "tab": "sales",
            }
        )
    for po in db.query(ErpPurchaseOrder).filter(ErpPurchaseOrder.state.in_(["RECEIVED", "PARTIAL_RECEIVED"])).all():
        if (po.linked_tx_id or "").strip():
            continue
        items.append(
            {
                "kind": "PO", "docNo": po.po_no, "partner": po.partner_name, "date": po.order_date, "state": po.state,
                "amountKrw": int(round(float(po.total_supply or 0))),
                "action": "구매에서 매입 세금계산서와 3-Way 매칭을 하면 매입 전표가 만들어집니다", "tab": "purchasing",
            }
        )
    for t in db.query(ErpAsTicket).filter(ErpAsTicket.state.in_(["REPAIRED", "CLOSED"])).all():
        if (t.warranty_type or "").upper() != "PAID" or float(t.total_charge_krw or 0) <= 0 or (t.linked_tx_id or "").strip():
            continue
        items.append(
            {
                "kind": "AS", "docNo": t.ticket_no, "partner": t.partner_name, "date": t.received_date, "state": t.state,
                "amountKrw": int(round(float(t.total_charge_krw or 0))),
                "action": "AS · 서비스에서 유상매출확정을 누르면 매출 전표가 만들어집니다", "tab": "as",
            }
        )
    return {"items": items, "count": len(items), "totalKrw": sum(i["amountKrw"] for i in items)}


@router.delete("/ledger/{tx_id}")
def delete_ledger(
    tx_id: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "ledger_edit", "매입·매출·비용 입력 및 수정")
    try:
        res = bulk_action_ledger(db, [tx_id], "DELETE", _user)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    record_audit_log(
        db,
        actor_email=_user.email,
        actor_name=_user.name,
        module="LEDGER",
        action="DELETE",
        entity_type="TX_LEDGER",
        entity_id=tx_id,
        summary="전표 삭제",
    )
    return {"ok": True, "deletedIds": res.get("deletedIds", [])}


@router.post("/ledger/import-csv")
def import_ledger_csv(
    req: CsvImportRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "ledger_edit", "매입·매출·비용 입력 및 수정")
    try:
        rows = import_csv_transactions(db, req.csvText, req.sourceType)
    except Exception as exc:
        if exc.__class__.__name__ == "PeriodLockedError":
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        raise
    return {"imported": len(rows), "rows": rows}


ALLOWED_IMPORT_EXTENSIONS = {".csv", ".xls", ".xlsx", ".txt"}
MAX_IMPORT_BYTES = 10 * 1024 * 1024


@router.post("/ledger/import-file")
async def import_ledger_uploaded_file(
    file: UploadFile = File(...),
    sourceType: str = Form("HOMETAX_PURCHASE"),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "ledger_edit", "매입·매출·비용 입력 및 수정")
    filename = file.filename or "upload.csv"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMPORT_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="지원하지 않는 파일 형식입니다. CSV, XLS, XLSX 파일만 업로드하세요.",
        )
    content = await file.read()
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="파일 크기가 10MB 제한을 초과했습니다.")
    if not content:
        raise HTTPException(status_code=400, detail="빈 파일입니다.")
    try:
        rows = import_ledger_file(db, content, filename, source_type=sourceType)
    except Exception as exc:
        if exc.__class__.__name__ == "PeriodLockedError":
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        raise HTTPException(status_code=400, detail=f"파일 분석 중 오류가 발생했습니다: {exc.__class__.__name__}") from exc
    return {"imported": len(rows), "filename": filename, "sourceType": sourceType, "rows": rows}


@router.post("/ledger/classify")
def classify_ledger(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "ledger_edit", "매입·매출·비용 입력 및 수정")
    updated = classify_pending_transactions(db)
    return {"classified": len(updated), "rows": updated}


def _employee_mail_to(sess: Session | None, emp: MasterEmployee) -> str:
    """급여명세서 받는 사람: 계정과 연결된 임직원 이메일, 아니면 성명이 같은 계정이 한 명뿐일 때 그 계정 이메일."""
    em = (getattr(emp, "email", "") or "").strip()
    if sess is None:
        return em
    if em and sess.query(User).filter(User.email == em.lower()).first():
        return em
    # 임직원에 실제 받을 수 있는 이메일이 있으면 그 주소로 보낸다. 성명이 같은 계정으로 보내는 것은 주소가 없을 때만
    if em and not em.lower().endswith(".local"):
        return em
    same = [u for u in sess.query(User).filter(User.is_active.is_(True)).all() if (u.name or "").strip() == (emp.name or "").strip()]
    if len(same) == 1:
        return same[0].email
    # 예시 데이터의 .local 주소는 실제로 받을 수 없으므로 비운다
    return "" if em.lower().endswith(".local") else em


def _serialize_employee(emp: MasterEmployee) -> dict[str, Any]:
    from sqlalchemy.orm import object_session

    dept_name = ""
    sess = object_session(emp)
    if sess is not None and getattr(emp, "dept_id", ""):
        from app.models import ErpDepartment

        dept = sess.query(ErpDepartment).filter(ErpDepartment.id == emp.dept_id).first()
        dept_name = dept.name if dept else ""
    return {
        "deptName": dept_name,
        "id": emp.emp_id,
        "name": emp.name,
        "type": emp.employment_type,
        "rawType": emp.raw_type,
        "youth": emp.is_youth,
        "dep": emp.dependents_count,
        "base": int(emp.base_salary),
        "meal": int(emp.non_tax_meal),
        "carAllowance": int(emp.non_tax_car),
        "childcareAllowance": int(emp.non_tax_childcare),
        "childcareKids": int(getattr(emp, "childcare_kids", 1) if getattr(emp, "childcare_kids", None) is not None else 1),
        "researchAllowance": int(emp.non_tax_research),
        "customBonus": int(emp.custom_bonus),
        "hireDate": emp.hire_date or "2026-01-01",
        "resignDate": emp.resign_date or "",
        "email": getattr(emp, "email", "") or "",
        "mailTo": _employee_mail_to(sess, emp),
        "deptId": getattr(emp, "dept_id", "") or "",
        "roleId": getattr(emp, "role_id", "") or "",
        "jobGrade": getattr(emp, "job_grade", "") or "",
        "managerEmpId": getattr(emp, "manager_emp_id", "") or "",
        "workScheduleType": getattr(emp, "work_schedule_type", "STANDARD_9_18") or "STANDARD_9_18",
        "phone": getattr(emp, "phone", "") or "",
        "bankName": getattr(emp, "bank_name", "") or "",
        "bankAccountMasked": getattr(emp, "bank_account_masked", "") or "",
        "status": getattr(emp, "status", "ACTIVE") or "ACTIVE",
    }


def _validate_employee_dates(hire_raw: str, resign_raw: str, default_hire: str = "") -> tuple[str, str]:
    hire_clean = hire_raw.strip()[:10] or default_hire or f"{date.today().year:04d}-01-01"
    try:
        hire_d = date.fromisoformat(hire_clean)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="입사일은 YYYY-MM-DD 형식이어야 합니다.") from exc
    resign_clean = resign_raw.strip()[:10]
    if resign_clean:
        try:
            resign_d = date.fromisoformat(resign_clean)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="퇴사일은 YYYY-MM-DD 형식이어야 합니다.") from exc
        if resign_d < hire_d:
            raise HTTPException(status_code=400, detail="퇴사일은 입사일보다 빠를 수 없습니다.")
        return hire_d.isoformat(), resign_d.isoformat()
    return hire_d.isoformat(), ""


def _load_bonus_schedule(cfg: dict[str, str]) -> dict[str, dict[str, Any]]:
    default_sched: dict[str, dict[str, Any]] = {"12": {"mode": "PROPORTIONAL", "total": 40_000_000}}
    raw = cfg.get("payroll_bonus_schedule", "")
    if not raw:
        return default_sched
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    return default_sched


def _save_bonus_schedule_month(db: Session, month: int, mode: str, total: int) -> dict[str, dict[str, Any]]:
    row = db.query(CompanyConfig).filter(CompanyConfig.key == "payroll_bonus_schedule").first()
    sched = _load_bonus_schedule({"payroll_bonus_schedule": row.value} if row else {})
    sched[str(month)] = {"mode": mode, "total": int(total)}
    raw = json.dumps(sched, ensure_ascii=False)
    if row:
        row.value = raw
    else:
        db.add(CompanyConfig(key="payroll_bonus_schedule", value=raw, description="월별 보너스 지급 조건"))
    db.flush()
    return sched


@router.post("/employees")
def create_employee(
    req: EmployeeCreateRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "payroll", "급여·보너스 관리")
    clean_name = req.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="직원 성명을 입력하세요.")
    non_tax_sum = req.meal + req.carAllowance + req.childcareAllowance + req.researchAllowance
    if non_tax_sum > req.base:
        raise HTTPException(status_code=400, detail="비과세 수당 합계는 월 급여총액을 초과할 수 없습니다.")
    existing_ids = [r[0] for r in db.query(MasterEmployee.emp_id).all()]
    max_num = 0
    for eid in existing_ids:
        m = re.match(r"^EMP(\d+)$", str(eid))
        if m:
            max_num = max(max_num, int(m.group(1)))
    next_num = max_num + 1
    emp_id = f"EMP{next_num:03d}"
    while db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first():
        next_num += 1
        emp_id = f"EMP{next_num:03d}"
    label = {
        "REGULAR": "일반 근로",
        "EXECUTIVE": "임원",
        "CORP_CEO": "법인 대표",
        "SOLE_OWNER": "개인 대표",
        "CONTRACT": "계약직",
    }.get(req.rawType, "일반 근로")
    hire_date_val, resign_date_val = _validate_employee_dates(req.hireDate, req.resignDate)
    emp = MasterEmployee(
        emp_id=emp_id,
        name=clean_name,
        email=f"{emp_id.lower()}@jeolsemiein.local",
        employment_type=label,
        raw_type=req.rawType,
        hire_date=hire_date_val,
        resign_date=resign_date_val,
        is_youth=req.youth.upper(),
        dependents_count=req.dep,
        base_salary=req.base,
        non_tax_meal=req.meal,
        non_tax_car=req.carAllowance,
        non_tax_childcare=req.childcareAllowance,
        childcare_kids=req.childcareKids,
        non_tax_research=req.researchAllowance,
        custom_bonus=req.customBonus,
        status="ACTIVE",
    )
    db.add(emp)
    db.commit()
    return {"employee": _serialize_employee(emp)}


@router.put("/employees/{emp_id}")
def update_employee(
    emp_id: str,
    req: EmployeeUpdateRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "payroll", "급여·보너스 관리")
    clean_name = req.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="직원 성명을 입력하세요.")
    non_tax_sum = req.meal + req.carAllowance + req.childcareAllowance + req.researchAllowance
    if non_tax_sum > req.base:
        raise HTTPException(status_code=400, detail="비과세 수당 합계는 월 급여총액을 초과할 수 없습니다.")
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="임직원을 찾을 수 없습니다.")
    label = {
        "REGULAR": "일반 근로",
        "EXECUTIVE": "임원",
        "CORP_CEO": "법인 대표",
        "SOLE_OWNER": "개인 대표",
        "CONTRACT": "계약직",
    }.get(req.rawType, "일반 근로")
    hire_date_val, resign_date_val = _validate_employee_dates(
        req.hireDate, req.resignDate, default_hire=emp.hire_date or "2026-01-01"
    )
    emp.name = clean_name
    emp.raw_type = req.rawType
    emp.employment_type = label
    emp.hire_date = hire_date_val
    emp.resign_date = resign_date_val
    # 퇴직일을 지우면 재직자로 되돌리고, 지난 퇴직일을 넣으면 퇴직 처리한다 (급여 대상·계정 잠금과 맞춘다)
    today_s = date.today().isoformat()
    if not resign_date_val and (emp.status or "").upper() == "RESIGNED":
        emp.status = "ACTIVE"
    elif resign_date_val and resign_date_val < today_s and (emp.status or "").upper() != "RESIGNED":
        emp.status = "RESIGNED"
        from app.services.hr_profile_doc_service import _lock_account_of_resigned

        _lock_account_of_resigned(db, emp)
    emp.is_youth = req.youth.upper()
    emp.dependents_count = req.dep
    if int(req.base or 0) != int(emp.base_salary or 0) and int(emp.base_salary or 0) > 0:
        # 급여 화면에서 바꾼 급여도 발령 이력(이번 달 1일 시행)으로 남겨, 지난 달 급여가 새 급여로 바뀌지 않게 한다
        from app.services.hr_profile_doc_service import create_hr_appointment

        try:
            create_hr_appointment(
                db,
                {
                    "empId": emp.emp_id,
                    "appType": "SALARY",
                    "effectiveDate": f"{today_s[:7]}-01",
                    "newSalaryKrw": int(req.base),
                    "reason": "급여·보너스 화면에서 급여 변경",
                    "syncUserRole": False,
                },
                _user,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    emp.base_salary = req.base
    emp.non_tax_meal = req.meal
    emp.non_tax_car = req.carAllowance
    emp.non_tax_childcare = req.childcareAllowance
    emp.childcare_kids = req.childcareKids
    emp.non_tax_research = req.researchAllowance
    emp.custom_bonus = req.customBonus
    db.commit()
    db.refresh(emp)
    return {"employee": _serialize_employee(emp)}


@router.delete("/employees/{emp_id}")
def delete_employee(
    emp_id: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "payroll", "급여·보너스 관리")
    emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
    if not emp:
        raise HTTPException(status_code=404, detail="임직원을 찾을 수 없습니다.")
    # 근태·휴가·발령·경비 등 이력이 있거나 급여가 원장에 반영된 직원은 지우면 이력이 끊긴다. 퇴직 처리로 남긴다
    from sqlalchemy import func as _f

    from app.database import Base

    refs: list[str] = []
    for table in Base.metadata.sorted_tables:
        if table.name == MasterEmployee.__tablename__:
            continue
        for col_name in ("emp_id", "manager_emp_id", "employee_id"):
            col = table.c.get(col_name)
            if col is None:
                continue
            n = db.query(_f.count()).select_from(table).filter(col == emp_id).scalar() or 0
            if n:
                refs.append(f"{table.name} {n}건")
    if db.query(MasterEmployee).filter(MasterEmployee.manager_emp_id == emp_id).count():
        refs.append("보고 대상 직원")
    hire_ym = str(emp.hire_date or "")[:7]
    if hire_ym and db.query(TxLedger).filter(TxLedger.tx_id.like("PAY-%"), TxLedger.tx_id >= f"PAY-{hire_ym}").count():
        refs.append("원장에 반영된 급여")
    if refs:
        raise HTTPException(
            status_code=409,
            detail=f"{emp.name} 님은 이력({', '.join(refs[:3])}{' 외' if len(refs) > 3 else ''})이 있어 삭제할 수 없습니다. 퇴사일을 넣어 퇴직 처리하세요.",
        )
    db.delete(emp)
    db.commit()
    return {"ok": True, "id": emp_id}


@router.put("/payroll/bonus-schedule")
def save_payroll_bonus_schedule(
    req: BonusScheduleRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "payroll", "급여·보너스 관리")
    sched = _save_bonus_schedule_month(db, req.month, req.mode, req.total)
    db.commit()
    return {"schedule": sched}


def _payroll_rate_rows(db: Session) -> list[dict[str, Any]]:
    """승인된 요율 전체를 시행기간과 함께 넘긴다. 급여 엔진이 귀속월에 시행 중인 요율을 고른다."""
    return [
        {
            "rule_id": r.rule_id,
            "rule_key": r.rule_key,
            "rate_value": r.rate_value,
            "rate_display": r.rate_display,
            "effective_from": r.effective_from,
            "effective_to": r.effective_to,
        }
        for r in db.query(ConfigTaxRate).filter(ConfigTaxRate.status == "ACTIVE").all()
    ]


def _payroll_company_cfg(db: Session) -> dict[str, str]:
    """급여 4대보험 계산에 쓰는 사업장 설정 (고용보험 규모 구분, 업종별 산재보험료율)."""
    rows = db.query(CompanyConfig).filter(CompanyConfig.key.in_(["ins_size_tier", "iaci_rate_pct"])).all()
    return {r.key: r.value for r in rows}


def _emps_as_of_month(db: Session, emps: list[dict[str, Any]], year: int, month: int) -> list[dict[str, Any]]:
    """인사발령 이력으로 그 달 기준의 기본급과 휴직 여부를 되돌려 계산한다.

    - 그 달 이후에 시행된 급여 변경 발령이 있으면 첫 발령의 '변경 전 급여'를 그 달 급여로 쓴다.
    - 휴직·복직 발령이 있으면 그 달 1일 기준 마지막 발령으로 휴직 여부를 정한다 (월 중 휴직 시작 달은 급여 지급).
    """
    from calendar import monthrange

    from app.models import ErpHrAppointment

    m_first = f"{year:04d}-{month:02d}-01"
    m_last = f"{year:04d}-{month:02d}-{monthrange(year, month)[1]:02d}"
    apps_by_emp: dict[str, list[Any]] = {}
    for a in db.query(ErpHrAppointment).order_by(ErpHrAppointment.effective_date.asc()).all():
        apps_by_emp.setdefault(str(a.emp_id), []).append(a)
    out: list[dict[str, Any]] = []
    for e in emps:
        e2 = dict(e)
        apps = apps_by_emp.get(str(e.get("id") or ""), [])
        # 급여가 실제로 바뀐 발령만 본다 (휴직·전보 발령도 변경 전후 급여를 같은 값으로 기록한다)
        later_sal = [
            a
            for a in apps
            if int(a.new_salary_krw or 0) > 0 and int(a.prev_salary_krw or 0) > 0 and int(a.new_salary_krw) != int(a.prev_salary_krw) and (a.effective_date or "") > m_last
        ]
        if later_sal:
            e2["base"] = int(later_sal[0].prev_salary_krw)
        leave_events = [a for a in apps if a.app_type in {"LEAVE_ABS", "RETURN"} and (a.effective_date or "")]
        if leave_events and str(e2.get("status") or "ACTIVE") in {"ACTIVE", "ON_LEAVE"}:
            before = [a for a in leave_events if a.effective_date <= m_first]
            e2["status"] = "ON_LEAVE" if (before and before[-1].app_type == "LEAVE_ABS") else "ACTIVE"
        out.append(e2)
    return out


def _upsert_payroll_ledger_month(
    db: Session,
    year: int,
    month: int,
    bonus_mode: str,
    bonus_total: int,
    emps: list[dict[str, Any]],
    entity_type: str,
    rates: list[dict[str, Any]],
) -> tuple[dict[str, Any], TxLedger, TxLedger]:
    work_ym = f"{year:04d}-{month:02d}"
    emps = _emps_as_of_month(db, emps, year, month)
    overtime_by_emp: dict[str, int] = {}
    for lg in db.query(ErpAttendanceLog).filter(ErpAttendanceLog.work_ym == work_ym).all():
        overtime_by_emp[str(lg.emp_id)] = overtime_by_emp.get(str(lg.emp_id), 0) + int(getattr(lg, "overtime_pay_krw", 0) or 0)
    # 연장수당은 직원별로 급여·4대보험에 넣어 급여명세서 화면과 같은 수식으로 계산한다
    summary = calculate_monthly_payroll_settlement(
        employees=emps,
        bonus_mode=bonus_mode,
        bonus_total=bonus_total,
        entity_type=entity_type,
        active_rates=rates,
        year=year,
        month=month,
        company=_payroll_company_cfg(db),
        overtime_by_emp=overtime_by_emp,
    )
    tx_date = f"{year:04d}-{month:02d}-25"

    # 결산 반영은 화면 확인 창에서 금액을 보고 승인한 뒤에만 호출되므로 확정 전표로 넣어 바로 손익·세금에 반영한다
    def _upsert_tx(tx_id: str, account: str, vendor: str, desc: str, amt: int) -> TxLedger:
        row = db.query(TxLedger).filter(TxLedger.tx_id == tx_id).first()
        if row:
            row.tx_date = tx_date
            row.evidence_type = "급여대장·원천징수"
            row.tx_type = "비용"
            row.vendor = vendor
            row.description = desc
            row.supply_amt = amt
            row.vat_amt = 0
            row.account_code = account
            row.vat_deductible = "N"
            row.confirmed = "Y"
        else:
            row = TxLedger(
                tx_id=tx_id,
                tx_date=tx_date,
                evidence_type="급여대장·원천징수",
                tx_type="비용",
                vendor=vendor,
                description=desc,
                supply_amt=amt,
                vat_amt=0,
                account_code=account,
                vat_deductible="N",
                ai_confidence=1.0,
                confirmed="Y",
            )
            db.add(row)
        return row

    total_overtime_krw = int(summary.get("overtimePay") or 0)
    summary["overtimePayKrw"] = total_overtime_krw
    total_pay_amt = int(summary["deductibleGross"])
    ot_note = f" + 연장수당({total_overtime_krw:,}원)" if total_overtime_krw > 0 else ""

    pay_row = _upsert_tx(
        f"PAY-{year:04d}-{month:02d}",
        "인건비(급여·상여)",
        f"{year}년 {month}월 급여·상여",
        f"임직원 {summary['employeeCount']}명 기본급({summary['grossBase']:,}원) + 상여({summary['grossBonus']:,}원){ot_note}",
        total_pay_amt,
    )
    ins_row = _upsert_tx(
        f"INS-{year:04d}-{month:02d}",
        "직원복지(4대보험)",
        f"{year}년 {month}월 4대보험(사업주)",
        f"임직원 {summary['employeeCount']}명 당월 급여·상여 사업주 부담 4대보험",
        summary["employerIns"],
    )
    return summary, pay_row, ins_row


class PayslipMailConfigRequest(BaseModel):
    mode: str = "SIMULATE"
    smtpHost: str = ""
    smtpPort: int = 587
    security: str = "STARTTLS"
    username: str = ""
    password: str | None = None
    clearPassword: bool = False
    senderName: str = ""
    senderEmail: str = ""
    replyTo: str = ""
    subjectTemplate: str = ""
    bodyIntro: str = ""


class PayslipMailItem(BaseModel):
    empId: str
    toEmail: str = ""
    html: str = ""


class PayslipMailSendRequest(BaseModel):
    periodYm: str
    items: list[PayslipMailItem] = []


@router.get("/payroll/payslip-mail/config")
def get_payslip_mail_config(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_permission(db, _user, "payroll", "급여·보너스 관리")
    from app.services.payslip_mail_service import get_mail_config

    return {"config": get_mail_config(db)}


@router.put("/payroll/payslip-mail/config")
def put_payslip_mail_config(
    req: PayslipMailConfigRequest, _user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _require_permission(db, _user, "payroll", "급여·보너스 관리")
    if not _is_admin_user(db, _user):
        raise HTTPException(status_code=403, detail="메일 발송 설정은 관리자만 바꿀 수 있습니다.")
    from app.services.payslip_mail_service import save_mail_config

    try:
        return {"config": save_mail_config(db, req.model_dump())}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/payroll/payslips/email")
def post_payslip_emails(
    req: PayslipMailSendRequest, _user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _require_permission(db, _user, "payroll", "급여·보너스 관리")
    from app.services.payslip_mail_service import send_payslip_emails

    try:
        return send_payslip_emails(db, req.periodYm, [i.model_dump() for i in req.items], _user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/payroll/payslips/email-logs")
def get_payslip_email_logs(
    periodYm: str = "", empId: str = "", _user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    _require_permission(db, _user, "payroll", "급여·보너스 관리")
    from app.services.payslip_mail_service import list_mail_logs

    return list_mail_logs(db, periodYm, empId)


@router.post("/payroll/post-ledger")
def post_monthly_payroll_to_ledger(
    req: PayrollPostLedgerRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "payroll", "급여·보너스 관리")
    _assert_period_unlocked(db, f"{req.year:04d}-{req.month:02d}-25")
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    emps = [_serialize_employee(e) for e in db.query(MasterEmployee).all()]
    rates = _payroll_rate_rows(db)
    summary, pay_row, ins_row = _upsert_payroll_ledger_month(
        db=db,
        year=req.year,
        month=req.month,
        bonus_mode=req.bonusMode,
        bonus_total=req.bonusTotal,
        emps=emps,
        entity_type=cfg.get("biz_type", "CORP"),
        rates=rates,
    )
    sched = _save_bonus_schedule_month(
        db, req.month, req.bonusMode, summary["grossBonus"] if req.bonusMode == "INDIVIDUAL" else req.bonusTotal
    )
    db.commit()
    db.refresh(pay_row)
    db.refresh(ins_row)
    return {
        "ok": True,
        "year": req.year,
        "month": req.month,
        "employeeCount": summary["employeeCount"],
        "grossPay": summary["grossPay"],
        "grossBonus": summary["grossBonus"],
        "overtimePayKrw": int(summary.get("overtimePayKrw") or 0),
        "employerIns": summary["employerIns"],
        "rows": [serialize_ledger_row(pay_row), serialize_ledger_row(ins_row)],
        "schedule": sched,
    }


@router.post("/payroll/post-year-ledger")
def post_annual_payroll_to_ledger(
    req: PayrollPostYearRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "payroll", "급여·보너스 관리")
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    emps = [_serialize_employee(e) for e in db.query(MasterEmployee).all()]
    rates = _payroll_rate_rows(db)
    sched = _load_bonus_schedule(cfg)
    entity_type = cfg.get("biz_type", "CORP")

    posted_rows = []
    annual_gross = 0
    annual_ins = 0
    skipped_locked: list[str] = []
    skipped_posted: list[str] = []
    for m in range(1, 13):
        # 마감 잠금된 달은 다시 쓰지 않는다 (확정된 재무제표 보호)
        try:
            _assert_period_unlocked(db, f"{req.year:04d}-{m:02d}-25")
        except HTTPException:
            skipped_locked.append(f"{req.year:04d}-{m:02d}")
            continue
        # 급여 이력(발령 전 급여)이 따로 없으므로, 이미 반영한 지난 달을 지금 급여로 덮어쓰지 않는다
        ym_key = f"{req.year:04d}-{m:02d}"
        prev_pay = db.query(TxLedger).filter(TxLedger.tx_id == f"PAY-{ym_key}").first()
        if prev_pay is not None and not req.overwrite:
            prev_ins = db.query(TxLedger).filter(TxLedger.tx_id == f"INS-{ym_key}").first()
            skipped_posted.append(ym_key)
            annual_gross += int(prev_pay.supply_amt or 0)
            annual_ins += int(prev_ins.supply_amt or 0) if prev_ins else 0
            posted_rows.extend([r for r in (prev_pay, prev_ins) if r is not None])
            continue
        m_cfg = sched.get(str(m), {"mode": "PROPORTIONAL", "total": 0})
        mode = str(m_cfg.get("mode") or "PROPORTIONAL")
        total = int(m_cfg.get("total") or 0)
        summary, pay_row, ins_row = _upsert_payroll_ledger_month(
            db=db,
            year=req.year,
            month=m,
            bonus_mode=mode,
            bonus_total=total,
            emps=emps,
            entity_type=entity_type,
            rates=rates,
        )
        annual_gross += summary["grossPay"]
        annual_ins += summary["employerIns"]
        posted_rows.extend([pay_row, ins_row])

    db.commit()
    for r in posted_rows:
        db.refresh(r)
    return {
        "ok": True,
        "year": req.year,
        "monthsPosted": 12 - len(skipped_locked) - len(skipped_posted),
        "skippedLockedMonths": skipped_locked,
        "skippedPostedMonths": skipped_posted,
        "annualGrossPay": annual_gross,
        "annualEmployerIns": annual_ins,
        "rows": [serialize_ledger_row(r) for r in posted_rows],
    }


@router.post("/payroll/simulate")
def simulate_bonus(
    req: BonusSimRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "payroll", "급여·보너스 관리")
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    emps = [
        {
            "id": e.emp_id,
            "name": e.name,
            "type": e.employment_type,
            "rawType": e.raw_type,
            "base": int(e.base_salary),
            "meal": int(e.non_tax_meal),
            "carAllowance": int(e.non_tax_car or 0),
            "childcareAllowance": int(e.non_tax_childcare or 0),
            "childcareKids": int(e.childcare_kids if e.childcare_kids is not None else 1),
            "researchAllowance": int(e.non_tax_research or 0),
            "customBonus": int(e.custom_bonus or 0),
            "status": e.status,
        }
        for e in db.query(MasterEmployee).all()
    ]
    rates = _payroll_rate_rows(db)
    return simulate_year_end_bonus(
        company=_payroll_company_cfg(db),
        bonus_total=req.bonusTotal,
        distribution_mode=req.distributionMode,
        target_headcount=req.targetHeadCount,
        employees=emps,
        profit_before=req.profitBefore,
        entity_type=cfg.get("biz_type", "CORP"),
        is_sme=cfg.get("is_sme", "true").lower() == "true",
        active_rates=rates,
    )


@router.post("/grants/sync")
async def sync_grants(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "grants", "지원사업 조회·반영")
    persisted_ai = _load_persisted_ai_config(db)
    return await sync_grants_for_company(db, fetch_external=True, runtime_ai=persisted_ai)


@router.patch("/grants/{grant_id}")
def toggle_grant(
    grant_id: str,
    req: GrantPatchRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "grants", "지원사업 조회·반영")
    row = db.query(GrantMatched).filter(GrantMatched.grant_id == grant_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="지원사업을 찾을 수 없습니다.")
    row.apply_to_sim = req.apply
    db.commit()
    return {"id": row.grant_id, "apply": bool(row.apply_to_sim)}


@router.post("/tax-rates")
def create_rate(
    req: RateCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, user, "taxrates_edit", "세율·4대보험 등록 및 승인")
    rule_id = req.id.strip()
    cat = req.cat.strip()
    val = req.val.strip()
    basis = req.basis.strip()
    if not rule_id or not cat or not val or not basis:
        raise HTTPException(status_code=400, detail="세율 코드·항목·요율·근거 법령을 모두 입력하세요.")
    try:
        eff_date = date.fromisoformat(req.effFrom.strip()[:10]).isoformat()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="시행 시작일은 YYYY-MM-DD 형식이어야 합니다.") from exc
    if db.query(ConfigTaxRate).filter(ConfigTaxRate.rule_id == rule_id).first():
        raise HTTPException(status_code=409, detail="동일한 RULE_ID가 이미 존재합니다.")
    payload = req.model_dump()
    payload.update({"id": rule_id, "cat": cat, "effFrom": eff_date, "val": val, "basis": basis, "actor": user.email})
    return {"rate": add_active_rate(db, payload)}


@router.post("/tax-rates/{rule_id}/approve")
def approve_rate(
    rule_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, user, "taxrates_edit", "세율·4대보험 등록 및 승인")
    res = approve_draft_rate(db, rule_id, user.email)
    if not res:
        raise HTTPException(status_code=404, detail="승인 대기 중인 개정 초안을 찾을 수 없습니다.")
    return res


AI_PROVIDERS = {"gemini", "openai", "claude", "custom"}
AI_SECRET_KEYS = {"ai_key_gemini", "ai_key_openai", "ai_key_claude", "ai_key_custom"}
SECRET_CONFIG_KEYS = {"google_client_secret", "smtp_gmail_app_password", "bizinfo_api_key"} | AI_SECRET_KEYS


def _upsert_company_cfg(db: Session, key: str, value: str) -> None:
    row = db.query(CompanyConfig).filter(CompanyConfig.key == key).first()
    if row:
        row.value = value
    else:
        db.add(CompanyConfig(key=key, value=value, description=key))


def _load_persisted_ai_config(db: Session) -> dict[str, Any]:
    settings = get_settings()
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    provider = str(cfg.get("ai_provider") or settings.ai_default_provider or "gemini").strip().lower()
    if provider not in AI_PROVIDERS:
        provider = "gemini"
    fallback = str(cfg.get("ai_fallback") or settings.ai_fallback_provider or "openai").strip().lower()
    if fallback not in AI_PROVIDERS:
        fallback = "openai"
    return {
        "provider": provider,
        "fallback": fallback,
        "model": str(cfg.get("ai_model") if "ai_model" in cfg else settings.ai_model or "").strip(),
        "fallbackModel": str(cfg.get("ai_fallback_model") or "").strip(),
        "endpoint": str(cfg.get("ai_endpoint") if "ai_endpoint" in cfg else settings.ai_endpoint or "").strip(),
        "keys": {
            "gemini": str(cfg.get("ai_key_gemini") or settings.gemini_api_key or "").strip(),
            "openai": str(cfg.get("ai_key_openai") or settings.openai_api_key or "").strip(),
            "claude": str(cfg.get("ai_key_claude") or settings.claude_api_key or "").strip(),
            "custom": str(cfg.get("ai_key_custom") or settings.custom_api_key or "").strip(),
        },
    }


def _serialize_ai_settings(ai_cfg: dict[str, Any]) -> dict[str, Any]:
    keys = ai_cfg.get("keys") or {}
    return {
        "provider": ai_cfg.get("provider", "gemini"),
        "fallback": ai_cfg.get("fallback", "openai"),
        "model": ai_cfg.get("model", ""),
        "fallbackModel": ai_cfg.get("fallbackModel", ""),
        "endpoint": ai_cfg.get("endpoint", ""),
        "hasKeys": {p: bool(str(keys.get(p) or "").strip()) for p in AI_PROVIDERS},
        "maskedKeys": {p: mask_secret(str(keys.get(p) or "").strip()) for p in AI_PROVIDERS},
    }


def _merge_runtime_ai_config(db: Session, incoming: dict[str, Any] | None) -> dict[str, Any]:
    merged = _load_persisted_ai_config(db)
    inc = incoming or {}
    prov = str(inc.get("provider") or "").strip().lower()
    if prov in AI_PROVIDERS:
        merged["provider"] = prov
    fb = str(inc.get("fallback") or "").strip().lower()
    if fb in AI_PROVIDERS:
        merged["fallback"] = fb
    if inc.get("model") is not None:
        m = str(inc.get("model") or "").strip()
        if m:
            merged["model"] = m
    if inc.get("fallbackModel") is not None:
        fm = str(inc.get("fallbackModel") or "").strip()
        if fm:
            merged["fallbackModel"] = fm
    if inc.get("endpoint") is not None:
        ep = str(inc.get("endpoint") or "").strip()
        if ep:
            merged["endpoint"] = ep
    inc_keys = inc.get("keys")
    if isinstance(inc_keys, dict):
        for p in AI_PROVIDERS:
            val = str(inc_keys.get(p) or "").strip()
            if val:
                merged["keys"][p] = val
    return merged


@router.put("/settings/ai")
def save_ai_settings(
    req: AiSettingsPatchRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, _user, "AI 공급자 및 API 키 설정은 관리자만 수정할 수 있습니다.")
    if req.provider is not None:
        prov = req.provider.strip().lower()
        if prov not in AI_PROVIDERS:
            raise HTTPException(status_code=400, detail="지원하지 않는 AI 공급자입니다.")
        _upsert_company_cfg(db, "ai_provider", prov)
    if req.fallback is not None:
        fb = req.fallback.strip().lower()
        if fb and fb not in AI_PROVIDERS:
            raise HTTPException(status_code=400, detail="지원하지 않는 폴백 AI 공급자입니다.")
        _upsert_company_cfg(db, "ai_fallback", fb)
    if req.model is not None:
        _upsert_company_cfg(db, "ai_model", req.model.strip())
    if req.fallbackModel is not None:
        _upsert_company_cfg(db, "ai_fallback_model", req.fallbackModel.strip())
    if req.endpoint is not None:
        _upsert_company_cfg(db, "ai_endpoint", req.endpoint.strip())
    if req.keys:
        for p, val in req.keys.items():
            pname = str(p).strip().lower()
            if pname in AI_PROVIDERS and str(val or "").strip():
                _upsert_company_cfg(db, f"ai_key_{pname}", str(val).strip())
    if req.clearKeys:
        for p in req.clearKeys:
            pname = str(p).strip().lower()
            if pname in AI_PROVIDERS:
                _upsert_company_cfg(db, f"ai_key_{pname}", "")
    db.commit()
    return {"aiSettings": _serialize_ai_settings(_load_persisted_ai_config(db))}


@router.post("/ai/test")
async def ai_test_connection(
    req: AiSettingsPatchRequest | None = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, _user, "AI 공급자 연결 테스트는 관리자만 실행할 수 있습니다.")
    incoming = req.model_dump(exclude_none=True) if req else {}
    merged = _merge_runtime_ai_config(db, incoming)
    return await test_jeolse_ai_connection(merged)


def _user_allowed_search_domains(db: Session, user: User) -> set[str]:
    if _is_admin_user(db, user):
        return {
            "workflow",
            "mdm",
            "engineering",
            "inventory",
            "purchasing",
            "sales",
            "production",
            "quality",
            "as",
            "ledger",
            "payroll",
            "expense",
            "hr",
        }
    domains: set[str] = set()
    if user_has_permission(db, user, "workflow_use"):
        domains.add("workflow")
    if user_has_permission(db, user, "mdm_view"):
        domains.add("mdm")
    if user_has_permission(db, user, "eng_view"):
        domains.add("engineering")
    if user_has_permission(db, user, "inv_view"):
        domains.add("inventory")
    if user_has_permission(db, user, "purch_view"):
        domains.add("purchasing")
    if user_has_permission(db, user, "sales_view"):
        domains.add("sales")
    if user_has_permission(db, user, "prod_view"):
        domains.add("production")
    if user_has_permission(db, user, "qc_view"):
        domains.add("quality")
    if user_has_permission(db, user, "as_view"):
        domains.add("as")
    if user_has_permission(db, user, "dashboard") or user_has_permission(db, user, "ledger_view") or user_has_permission(db, user, "ledger_edit"):
        domains.add("ledger")
    if user_has_permission(db, user, "payroll"):
        domains.add("payroll")
    if user_has_permission(db, user, "expense"):
        domains.add("expense")
    if user_has_permission(db, user, "hr_self") or user_has_permission(db, user, "hr_team") or user_has_permission(db, user, "hr_admin"):
        domains.add("hr")
    return domains


@router.get("/search")
def erp_global_search(
    q: str = Query(default=""),
    limit: int = Query(default=25, ge=1, le=60),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed = _user_allowed_search_domains(db, current_user)
    return global_erp_search(db, current_user, q, allowed, limit=limit)


@router.post("/ai/chat")
async def ai_chat(
    req: AiChatRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "ai_chat", "절세AI 챗봇 사용")
    enriched_context = dict(req.context or {})
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    enriched_context.setdefault("company", cfg.get("company_name", "(주)퍼펙트텍"))
    enriched_context.setdefault("bizType", cfg.get("biz_type", "CORP"))
    enriched_context.setdefault("isSme", cfg.get("is_sme", "true").lower() == "true")

    can_ledger = (
        _is_admin_user(db, _user)
        or user_has_permission(db, _user, "dashboard")
        or user_has_permission(db, _user, "ledger_view")
        or user_has_permission(db, _user, "ledger_edit")
    )
    if can_ledger:
        # 절세AI 손익 답변도 확정 전표만 집계한다
        raw_ledger = [
            serialize_ledger_row(r)
            for r in db.query(TxLedger)
            .filter(TxLedger.confirmed != "N")
            .order_by(TxLedger.tx_date.desc(), TxLedger.tx_id.desc())
            .all()
        ]
        sel_year_raw = enriched_context.get("selectedYear")
        sel_year = int(sel_year_raw) if isinstance(sel_year_raw, (int, float, str)) and str(sel_year_raw).isdigit() else None
        sel_months_raw = enriched_context.get("selectedMonths")
        sel_months = [int(m) for m in sel_months_raw if str(m).isdigit()] if isinstance(sel_months_raw, list) else None
        enriched_context["liveLedger"] = build_live_ledger_ai_context(
            question=req.question,
            ledger_rows=raw_ledger,
            selected_year=sel_year,
            selected_months=sel_months,
            today=date.today(),
        )

    if _is_admin_user(db, _user) or user_has_permission(db, _user, "payroll"):
        # 재직자만 센다 (휴직자는 인원에 넣되 급여 합계에서는 뺀다)
        emps_all = db.query(MasterEmployee).filter(MasterEmployee.status.in_(["ACTIVE", "ON_LEAVE"])).all()
        emps = [e for e in emps_all if str(e.status or "ACTIVE").upper() == "ACTIVE"]
        enriched_context.setdefault(
            "payrollSummary",
            {
                "employeeCount": len(emps_all),
                "onLeaveCount": len(emps_all) - len(emps),
                "youthCount": sum(1 for e in emps if str(e.is_youth or "N").upper() == "Y"),
                "monthlyBaseTotal": sum(int(e.base_salary or 0) for e in emps),
            },
        )

    if _is_admin_user(db, _user) or user_has_permission(db, _user, "workflow_use"):
        radar = build_workflow_radar(db, _user, is_admin=_is_admin_user(db, _user))
        bottleneck_list = [
            {
                "caseNo": c["caseNo"],
                "title": c["title"],
                "blueprintCode": c["blueprintCode"],
                "state": c["state"],
                "bottleneckNodes": [
                    {
                        "dept": b["dept"],
                        "title": b["title"],
                        "assignee": b["assigneeName"],
                        "reasons": b["bottleneckReasons"],
                        "overdueHours": b["overdueHours"],
                        "score": b["bottleneckScore"],
                    }
                    for b in c["bottleneckNodes"]
                ],
            }
            for c in radar["cases"]
            if c["hasBottleneck"]
        ]
        enriched_context["workflowBottlenecks"] = {
            "kpis": radar["kpis"],
            "deptRanking": radar["deptRanking"],
            "bottleneckCases": bottleneck_list,
        }

    is_adm = _is_admin_user(db, _user)
    erp_p2: dict[str, Any] = {}
    if is_adm or user_has_permission(db, _user, "inv_view"):
        inv_ov = get_inventory_overview(db)
        erp_p2["inventory"] = {
            "totalValuationKrw": inv_ov["kpis"]["totalValuationKrw"],
            "redAlerts": [
                {"itemCode": i["itemCode"], "itemName": i["itemName"], "availableQty": i["availableQty"], "safetyStock": i["safetyStock"]}
                for i in inv_ov["itemSummary"]
                if i["ddmrpStatus"] == "RED"
            ],
        }
    if is_adm or user_has_permission(db, _user, "purch_view"):
        purch_ov = get_purchasing_overview(db)
        erp_p2["purchasing"] = purch_ov["kpis"]
    if is_adm or user_has_permission(db, _user, "eng_view"):
        eng_ov = get_engineering_overview(db)
        erp_p2["engineering"] = {
            "baselineCount": len(eng_ov["baselines"]),
            "activeEcos": [
                {"ecoNo": e["ecoNo"], "title": e["title"], "state": e["state"], "estCostDeltaKrw": e["estCostDeltaKrw"]}
                for e in eng_ov["ecos"]
                if e["state"] != "RELEASED"
            ],
        }
    if erp_p2:
        enriched_context["erpPhase2"] = erp_p2

    erp_p3: dict[str, Any] = {}
    if is_adm or user_has_permission(db, _user, "sales_view"):
        sal_ov = get_sales_overview(db)
        erp_p3["sales"] = sal_ov["kpis"]
    if is_adm or user_has_permission(db, _user, "prod_view"):
        prd_ov = get_production_overview(db)
        erp_p3["production"] = prd_ov["kpis"]
    if erp_p3:
        enriched_context["erpPhase3"] = erp_p3

    erp_p4: dict[str, Any] = {}
    if is_adm or user_has_permission(db, _user, "qc_view"):
        qc_ov = get_quality_overview(db)
        erp_p4["quality"] = qc_ov["kpis"]
    if is_adm or user_has_permission(db, _user, "as_view"):
        as_ov = get_as_overview(db)
        erp_p4["as"] = as_ov["kpis"]
    if erp_p4:
        enriched_context["erpPhase4"] = erp_p4

    allowed_domains = _user_allowed_search_domains(db, _user)
    enriched_context["erpIntelligence"] = build_erp_ai_intelligence(
        db,
        _user,
        req.question,
        allowed_domains,
        history=req.history,
    )

    merged = _merge_runtime_ai_config(db, req.aiConfig)
    ai_res = await answer_jeolse_ai(req.question, enriched_context, merged, history=req.history)

    # Sprint 5 UX Fix (#2): Auto-persist conversation turn into AiChatSession on the server
    try:
        user_msg = {"role": "user", "text": req.question}
        asst_msg = {
            "role": "assistant",
            "source": str(ai_res.get("source") or "절세AI"),
            "text": str(ai_res.get("answer") or ""),
            "actions": list(ai_res.get("actions") or []),
        }
        now_utc = datetime.now(timezone.utc)
        sess_row = None
        if req.sessionId:
            sess_row = (
                db.query(AiChatSession)
                .filter(AiChatSession.id == req.sessionId, AiChatSession.user_email == _user.email)
                .first()
            )
        if sess_row is not None:
            existing_msgs = list(sess_row.messages_json or [])
            updated_msgs = existing_msgs + [user_msg, asst_msg]
            sess_row.messages_json = updated_msgs
            sess_row.message_count = len(updated_msgs)
            if not sess_row.title or sess_row.title == "새 대화":
                sess_row.title = _derive_chat_title(updated_msgs, None)
            sess_row.updated_at = now_utc
        else:
            init_msgs = [user_msg, asst_msg]
            sess_row = AiChatSession(
                id=str(uuid4()),
                user_email=_user.email,
                title=_derive_chat_title(init_msgs, None),
                is_pinned=False,
                messages_json=init_msgs,
                message_count=len(init_msgs),
                created_at=now_utc,
                updated_at=now_utc,
            )
            db.add(sess_row)
        db.commit()
        db.refresh(sess_row)
        ai_res["sessionId"] = sess_row.id
        ai_res["session"] = _serialize_chat_session(sess_row, include_messages=False)
    except Exception:
        db.rollback()
    return ai_res


# ==================== Phase 1: Workflow Engine · MDM · Period Lock · TechMentor PLM Bridge ====================


class WorkflowBlueprintCreateRequest(BaseModel):
    code: str
    category: str = "ERP"
    name: str
    description: str = ""
    nodes: list[dict[str, Any]]
    requiredDocuments: list[str] = []
    layout: dict[str, Any] | None = None
    publishNow: bool = True


class WorkflowBlueprintDraftUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    category: str | None = None
    nodes: list[dict[str, Any]]
    requiredDocuments: list[str] = []
    layout: dict[str, Any] | None = None
    expectedVersion: int | None = None


class WorkflowBlueprintPublishRequest(BaseModel):
    expectedVersion: int | None = None


class WorkflowCaseReturnRequest(BaseModel):
    targetNodeKey: str
    reason: str = ""
    expectedVersion: int | None = None


class WorkflowCaseInsertNodeRequest(BaseModel):
    anchorNodeKey: str
    placement: Literal["AFTER", "BEFORE", "PARALLEL"] = "AFTER"
    title: str
    role: str = ""
    dept: str = "공통"
    nodeType: Literal["REVIEW", "APPROVE", "CONSENSUS", "CC"] = "REVIEW"
    slaHours: int = Field(ge=1, le=720, default=24)
    system: Literal["JEOLSEMIEIN", "TECHMENTOR"] = "JEOLSEMIEIN"
    assigneeId: int | None = None


class WorkflowCaseCreateRequest(BaseModel):
    blueprintCode: str
    title: str
    body: str = ""
    facts: dict[str, Any] = {}
    priority: Literal["LOW", "NORMAL", "HIGH", "URGENT"] = "NORMAL"


class WorkflowTaskActionRequest(BaseModel):
    action: Literal["APPROVE", "REJECT", "HOLD", "RESUME", "REASSIGN", "NUDGE"]
    comment: str = ""
    expectedVersion: int | None = None
    reassignUserId: int | None = None


class WorkflowResubmitRequest(BaseModel):
    strategy: Literal["RESET_ALL", "RESET_AFFECTED", "ONLY_REJECTORS"] = "RESET_AFFECTED"
    body: str = ""
    facts: dict[str, Any] | None = None


class MdmItemRequest(BaseModel):
    itemCode: str
    name: str
    itemType: Literal["RAW", "SEMI", "FINISHED", "SERVICE", "CONSUMABLE"] = "RAW"
    spec: str = ""
    uom: str = "EA"
    standardCost: int = Field(ge=0, default=0)
    currency: str = "KRW"
    leadTimeDays: int = Field(ge=0, default=7)
    safetyStock: float = Field(ge=0.0, default=0.0)
    techmentorPartId: str = ""
    revLabel: str = "Rev.A"


class MdmPartnerRequest(BaseModel):
    partnerCode: str
    name: str
    bizNo: str = ""
    partnerType: Literal["CUSTOMER", "SUPPLIER", "BOTH"] = "BOTH"
    contactName: str = ""
    contactEmail: str = ""
    contactPhone: str = ""
    paymentTerms: str = "NET30"
    currency: str = "KRW"
    creditLimit: int = Field(ge=0, default=0)


class MdmCurrencyUpsertRequest(BaseModel):
    currency: str
    krwRate: float = Field(gt=0)
    effectiveDate: str = ""


class PeriodLockRequest(BaseModel):
    periodYm: str
    locked: bool = True
    note: str = ""


class PlmBindingUpdateRequest(BaseModel):
    baseUrl: str = "http://localhost:8001"
    ownerTenantId: str = ""
    technicalFieldId: str = ""
    collectionId: str = ""
    packageScopeKey: str = "core:"
    sharedSecret: str = ""
    enabled: bool = False


class PlmIdentityMapRequest(BaseModel):
    erpUserId: int
    techmentorActorId: str = ""
    techmentorEmail: str = ""
    verified: bool = True


def _serialize_item(it: ErpItem) -> dict[str, Any]:
    return {
        "id": it.id,
        "itemCode": it.item_code,
        "name": it.name,
        "itemType": it.item_type,
        "spec": it.spec,
        "uom": it.uom,
        "standardCost": int(it.standard_cost),
        "currency": it.currency,
        "leadTimeDays": int(it.lead_time_days),
        "safetyStock": float(it.safety_stock),
        "techmentorPartId": it.techmentor_part_id,
        "revLabel": it.rev_label,
        "isActive": bool(it.is_active),
    }


def _serialize_partner(p: ErpPartner) -> dict[str, Any]:
    return {
        "id": p.id,
        "partnerCode": p.partner_code,
        "name": p.name,
        "bizNo": p.biz_no,
        "partnerType": p.partner_type,
        "contactName": p.contact_name,
        "contactEmail": p.contact_email,
        "contactPhone": p.contact_phone,
        "paymentTerms": p.payment_terms,
        "currency": p.currency,
        "creditLimit": int(p.credit_limit),
        "isActive": bool(p.is_active),
    }


@router.get("/workflow/radar")
def get_workflow_radar(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "workflow_use", "워크플로우 조회·결재")
    return build_workflow_radar(
        db,
        current_user,
        allowed_domains=_user_allowed_search_domains(db, current_user),
        is_admin=_is_admin_user(db, current_user),
    )


@router.get("/workflow/directory")
def get_workflow_directory(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "workflow_use", "워크플로우 조회·결재")
    return {"users": list_workflow_directory(db)}


@router.get("/workflow/blueprints")
def get_workflow_blueprints(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "workflow_use", "워크플로우 조회·결재")
    return {"blueprints": list_blueprints(db)}


@router.post("/workflow/blueprints")
def create_workflow_blueprint(
    req: WorkflowBlueprintCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "관리자만 새 워크플로우 블루프린트를 등록할 수 있습니다.")
    try:
        bp = create_blueprint(db, req.model_dump(), current_user)
        return {"blueprint": bp}
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/workflow/blueprints/{wf_id}/draft")
def patch_workflow_blueprint_draft(
    wf_id: str,
    req: WorkflowBlueprintDraftUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "관리자만 워크플로우 초안을 수정할 수 있습니다.")
    try:
        bp = update_blueprint_draft(db, wf_id, req.model_dump(), current_user)
        return {"blueprint": bp}
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        detail = str(exc)
        code = 404 if "찾을 수 없습니다" in detail else 400
        raise HTTPException(status_code=code, detail=detail) from exc


@router.post("/workflow/blueprints/{wf_id}/publish")
def publish_workflow_blueprint(
    wf_id: str,
    req: WorkflowBlueprintPublishRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "관리자만 워크플로우 버전을 발행할 수 있습니다.")
    try:
        return publish_blueprint(
            db,
            wf_id,
            current_user,
            expected_version=(req.expectedVersion if req else None),
        )
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        detail = str(exc)
        code = 404 if "찾을 수 없습니다" in detail else 400
        raise HTTPException(status_code=code, detail=detail) from exc


@router.post("/workflow/blueprints/{wf_id}/retire")
def retire_workflow_blueprint(
    wf_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "관리자만 워크플로우를 종료(RETIRE)할 수 있습니다.")
    try:
        return {"blueprint": retire_blueprint(db, wf_id)}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/workflow/blueprints/{wf_id}")
def delete_workflow_blueprint(
    wf_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "관리자만 워크플로우 블루프린트를 삭제할 수 있습니다.")
    try:
        return delete_blueprint(db, wf_id)
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/workflow/completed")
def get_completed_workflows_archive_route(
    q: str = Query(default=""),
    status: str = Query(default="ALL"),
    archiveScope: str = Query(default="ALL"),
    blueprintCode: str = Query(default=""),
    dateFrom: str = Query(default=""),
    dateTo: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "workflow_use", "완료된 워크플로우 보관함 열람")
    return list_completed_workflows(
        db,
        current_user,
        is_admin=_is_admin_user(db, current_user),
        q=q,
        status_filter=status,
        archive_scope=archiveScope,
        blueprint_code=blueprintCode,
        date_from=dateFrom,
        date_to=dateTo,
        page=page,
        page_size=pageSize,
    )


@router.put("/workflow/completed/{case_id}")
def put_completed_workflow_archive_route(
    case_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "완료된 워크플로우 편집은 관리자만 가능합니다.")
    try:
        res = update_completed_workflow_admin(db, case_id, payload, current_user)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="WORKFLOW_ARCHIVE",
            action="UPDATE",
            entity_type="WORKFLOW_CASE",
            entity_id=res["case"]["caseNo"],
            summary=f"완료 보관함 관리자 수정 ({res['case']['title']} · {res['case']['state']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/workflow/completed/{case_id}")
def delete_completed_workflow_archive_route(
    case_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "완료된 워크플로우 삭제는 관리자만 가능합니다.")
    try:
        res = delete_completed_workflow_admin(db, case_id, current_user)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="WORKFLOW_ARCHIVE",
            action="DELETE",
            entity_type="WORKFLOW_CASE",
            entity_id=res["caseNo"],
            summary=f"완료 보관함 관리자 삭제 ({res['title']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/workflow/cases/{case_id}")
def get_workflow_case(
    case_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "workflow_use", "워크플로우 조회·결재")
    from app.models import ErpWorkflowCase

    case = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="워크플로우 케이스를 찾을 수 없습니다.")
    detail = evaluate_case_detail(db, case)
    if not is_workflow_case_visible(
        detail,
        current_user,
        allowed_domains=_user_allowed_search_domains(db, current_user),
        is_admin=_is_admin_user(db, current_user),
    ):
        raise HTTPException(status_code=403, detail="해당 워크플로우 케이스를 조회할 권한이 없습니다.")
    return {"case": detail}


@router.post("/workflow/cases")
def start_workflow_case(
    req: WorkflowCaseCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "workflow_use", "워크플로우 조회·결재")
    if not req.title.strip():
        raise HTTPException(status_code=400, detail="워크플로우 제목을 입력하세요.")
    try:
        case = create_workflow_case(
            db,
            blueprint_code=req.blueprintCode,
            title=req.title,
            author=current_user,
            body=req.body,
            facts=req.facts,
            priority=req.priority,
        )
        db.commit()
        db.refresh(case)
        return {"case": evaluate_case_detail(db, case)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/workflow/cases/{case_id}/tasks/{task_id}/action")
def workflow_task_action(
    case_id: str,
    task_id: str,
    req: WorkflowTaskActionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "workflow_use", "워크플로우 조회·결재")
    if req.action == "REASSIGN":
        _require_admin_user(db, current_user, "담당자 재배정은 관리자만 수행할 수 있습니다.")
    try:
        case = act_on_task(
            db,
            case_id=case_id,
            task_id=task_id,
            actor=current_user,
            action=req.action,
            comment=req.comment,
            expected_version=req.expectedVersion,
            reassign_user_id=req.reassignUserId,
            is_admin=_is_admin_user(db, current_user),
        )
        return {"case": evaluate_case_detail(db, case)}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/workflow/cases/{case_id}/return")
def workflow_case_return_to_node(
    case_id: str,
    req: WorkflowCaseReturnRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "workflow_use", "워크플로우 선행 단계 회송")
    try:
        case = return_case_to_node(
            db,
            case_id=case_id,
            target_node_key=req.targetNodeKey,
            actor=current_user,
            reason=req.reason,
            expected_version=req.expectedVersion,
        )
        return {"case": evaluate_case_detail(db, case)}
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/workflow/cases/{case_id}/nodes")
def workflow_case_insert_node(
    case_id: str,
    req: WorkflowCaseInsertNodeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "진행 중 프로세스에 단계를 추가하는 것은 관리자만 가능합니다.")
    try:
        case = insert_case_adhoc_node(
            db,
            case_id=case_id,
            anchor_node_key=req.anchorNodeKey,
            placement=req.placement,
            title=req.title,
            role=req.role,
            dept=req.dept,
            node_type=req.nodeType,
            sla_hours=req.slaHours,
            system=req.system,
            assignee_id=req.assigneeId,
            actor=current_user,
        )
        return {"case": evaluate_case_detail(db, case)}
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/workflow/cases/{case_id}/tasks/{task_id}")
def workflow_case_remove_task(
    case_id: str,
    task_id: str,
    reason: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "진행 중 프로세스 단계 삭제는 관리자만 가능합니다.")
    try:
        case = remove_case_node(
            db,
            case_id=case_id,
            task_id=task_id,
            actor=current_user,
            reason=reason,
        )
        return {"case": evaluate_case_detail(db, case)}
    except WorkflowConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/workflow/cases/{case_id}/resubmit")
def workflow_case_resubmit(
    case_id: str,
    req: WorkflowResubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "workflow_use", "워크플로우 조회·결재")
    try:
        case = resubmit_workflow_case(
            db,
            case_id=case_id,
            actor=current_user,
            strategy=req.strategy,
            body=req.body,
            facts=req.facts,
        )
        return {"case": evaluate_case_detail(db, case)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class ApPaymentRequest(BaseModel):
    poId: str
    payDate: str = ""
    amountKrw: float = Field(gt=0)
    method: str = "BANK_TRANSFER"
    note: str = ""


class VendorPriceUpsertRequest(BaseModel):
    partnerCode: str
    itemCode: str
    unitPrice: float = Field(gt=0)
    currency: str = "KRW"
    moq: float = Field(gt=0, default=1.0)
    leadTimeDays: int = Field(ge=0, default=7)
    validUntil: str = "2027-12-31"
    note: str = ""


class ReturnOrderCreateRequest(BaseModel):
    returnKind: Literal["SALES_RETURN", "PURCHASE_RETURN"] = "SALES_RETURN"
    refDocId: str = ""
    refDocNo: str = ""
    partnerCode: str = ""
    itemCode: str
    qty: float = Field(gt=0)
    unitPrice: float | None = None
    warehouseCode: str = ""
    lotNo: str = ""
    returnDate: str = ""
    reason: str = ""


class FixedAssetCreateRequest(BaseModel):
    assetCode: str
    name: str
    category: str = "기계장치"
    acquiredDate: str = ""
    acquisitionCostKrw: float = Field(gt=0)
    salvageValueKrw: float = Field(ge=0, default=1000)
    usefulLifeYears: int = Field(ge=1, le=40, default=5)
    method: Literal["STRAIGHT_LINE", "DECLINING_BALANCE"] = "STRAIGHT_LINE"
    location: str = "본사"


class FixedAssetDepreciateRequest(BaseModel):
    periodYm: str


class StockCountCreateRequest(BaseModel):
    countDate: str = ""
    warehouseCode: str = "WH-RAW"
    itemCode: str
    lotNo: str = ""
    countedQty: float = Field(ge=0)
    note: str = ""


@router.get("/purchasing/ap")
def get_purch_ap(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_view", "매입채무(AP)·에이징 조회")
    return get_ap_overview(db)


@router.post("/purchasing/ap/payments")
def post_purch_ap_payment(
    req: ApPaymentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_edit", "매입채무 대금 지급")
    try:
        return record_ap_payment(db, req.model_dump(), actor_email=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/purchasing/vendors/scorecard")
def get_purch_vendor_scorecard(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_view", "공급사 평가·단가표 조회")
    return get_vendor_scorecard(db)


@router.post("/purchasing/vendors/prices")
def post_purch_vendor_price(
    req: VendorPriceUpsertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_edit", "공급사 계약 단가 등록")
    try:
        return upsert_vendor_price_list(db, req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/erp/returns")
def get_erp_returns(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not (_is_admin_user(db, current_user) or user_has_permission(db, current_user, "sales_view") or user_has_permission(db, current_user, "purch_view")):
        _require_permission(db, current_user, "sales_view", "반품 내역 조회")
    return list_return_orders(db)


@router.post("/erp/returns")
def post_erp_return(
    req: ReturnOrderCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if req.returnKind == "SALES_RETURN":
        _require_permission(db, current_user, "sales_edit", "매출 반품 처리")
    else:
        _require_permission(db, current_user, "purch_edit", "매입 반품 처리")
    try:
        return create_return_order(db, req.model_dump(), actor_email=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/finance/cashflow-13w")
def get_fin_cashflow_13w(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "mdm_view", "13주 통합 현금흐름 조회")
    return get_13week_cashflow(db)


@router.get("/finance/fixed-assets")
def get_fin_fixed_assets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "mdm_view", "고정자산·감가상각 대장 조회")
    return list_fixed_assets(db)


@router.post("/finance/fixed-assets")
def post_fin_fixed_asset(
    req: FixedAssetCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "mdm_edit", "고정자산 등록")
    try:
        return create_fixed_asset(db, req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/finance/fixed-assets/depreciate")
def post_fin_fixed_asset_depr(
    req: FixedAssetDepreciateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "mdm_edit", "월간 감가상각 전표 반영")
    try:
        return post_monthly_depreciation(db, req.periodYm, actor_email=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/inventory/stock-counts")
def get_inv_stock_counts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_view", "재고 실사 이력 조회")
    return list_stock_counts(db)


@router.post("/inventory/stock-counts")
def post_inv_stock_count(
    req: StockCountCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_edit", "재고 실사 차이 조정")
    try:
        return record_stock_count(db, req.model_dump(), actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/inventory/monthly-ledger")
def get_inv_monthly_ledger(
    periodYm: str = Query(default="2026-12"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_view", "월별 재고 수불부 조회")
    return get_monthly_stock_ledger(db, periodYm)


# ==================== Sprint 3-5 Routes: BOM Inline/Import, Prod CRP/Subcontract, QC SPC, AS PM/Timeline ====================


class BomCloneDraftRequest(BaseModel):
    label: str = ""


class BomLineAddRequest(BaseModel):
    childItemCode: str
    quantity: float = Field(gt=0)
    parentKey: str = ""
    positionNo: int = 10
    unit: str = ""
    shareNumerator: int = Field(ge=1, default=1)
    shareDenominator: int = Field(ge=1, default=1)
    occurrenceKey: str = ""
    expectedVersion: int | None = None


class BomLineUpdateRequest(BaseModel):
    quantity: float | None = Field(default=None, gt=0)
    positionNo: int | None = None
    unit: str | None = None
    shareNumerator: int | None = Field(default=None, ge=1)
    shareDenominator: int | None = Field(default=None, ge=1)
    expectedVersion: int | None = None


class SubcontractCreateRequest(BaseModel):
    partnerCode: str
    productItemCode: str
    qtyOrdered: float = Field(gt=0)
    unitFeeKrw: float = Field(gt=0)
    dueDate: str = ""
    orderDate: str = ""
    materials: list[dict[str, Any]] | None = None
    note: str = ""


class SubcontractIssueRequest(BaseModel):
    issueDate: str = ""


class SubcontractCompleteRequest(BaseModel):
    receivedDate: str = ""
    qtyReceived: float | None = Field(default=None, gt=0)


class QcSpecCreateRequest(BaseModel):
    specCode: str
    itemCode: str
    checkItem: str
    nominalValue: float | None = None
    lsl: float
    usl: float
    unit: str = "mm"
    sampleSize: int = Field(ge=1, default=5)
    method: str = "정밀 계측 측정"
    measurements: list[float] = Field(default_factory=list)


class QcSpecMeasurementsRequest(BaseModel):
    values: list[float] = Field(min_length=1)


class AsPmCreateRequest(BaseModel):
    serialNo: str
    title: str
    cycleDays: int = Field(ge=7, default=180)
    nextDueDate: str = ""
    technician: str = "이서비스"
    checklistNote: str = ""


class AsPmCompleteRequest(BaseModel):
    doneDate: str = ""
    checklistNote: str = ""


@router.post("/bom/baselines/{baseline_id}/clone-draft")
def post_bom_clone_draft(
    baseline_id: str,
    req: BomCloneDraftRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_edit", "BOM DRAFT 복제")
    try:
        return clone_baseline_to_draft(db, baseline_id, req.label)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/bom/baselines/{baseline_id}/lines")
def post_bom_add_line(
    baseline_id: str,
    req: BomLineAddRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_edit", "BOM 구성 행 추가")
    try:
        res = add_bom_occurrence(db, baseline_id, req.model_dump())
        record_audit_log(db, actor_email=current_user.email, actor_name=current_user.name, module="ENG", action="CREATE", entity_type="BOM_LINE", entity_id=baseline_id, summary=f"BOM 구성 추가 ({req.childItemCode})")
        return res
    except ValueError as exc:
        msg = str(exc)
        raise HTTPException(status_code=409 if "버전 충돌" in msg else 400, detail=msg) from exc


@router.patch("/bom/baselines/{baseline_id}/lines/{occ_id}")
def patch_bom_update_line(
    baseline_id: str,
    occ_id: str,
    req: BomLineUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_edit", "BOM 구성 행 수정")
    try:
        return update_bom_occurrence(db, baseline_id, occ_id, req.model_dump(exclude_none=True))
    except ValueError as exc:
        msg = str(exc)
        raise HTTPException(status_code=409 if "버전 충돌" in msg else 400, detail=msg) from exc


@router.delete("/bom/baselines/{baseline_id}/lines/{occ_id}")
def del_bom_delete_line(
    baseline_id: str,
    occ_id: str,
    expectedVersion: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_edit", "BOM 구성 행 삭제")
    try:
        return delete_bom_occurrence(db, baseline_id, occ_id, expected_version=expectedVersion)
    except ValueError as exc:
        msg = str(exc)
        raise HTTPException(status_code=409 if "버전 충돌" in msg else 400, detail=msg) from exc


@router.get("/bom/baselines/{baseline_id}/export-csv")
def get_bom_export_csv(
    baseline_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_view", "BOM CSV 내보내기")
    try:
        filename, csv_text = export_bom_csv(db, baseline_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.post("/bom/baselines/{baseline_id}/import")
async def post_bom_import_file(
    baseline_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_edit", "BOM CSV/엑셀 업로드")
    content = await file.read()
    try:
        return import_bom_from_bytes(db, baseline_id, file.filename or "bom.csv", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/production/schedule-crp")
def get_prod_schedule_crp(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_view", "생산 간트·설비부하(CRP) 조회")
    return get_production_schedule_crp(db)


@router.get("/production/subcontracts")
def get_prod_subcontracts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_view", "외주 임가공 목록 조회")
    return list_subcontract_orders(db)


@router.post("/production/subcontracts")
def post_prod_subcontract(
    req: SubcontractCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_edit", "외주 임가공 등록")
    try:
        return create_subcontract_order(db, req.model_dump(), actor_email=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/production/subcontracts/{sub_id}/issue-materials")
def post_prod_subcontract_issue(
    sub_id: str,
    req: SubcontractIssueRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_edit", "외주 사급자재 불출")
    try:
        return issue_subcontract_materials(db, sub_id, req.issueDate, actor_email=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/production/subcontracts/{sub_id}/complete")
def post_prod_subcontract_complete(
    sub_id: str,
    req: SubcontractCompleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_edit", "외주 임가공 완료입고·원장반영")
    try:
        return complete_subcontract_order(db, sub_id, req.model_dump(), actor_email=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/quality/analytics")
def get_qc_analytics_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "qc_view", "품질 검사기준·파레토·Cpk 분석")
    return get_quality_analytics(db)


@router.post("/quality/specs")
def post_qc_spec(
    req: QcSpecCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "qc_edit", "품질 검사기준서 등록")
    try:
        return create_qc_spec(db, req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/quality/specs/{spec_id}/measurements")
def post_qc_spec_measurements(
    spec_id: str,
    req: QcSpecMeasurementsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "qc_edit", "검사기준 실측치 입력")
    try:
        return add_qc_spec_measurements(db, spec_id, req.values)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/quality/specs/{spec_id}")
def del_qc_spec(
    spec_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "qc_edit", "품질 검사기준서 삭제")
    try:
        return delete_qc_spec(db, spec_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/as/pm-schedules")
def get_as_pm_schedules_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "as_view", "AS 정기점검(PM) 일정 조회")
    return list_as_pm_schedules(db)


@router.post("/as/pm-schedules")
def post_as_pm_schedule(
    req: AsPmCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "as_edit", "AS 정기점검(PM) 일정 등록")
    try:
        return create_as_pm_schedule(db, req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/as/pm-schedules/{pm_id}/complete")
def post_as_pm_complete(
    pm_id: str,
    req: AsPmCompleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "as_edit", "AS 정기점검(PM) 완료 처리")
    try:
        return complete_as_pm_schedule(db, pm_id, req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/as/serials/{serial_no}/timeline")
def get_as_serial_timeline_route(
    serial_no: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "as_view", "시리얼 생애주기 타임라인 조회")
    try:
        return get_serial_lifecycle_timeline(db, serial_no)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/mdm/picker-catalog")
def get_mdm_picker_catalog(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        _user,
        ["mdm_view", "sales_view", "purch_view", "inv_view", "prod_view", "eng_view", "qc_view", "as_view", "wf_view"],
        "스마트 피커 마스터 조회",
    )
    return get_picker_catalog(db)


# ==================== Sprint 4-2 Routes: Quick-Create, Document CRUD & Data Alerts ====================


class QuickPartnerRequest(BaseModel):
    partnerCode: str = ""
    name: str
    partnerType: Literal["CUSTOMER", "SUPPLIER", "BOTH"] = "CUSTOMER"
    bizNo: str = ""
    contactName: str = ""
    contactEmail: str = ""
    contactPhone: str = ""
    paymentTerms: str = "NET30"
    currency: str = "KRW"
    creditLimit: float = Field(ge=0, default=0.0)


class QuickItemRequest(BaseModel):
    itemCode: str = ""
    name: str
    itemType: Literal["FINISHED", "SEMI", "RAW", "CONSUMABLE", "SERVICE"] = "FINISHED"
    spec: str = ""
    uom: str = "EA"
    standardCost: float = Field(ge=0, default=0.0)
    currency: str = "KRW"
    safetyStock: float = Field(ge=0, default=10.0)
    leadTimeDays: int = Field(ge=0, default=5)


class OrderLinePatch(BaseModel):
    itemCode: str
    qty: float = Field(gt=0)
    unitPrice: float = Field(ge=0)


class SalesOrderPatchRequest(BaseModel):
    partnerCode: str | None = None
    dueDate: str | None = None
    currency: str | None = None
    note: str | None = None
    lines: list[OrderLinePatch] | None = None


class SalesQuotePatchRequest(BaseModel):
    partnerCode: str | None = None
    validUntil: str | None = None
    note: str | None = None
    lines: list[OrderLinePatch] | None = None


class PurchaseOrderPatchRequest(BaseModel):
    partnerCode: str | None = None
    expectedDate: str | None = None
    currency: str | None = None
    note: str | None = None
    lines: list[OrderLinePatch] | None = None


class WorkOrderPatchRequest(BaseModel):
    dueDate: str | None = None
    qtyPlanned: float | None = Field(default=None, gt=0)
    note: str | None = None


class FixedAssetPatchRequest(BaseModel):
    name: str | None = None
    category: str | None = None
    location: str | None = None
    usefulLifeYears: int | None = Field(default=None, ge=1, le=40)
    method: Literal["STRAIGHT_LINE", "DECLINING_BALANCE"] | None = None


class AsPmPatchRequest(BaseModel):
    title: str | None = None
    cycleDays: int | None = Field(default=None, ge=7)
    nextDueDate: str | None = None
    technician: str | None = None
    checklistNote: str | None = None


@router.post("/erp/quick-partner")
def post_erp_quick_partner(
    req: QuickPartnerRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["mdm_edit", "sales_edit", "purch_edit", "as_edit"], "거래처 즉시 등록")
    try:
        res = quick_create_partner(db, req.model_dump())
        ptn = res["partner"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="MDM",
            action="QUICK_CREATE_PARTNER",
            entity_type="PARTNER",
            entity_id=ptn["partnerCode"],
            summary=f"거래처 빠른 등록: {ptn['name']} ({ptn['partnerCode']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/erp/quick-item")
def post_erp_quick_item(
    req: QuickItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db, current_user, ["mdm_edit", "sales_edit", "purch_edit", "eng_edit", "inv_edit"], "품목 즉시 등록"
    )
    try:
        res = quick_create_item(db, req.model_dump())
        it = res["item"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="MDM",
            action="QUICK_CREATE_ITEM",
            entity_type="ITEM",
            entity_id=it["itemCode"],
            summary=f"품목 빠른 등록: {it['name']} ({it['itemCode']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class QuickPartnerPatchRequest(BaseModel):
    name: str | None = None
    bizNo: str | None = None
    contactName: str | None = None
    contactEmail: str | None = None
    contactPhone: str | None = None
    paymentTerms: str | None = None
    creditLimit: float | None = Field(default=None, ge=0)


class QuickItemPatchRequest(BaseModel):
    name: str | None = None
    spec: str | None = None
    standardCost: float | None = Field(default=None, ge=0)
    safetyStock: float | None = Field(default=None, ge=0)
    leadTimeDays: int | None = Field(default=None, ge=0)


@router.patch("/erp/quick-partner/{partner_id}")
def patch_erp_quick_partner(
    partner_id: int,
    req: QuickPartnerPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["mdm_edit", "sales_edit", "purch_edit", "as_edit"], "거래처 정보 보완")
    try:
        res = quick_update_partner(db, partner_id, req.model_dump(exclude_none=True))
        ptn = res["partner"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="MDM",
            action="UPDATE_PARTNER",
            entity_type="PARTNER",
            entity_id=ptn["partnerCode"],
            summary=f"거래처 보완 수정: {ptn['name']} ({ptn['partnerCode']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/erp/quick-item/{item_id}")
def patch_erp_quick_item(
    item_id: int,
    req: QuickItemPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db, current_user, ["mdm_edit", "sales_edit", "purch_edit", "eng_edit", "inv_edit"], "품목 정보 보완"
    )
    try:
        res = quick_update_item(db, item_id, req.model_dump(exclude_none=True))
        it = res["item"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="MDM",
            action="UPDATE_ITEM",
            entity_type="ITEM",
            entity_id=it["itemCode"],
            summary=f"품목 보완 수정: {it['name']} ({it['itemCode']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/erp/data-alerts")
def get_erp_data_alerts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed = _user_allowed_search_domains(db, current_user)
    return build_erp_data_alerts(db, allowed)


@router.get("/erp/notifications")
def get_erp_unified_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed = _user_allowed_search_domains(db, current_user)
    return get_unified_notifications(db, current_user, allowed)


@router.get("/erp/audit-logs")
def get_erp_audit_logs(
    module: str = Query(default=""),
    action: str = Query(default=""),
    q: str = Query(default=""),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "전사 감사로그는 관리자만 조회할 수 있습니다.")
    return list_audit_logs(db, module=module, action=action, q=q, limit=limit)


class CustomerPriceUpsertRequest(BaseModel):
    partnerCode: str
    itemCode: str
    unitPrice: float = Field(gt=0)
    currency: str = "KRW"
    minQty: float = Field(gt=0, default=1.0)
    discountPct: float = Field(ge=0, le=100, default=0.0)
    validFrom: str = "2026-01-01"
    validUntil: str = "2027-12-31"
    note: str = ""


@router.get("/sales/customer-prices")
def get_sales_customer_prices(
    partnerCode: str = Query(default=""),
    itemCode: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_view", "고객사 계약단가표 조회")
    return list_customer_prices(db, partner_code=partnerCode, item_code=itemCode)


@router.get("/sales/customer-prices/lookup")
def get_sales_customer_price_lookup(
    partnerCode: str = Query(default=""),
    itemCode: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_view", "고객사 계약단가 조회")
    return lookup_customer_price(db, partnerCode, itemCode)


@router.post("/sales/customer-prices")
def post_sales_customer_price(
    req: CustomerPriceUpsertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "고객사 계약단가 등록")
    try:
        return upsert_customer_price(
            db, req.model_dump(), actor_email=current_user.email, actor_name=current_user.name
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/sales/customer-prices/{price_id}")
def del_sales_customer_price(
    price_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "고객사 계약단가 삭제")
    try:
        return delete_customer_price(db, price_id, actor_email=current_user.email, actor_name=current_user.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/sales/orders/{so_id}/export-doc")
def get_sales_order_export_doc(
    so_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_view", "수출 영문 송장·포장명세 조회")
    try:
        return get_export_doc_payload(db, so_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/inventory/aging")
def get_inv_aging(
    thresholdDays: int = Query(default=90, ge=1, le=3650),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_view", "장기체화·불용 재고 분석")
    return get_inventory_aging_analysis(db, threshold_days=thresholdDays)


class ErpDocImportCommitRequest(BaseModel):
    docKind: Literal["SO", "QUOTE", "PO"] = "SO"
    autoCreateMissing: bool = True
    allowIncompleteWarnings: bool = True
    rows: list[dict[str, Any]] = Field(default_factory=list)


@router.post("/erp/import/preview")
async def post_erp_import_preview(
    docKind: str = Form("SO"),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    kind = (docKind or "SO").strip().upper()
    if kind == "PO":
        _require_permission(db, current_user, "purch_edit", "구매 발주 파일 일괄 업로드")
    else:
        _require_permission(db, current_user, "sales_edit", "영업 수주·견적 파일 일괄 업로드")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="빈 파일입니다. 내용을 확인해 주세요.")
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="파일 크기는 15MB를 초과할 수 없습니다.")
    try:
        return preview_erp_doc_import(db, kind, file.filename or "upload", content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class ErpDocImportRemapRequest(BaseModel):
    docKind: Literal["SO", "QUOTE", "PO"] = "SO"
    sourceHeaders: list[str] = Field(default_factory=list)
    rawDataRows: list[list[str]] = Field(default_factory=list)
    columnOverrides: dict[str, str] = Field(default_factory=dict)
    metaHints: dict[str, str] = Field(default_factory=dict)


@router.post("/erp/import/remap")
def post_erp_import_remap(
    req: ErpDocImportRemapRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if req.docKind == "PO":
        _require_permission(db, current_user, "purch_edit", "구매 발주 컬럼 재매핑")
    else:
        _require_permission(db, current_user, "sales_edit", "영업 수주·견적 컬럼 재매핑")
    try:
        return remap_erp_doc_import(
            db,
            req.docKind,
            req.sourceHeaders,
            req.rawDataRows,
            req.columnOverrides,
            req.metaHints,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/erp/import/commit")
def post_erp_import_commit(
    req: ErpDocImportCommitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if req.docKind == "PO":
        _require_permission(db, current_user, "purch_edit", "구매 발주 파일 일괄 등록")
    else:
        _require_permission(db, current_user, "sales_edit", "영업 수주·견적 파일 일괄 등록")
    try:
        res = commit_erp_doc_import(
            db,
            req.docKind,
            req.rows,
            req.autoCreateMissing,
            req.allowIncompleteWarnings,
            current_user,
        )
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="IMPORT",
            action="BULK_DOC_IMPORT",
            entity_type=req.docKind,
            entity_id=f"{res.get('createdCount', 0)}건",
            summary=f"{req.docKind} 파일 일괄 등록 {res.get('createdCount', 0)}건 (신규 거래처 {len(res.get('autoCreatedPartners') or [])}, 품목 {len(res.get('autoCreatedItems') or [])})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/erp/import/sample-csv")
def get_erp_import_sample_csv(
    docKind: str = Query(default="SO"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    kind = (docKind or "SO").strip().upper()
    if kind == "PO":
        _require_permission(db, current_user, "purch_view", "발주 예시 양식 다운로드")
    else:
        _require_permission(db, current_user, "sales_view", "수주·견적 예시 양식 다운로드")
    csv_text = build_sample_csv(kind)
    return Response(
        content=csv_text.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="jeolsemiein_{kind.lower()}_sample.csv"'},
    )


@router.patch("/sales/orders/{so_id}")
def patch_sales_order(
    so_id: str,
    req: SalesOrderPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "수주서 수정")
    try:
        res = update_sales_order(db, so_id, req.model_dump(exclude_none=True), actor=current_user)
        so_info = res.get("order") or res.get("so") or {}
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="SALES",
            action="UPDATE_SO",
            entity_type="SALES_ORDER",
            entity_id=so_info.get("soNo") or so_id,
            summary=f"수주서 수정: {so_info.get('soNo') or so_id}",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/sales/orders/{so_id}")
def del_sales_order(
    so_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "수주서 삭제")
    try:
        res = delete_sales_order(db, so_id)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="SALES",
            action="DELETE_SO",
            entity_type="SALES_ORDER",
            entity_id=so_id,
            summary=f"수주서 삭제: {so_id}",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sales/orders/{so_id}/duplicate")
def post_sales_order_duplicate(
    so_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "수주서 복제")
    try:
        return duplicate_sales_order(db, so_id, actor_email=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/sales/quotes/{quote_id}")
def patch_sales_quote(
    quote_id: str,
    req: SalesQuotePatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "견적서 수정")
    try:
        return update_sales_quote(db, quote_id, req.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/sales/quotes/{quote_id}")
def del_sales_quote(
    quote_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "견적서 삭제")
    try:
        return delete_sales_quote(db, quote_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/purchasing/pos/{po_id}")
def patch_purchasing_po(
    po_id: str,
    req: PurchaseOrderPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_edit", "발주서 수정")
    try:
        res = update_purchase_order(db, po_id, req.model_dump(exclude_none=True))
        po_info = res.get("po") or {}
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="PURCHASING",
            action="UPDATE_PO",
            entity_type="PURCHASE_ORDER",
            entity_id=po_info.get("poNo") or po_id,
            summary=f"발주서 수정: {po_info.get('poNo') or po_id}",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/purchasing/pos/{po_id}")
def del_purchasing_po(
    po_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_edit", "발주서 삭제")
    try:
        res = delete_purchase_order(db, po_id)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="PURCHASING",
            action="DELETE_PO",
            entity_type="PURCHASE_ORDER",
            entity_id=po_id,
            summary=f"발주서 삭제: {po_id}",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/purchasing/pos/{po_id}/duplicate")
def post_purchasing_po_duplicate(
    po_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_edit", "발주서 복제")
    try:
        return duplicate_purchase_order(db, po_id, actor_email=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/production/work-orders/{wo_id}")
def patch_prod_wo(
    wo_id: str,
    req: WorkOrderPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_edit", "작업지시 수정")
    try:
        return update_work_order(db, wo_id, req.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/production/work-orders/{wo_id}")
def del_prod_wo(
    wo_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_edit", "작업지시 삭제")
    try:
        return delete_work_order(db, wo_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/production/subcontracts/{sub_id}")
def del_prod_subcontract(
    sub_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_edit", "외주 임가공 삭제")
    try:
        return delete_subcontract_order(db, sub_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/finance/fixed-assets/{asset_id}")
def patch_fin_fixed_asset(
    asset_id: str,
    req: FixedAssetPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "mdm_edit", "고정자산 수정")
    try:
        return update_fixed_asset(db, asset_id, req.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/finance/fixed-assets/{asset_id}")
def del_fin_fixed_asset(
    asset_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "mdm_edit", "고정자산 삭제")
    try:
        return delete_fixed_asset(db, asset_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/as/pm-schedules/{pm_id}")
def patch_as_pm(
    pm_id: str,
    req: AsPmPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "as_edit", "정기점검 일정 수정")
    try:
        return update_as_pm_schedule(db, pm_id, req.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/as/pm-schedules/{pm_id}")
def del_as_pm(
    pm_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "as_edit", "정기점검 일정 삭제")
    try:
        return delete_as_pm_schedule(db, pm_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/erp/document-flow/{doc_type}/{doc_id}")
def get_erp_doc_flow(
    doc_type: str,
    doc_id: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    kind = (doc_type or "").strip().upper()
    perm_map = {
        "QUOTE": "sales_view",
        "SO": "sales_view",
        "PO": "purch_view",
        "WO": "prod_view",
        "SUB": "prod_view",
        "RMA": "as_view",
        "NCR": "qc_view",
        "ECO": "eng_view",
        "ECR": "eng_view",
        "ECN": "eng_view",
    }
    req_perm = perm_map.get(kind)
    if req_perm:
        _require_permission(db, _user, req_perm, f"문서 추적 흐름({kind}) 조회")
    else:
        _require_any_permission(db, _user, list(set(perm_map.values())), "문서 추적 흐름 조회")
    try:
        return get_document_flow(db, doc_type, doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/mdm/summary")
def get_mdm_summary(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "mdm_view", "기준정보(품목·거래처) 조회")
    items = [_serialize_item(i) for i in db.query(ErpItem).order_by(ErpItem.item_code.asc()).all()]
    partners = [_serialize_partner(p) for p in db.query(ErpPartner).order_by(ErpPartner.partner_code.asc()).all()]
    currencies = [
        {"currency": c.currency, "krwRate": float(c.krw_rate), "effectiveDate": c.effective_date}
        for c in db.query(ErpCurrencyRate).order_by(ErpCurrencyRate.currency.asc()).all()
    ]
    locks = [
        {
            "periodYm": l.period_ym,
            "locked": bool(l.locked),
            "lockedBy": l.locked_by,
            "lockedAt": l.locked_at.isoformat() if l.locked_at else "",
            "note": l.note,
        }
        for l in db.query(ErpPeriodLock).order_by(ErpPeriodLock.period_ym.desc()).all()
    ]
    return {"items": items, "partners": partners, "currencies": currencies, "periodLocks": locks}


@router.post("/mdm/items")
def create_mdm_item(
    req: MdmItemRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "mdm_edit", "기준정보(품목·거래처) 수정")
    code = req.itemCode.strip().upper()
    if not code or not req.name.strip():
        raise HTTPException(status_code=400, detail="품목코드와 품명을 입력하세요.")
    if db.query(ErpItem).filter(ErpItem.item_code == code).first():
        raise HTTPException(status_code=409, detail="동일한 품목코드가 이미 존재합니다.")
    item = ErpItem(
        item_code=code,
        name=req.name.strip(),
        item_type=req.itemType,
        spec=req.spec.strip(),
        uom=req.uom.strip() or "EA",
        standard_cost=req.standardCost,
        currency=req.currency.strip().upper() or "KRW",
        lead_time_days=req.leadTimeDays,
        safety_stock=req.safetyStock,
        techmentor_part_id=req.techmentorPartId.strip(),
        rev_label=req.revLabel.strip() or "Rev.A",
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"item": _serialize_item(item)}


@router.put("/mdm/items/{item_id}")
def update_mdm_item(
    item_id: int,
    req: MdmItemRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "mdm_edit", "기준정보(품목·거래처) 수정")
    item = db.query(ErpItem).filter(ErpItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="품목을 찾을 수 없습니다.")
    new_code = req.itemCode.strip().upper() or item.item_code
    if new_code != item.item_code:
        item_refs = _code_refs(db, ITEM_CODE_REFS, item.item_code)
        if item_refs:
            raise HTTPException(
                status_code=409,
                detail=f"품목코드 '{item.item_code}'는 {', '.join(item_refs)}에서 참조 중이므로 코드를 변경할 수 없습니다.",
            )
    item.item_code = new_code
    item.name = req.name.strip() or item.name
    item.item_type = req.itemType
    item.spec = req.spec.strip()
    item.uom = req.uom.strip() or "EA"
    item.standard_cost = req.standardCost
    item.currency = req.currency.strip().upper() or "KRW"
    item.lead_time_days = req.leadTimeDays
    item.safety_stock = req.safetyStock
    item.techmentor_part_id = req.techmentorPartId.strip()
    item.rev_label = req.revLabel.strip() or "Rev.A"
    sync_item_name_references(db, item.item_code, item.name)
    db.commit()
    db.refresh(item)
    record_audit_log(db, actor_email=_user.email, actor_name=_user.name, module="MDM", action="UPDATE", entity_type="ITEM", entity_id=item.item_code, summary=f"품목 마스터 수정 ({item.item_code} · {item.name})")
    return {"item": _serialize_item(item)}


@router.delete("/mdm/items/{item_id}")
def delete_mdm_item(
    item_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "mdm_edit", "기준정보(품목·거래처) 수정")
    item = db.query(ErpItem).filter(ErpItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="품목을 찾을 수 없습니다.")
    refs = _code_refs(db, ITEM_CODE_REFS, item.item_code)
    if refs:
        raise HTTPException(
            status_code=409,
            detail=f"품목 '{item.item_code}'는 {', '.join(refs)}에서 사용 중이므로 삭제할 수 없습니다.",
        )
    code = item.item_code
    db.delete(item)
    db.commit()
    record_audit_log(db, actor_email=_user.email, actor_name=_user.name, module="MDM", action="DELETE", entity_type="ITEM", entity_id=code, summary=f"품목 마스터 삭제 ({code})")
    return {"ok": True}


@router.post("/mdm/partners")
def create_mdm_partner(
    req: MdmPartnerRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "mdm_edit", "기준정보(품목·거래처) 수정")
    code = req.partnerCode.strip().upper()
    if not code or not req.name.strip():
        raise HTTPException(status_code=400, detail="거래처코드와 거래처명을 입력하세요.")
    if db.query(ErpPartner).filter(ErpPartner.partner_code == code).first():
        raise HTTPException(status_code=409, detail="동일한 거래처코드가 이미 존재합니다.")
    p = ErpPartner(
        partner_code=code,
        name=req.name.strip(),
        biz_no=req.bizNo.strip(),
        partner_type=req.partnerType,
        contact_name=req.contactName.strip(),
        contact_email=req.contactEmail.strip(),
        contact_phone=req.contactPhone.strip(),
        payment_terms=req.paymentTerms.strip() or "NET30",
        currency=req.currency.strip().upper() or "KRW",
        credit_limit=req.creditLimit,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return {"partner": _serialize_partner(p)}


@router.put("/mdm/partners/{partner_id}")
def update_mdm_partner(
    partner_id: int,
    req: MdmPartnerRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "mdm_edit", "기준정보(품목·거래처) 수정")
    p = db.query(ErpPartner).filter(ErpPartner.id == partner_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="거래처를 찾을 수 없습니다.")
    new_code = req.partnerCode.strip().upper() or p.partner_code
    if new_code != p.partner_code:
        partner_refs = _code_refs(db, PARTNER_CODE_REFS, p.partner_code)
        if partner_refs:
            raise HTTPException(
                status_code=409,
                detail=f"거래처코드 '{p.partner_code}'는 {', '.join(partner_refs)}에서 참조 중이므로 코드를 변경할 수 없습니다.",
            )
    old_partner_name = p.name
    p.partner_code = new_code
    p.name = req.name.strip() or p.name
    p.biz_no = req.bizNo.strip()
    p.partner_type = req.partnerType
    p.contact_name = req.contactName.strip()
    p.contact_email = req.contactEmail.strip()
    p.contact_phone = req.contactPhone.strip()
    p.payment_terms = req.paymentTerms.strip() or "NET30"
    p.currency = req.currency.strip().upper() or "KRW"
    p.credit_limit = req.creditLimit
    sync_partner_name_references(db, p.partner_code, p.name)
    # 원장·입금·지급은 거래처명으로 묶이므로 상호가 바뀌면 함께 바꿔야 중복 확인과 거래처별 집계가 이어진다
    if old_partner_name and old_partner_name != p.name:
        for t in db.query(TxLedger).filter(TxLedger.vendor == old_partner_name).all():
            t.vendor = p.name
        for pay in db.query(ErpArPayment).filter(ErpArPayment.partner_code == p.partner_code).all():
            pay.partner_name = p.name
        for pay in db.query(ErpApPayment).filter(ErpApPayment.partner_code == p.partner_code).all():
            pay.partner_name = p.name
    db.commit()
    db.refresh(p)
    record_audit_log(db, actor_email=_user.email, actor_name=_user.name, module="MDM", action="UPDATE", entity_type="PARTNER", entity_id=p.partner_code, summary=f"거래처 마스터 수정 ({p.partner_code} · {p.name})")
    return {"partner": _serialize_partner(p)}


import app.models as _erp_models

# 거래처·품목 코드를 참조하는 모든 문서. 코드 변경·삭제 전에 빠짐없이 확인한다.
PARTNER_CODE_REFS = [
    ("ErpSalesQuote", "partner_code", "견적"), ("ErpSalesOrder", "partner_code", "수주"),
    ("ErpPurchaseOrder", "partner_code", "발주"), ("ErpAsAsset", "partner_code", "AS 자산"),
    ("ErpAsTicket", "partner_code", "AS 티켓"), ("ErpAsPmSchedule", "partner_code", "예방점검"),
    ("ErpArPayment", "partner_code", "입금"), ("ErpApPayment", "partner_code", "지급"),
    ("ErpReturnOrder", "partner_code", "반품"), ("ErpVendorPriceList", "partner_code", "매입 단가"),
    ("ErpCustomerPriceList", "partner_code", "판매 단가"), ("ErpSubcontractOrder", "partner_code", "외주"),
    ("ErpEtaxInvoice", "partner_code", "세금계산서"), ("ErpProject", "partner_code", "프로젝트"),
]
ITEM_CODE_REFS = [
    ("ErpBomBaseline", "product_item_code", "BOM"), ("ErpBomOccurrence", "child_item_code", "BOM 구성"),
    ("ErpRoutingStep", "product_item_code", "공정"), ("ErpWorkOrder", "product_item_code", "작업지시"),
    ("ErpStockLot", "item_code", "재고 Lot"), ("ErpInvTxn", "item_code", "재고 이력"),
    ("ErpPurchaseRequest", "item_code", "구매요청"), ("ErpPurchaseOrderLine", "item_code", "발주"),
    ("ErpSalesOrderLine", "item_code", "수주"), ("ErpQcInspection", "item_code", "검사"),
    ("ErpQcSpec", "item_code", "검사 기준"), ("ErpNcrReport", "item_code", "NCR"),
    ("ErpAsAsset", "product_item_code", "AS 자산"), ("ErpAsTicket", "product_item_code", "AS 티켓"),
    ("ErpAsPmSchedule", "product_item_code", "예방점검"), ("ErpReturnOrder", "item_code", "반품"),
    ("ErpVendorPriceList", "item_code", "매입 단가"), ("ErpCustomerPriceList", "item_code", "판매 단가"),
    ("ErpStockCount", "item_code", "재고 실사"), ("ErpSubcontractOrder", "product_item_code", "외주"),
    ("ErpWarehouseTransferOrder", "item_code", "창고 이동"),
]


def _code_refs(db: Session, specs: list[tuple[str, str, str]], code: str) -> list[str]:
    out: list[str] = []
    for model_name, col, label in specs:
        model = getattr(_erp_models, model_name, None)
        if model is None or not hasattr(model, col):
            continue
        if db.query(model).filter(getattr(model, col) == code).first() and label not in out:
            out.append(label)
    return out


@router.delete("/mdm/partners/{partner_id}")
def delete_mdm_partner(
    partner_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "mdm_edit", "기준정보(품목·거래처) 수정")
    p = db.query(ErpPartner).filter(ErpPartner.id == partner_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="거래처를 찾을 수 없습니다.")
    refs = _code_refs(db, PARTNER_CODE_REFS, p.partner_code)
    if refs:
        raise HTTPException(
            status_code=409,
            detail=f"거래처 '{p.partner_code}'는 {', '.join(refs)}에서 사용 중이므로 삭제할 수 없습니다.",
        )
    code = p.partner_code
    db.delete(p)
    db.commit()
    record_audit_log(db, actor_email=_user.email, actor_name=_user.name, module="MDM", action="DELETE", entity_type="PARTNER", entity_id=code, summary=f"거래처 마스터 삭제 ({code})")
    return {"ok": True}


@router.put("/mdm/currencies")
def upsert_mdm_currency(
    req: MdmCurrencyUpsertRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, _user, "mdm_edit", "기준정보(품목·거래처) 수정")
    cur = req.currency.strip().upper()
    if len(cur) < 3:
        raise HTTPException(status_code=400, detail="3자리 통화 코드를 입력하세요 (예: USD, EUR).")
    eff = req.effectiveDate.strip()[:10] or date.today().isoformat()
    row = db.query(ErpCurrencyRate).filter(ErpCurrencyRate.currency == cur).first()
    if row:
        row.krw_rate = req.krwRate
        row.effective_date = eff
    else:
        row = ErpCurrencyRate(currency=cur, krw_rate=req.krwRate, effective_date=eff)
        db.add(row)
    db.commit()
    return {"currency": {"currency": row.currency, "krwRate": float(row.krw_rate), "effectiveDate": row.effective_date}}


@router.post("/mdm/period-locks")
def toggle_mdm_period_lock(
    req: PeriodLockRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "회계·재고 기간 마감 잠금은 관리자만 설정·해제할 수 있습니다.")
    ym = req.periodYm.strip()[:7]
    if not re.match(r"^\d{4}-\d{2}$", ym):
        raise HTTPException(status_code=400, detail="마감 연월은 YYYY-MM 형식이어야 합니다.")
    row = db.query(ErpPeriodLock).filter(ErpPeriodLock.period_ym == ym).first()
    if row:
        row.locked = req.locked
        row.locked_by = current_user.email
        row.note = req.note.strip()
    else:
        row = ErpPeriodLock(period_ym=ym, locked=req.locked, locked_by=current_user.email, note=req.note.strip())
        db.add(row)
    db.commit()
    db.refresh(row)
    record_audit_log(
        db,
        actor_email=current_user.email,
        actor_name=current_user.name,
        module="MDM",
        action="PERIOD_LOCK" if row.locked else "PERIOD_UNLOCK",
        entity_type="PERIOD_LOCK",
        entity_id=row.period_ym,
        summary=f"{row.period_ym} 기간 {'마감 잠금' if row.locked else '잠금 해제'} ({row.note or '-'})",
    )
    return {
        "periodLock": {
            "periodYm": row.period_ym,
            "locked": bool(row.locked),
            "lockedBy": row.locked_by,
            "lockedAt": row.locked_at.isoformat() if row.locked_at else "",
            "note": row.note,
        }
    }


@router.get("/plm/status")
def get_plm_bridge_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "TechMentor PLM 연계 상태는 관리자만 조회할 수 있습니다.")
    binding = get_or_create_binding(db)
    db.commit()
    users = db.query(User).filter(User.is_active.is_(True)).order_by(User.id.asc()).all()
    maps = {m.erp_user_id: m for m in db.query(ErpUserIdentityMap).all()}
    outbox = [
        serialize_outbox(ev)
        for ev in db.query(ErpPlmSyncOutbox).order_by(ErpPlmSyncOutbox.created_at.desc()).limit(20).all()
    ]
    return {
        "binding": serialize_binding(binding),
        "identityMaps": [
            {
                "erpUserId": u.id,
                "erpEmail": u.email,
                "erpName": u.name,
                "erpRole": u.role,
                "techmentorActorId": maps[u.id].techmentor_actor_id if u.id in maps else "",
                "techmentorEmail": maps[u.id].techmentor_email if u.id in maps else u.email,
                "verified": bool(maps[u.id].verified) if u.id in maps else False,
            }
            for u in users
        ],
        "outbox": outbox,
    }


@router.put("/plm/binding")
def save_plm_binding(
    req: PlmBindingUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "TechMentor PLM 연계 설정은 관리자만 수정할 수 있습니다.")
    binding = get_or_create_binding(db)
    binding.base_url = req.baseUrl.strip() or "http://localhost:8001"
    binding.owner_tenant_id = req.ownerTenantId.strip()
    binding.technical_field_id = req.technicalFieldId.strip()
    binding.collection_id = req.collectionId.strip()
    binding.package_scope_key = req.packageScopeKey.strip() or "core:"
    sec = req.sharedSecret.strip()
    if sec and "****" not in sec:
        binding.shared_secret = sec
    binding.enabled = req.enabled
    db.commit()
    db.refresh(binding)
    return {"binding": serialize_binding(binding)}


@router.post("/plm/test-connection")
async def plm_test_connection(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "TechMentor PLM 연결 테스트는 관리자만 실행할 수 있습니다.")
    return await test_techmentor_connection(db)


@router.put("/plm/identity-map")
def upsert_plm_identity_map(
    req: PlmIdentityMapRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "사용자 UUID 매핑은 관리자만 수정할 수 있습니다.")
    if not db.query(User).filter(User.id == req.erpUserId).first():
        raise HTTPException(status_code=404, detail="ERP 사용자를 찾을 수 없습니다.")
    row = db.query(ErpUserIdentityMap).filter(ErpUserIdentityMap.erp_user_id == req.erpUserId).first()
    if row:
        row.techmentor_actor_id = req.techmentorActorId.strip()
        row.techmentor_email = req.techmentorEmail.strip()
        row.verified = req.verified
    else:
        row = ErpUserIdentityMap(
            erp_user_id=req.erpUserId,
            techmentor_actor_id=req.techmentorActorId.strip(),
            techmentor_email=req.techmentorEmail.strip(),
            verified=req.verified,
        )
        db.add(row)
    db.commit()
    return {"ok": True}


@router.post("/plm/handoff")
async def plm_eco_handoff(
    request: Request,
    jeolsemiein_session: str | None = Cookie(default=None),
    x_techmentor_signature: str = Header(default="", alias="X-TechMentor-Signature"),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
    except Exception as exc:
        raise HTTPException(status_code=400, detail="유효하지 않은 JSON 페이로드입니다.") from exc

    binding = get_or_create_binding(db)
    actor: User | None = None
    if x_techmentor_signature:
        if not verify_plm_signature(binding.shared_secret, raw_body, x_techmentor_signature):
            raise HTTPException(status_code=403, detail="TechMentor HMAC 서명 검증에 실패했습니다.")
    else:
        sess = verify_session_token(jeolsemiein_session)
        if not sess:
            raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
        actor = db.query(User).filter(User.id == sess.get("uid"), User.is_active.is_(True)).first()
        if not actor:
            raise HTTPException(status_code=401, detail="유효하지 않은 계정입니다.")
        _require_admin_user(db, actor, "수동 TechMentor 핸드오프는 관리자만 실행할 수 있습니다.")

    case, created = receive_techmentor_handoff(db, payload, actor=actor)
    db.commit()
    db.refresh(case)
    return {"created": created, "case": evaluate_case_detail(db, case)}


@router.post("/plm/outbox/{outbox_id}/retry")
async def plm_outbox_retry(
    outbox_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "Outbox 재전송은 관리자만 실행할 수 있습니다.")
    try:
        ev = await retry_outbox_event(db, outbox_id)
        return {"event": ev}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/plm/outbox/dispatch-pending")
async def plm_outbox_dispatch_pending(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "PLM Outbox 일괄 전송은 관리자만 실행할 수 있습니다.")
    res = await dispatch_pending_outbox_events(db)
    record_audit_log(
        db,
        actor_email=current_user.email,
        actor_name=current_user.name,
        module="PLM",
        action="DISPATCH",
        entity_type="PLM_OUTBOX",
        entity_id="BATCH",
        summary=f"PLM Outbox 일괄 전송 ({res['delivered']}성공/{res['failed']}실패)",
    )
    return res


# ==================== Phase 2: Flexible BOM · TechMentor Sync · Inventory (WM) · Purchasing (MM) ====================


class BomBaselineCreateRequest(BaseModel):
    productItemCode: str
    productName: str = ""
    viewKind: Literal["EBOM", "MBOM", "SBOM"] = "EBOM"
    variantKey: str = "STANDARD"
    baselineLabel: str = "Rev.A"
    sourceBaselineId: str = ""
    state: Literal["DRAFT", "RELEASED", "SUPERSEDED"] = "DRAFT"
    effectivityType: Literal["DATE", "LOT", "SERIAL"] = "DATE"
    effectiveFrom: str = ""
    serialFromNo: int | None = None
    serialToNo: int | None = None
    effectivityLots: list[str] = []
    overlapPolicy: Literal["WARN", "REJECT"] = "WARN"
    techmentorBaselineId: str = ""
    occurrences: list[dict[str, Any]]


class BomDeriveRequest(BaseModel):
    viewKind: Literal["MBOM", "SBOM"] = "MBOM"
    variantKey: str = "LINE-A"
    baselineLabel: str = ""
    viewOnlyItems: list[dict[str, Any]] = []


class BomImpactRequest(BaseModel):
    targetItemCode: str
    fromBaselineId: str = ""
    toBaselineId: str = ""


class EcoCreateRequest(BaseModel):
    changeKind: Literal["ECR", "ECO", "ECN"] = "ECO"
    title: str
    reason: str = ""
    targetItemCode: str
    fromBaselineId: str = ""
    toBaselineId: str = ""
    disposition: Literal["USE_UP", "REWORK", "SCRAP", "IMMEDIATE"] = "USE_UP"
    effectivityMode: Literal["DATE", "LOT", "SERIAL"] = "DATE"
    effectivityValue: str = ""
    techmentorPackageId: str = ""


class InventoryTxnRequest(BaseModel):
    txnType: Literal["RECEIPT", "ISSUE", "TRANSFER", "ADJUST", "SCRAP"] = "RECEIPT"
    txnDate: str = ""
    itemCode: str
    warehouseCode: str = "WH-RAW"
    toWarehouseCode: str = ""
    locationBin: str = ""
    toLocationBin: str = ""
    serialNo: str = ""
    lotNo: str = ""
    qty: float
    unitCost: float | None = None
    postScrapToLedger: bool = False
    refDocType: str = "MANUAL"
    refDocId: str = ""
    note: str = ""


class PurchaseRequestCreateRequest(BaseModel):
    itemCode: str
    qty: float = Field(gt=0)
    requiredDate: str = ""
    reason: str = ""
    sourceRef: Literal["MANUAL", "SAFETY_STOCK", "ECO"] = "MANUAL"


class PurchaseOrderCreateRequest(BaseModel):
    partnerCode: str
    orderDate: str = ""
    expectedDate: str = ""
    currency: str = "KRW"
    exchangeRate: float | None = None
    note: str = ""
    lines: list[dict[str, Any]]


class PurchaseReceiveRequest(BaseModel):
    receiptDate: str = ""
    warehouseCode: str = "WH-RAW"
    lotPrefix: str = ""
    lines: list[dict[str, Any]] = []


class PurchaseMatchInvoiceRequest(BaseModel):
    invoiceDate: str = ""
    invoiceSupplyAmt: float = Field(gt=0)
    invoiceVatAmt: float = Field(ge=0, default=0)
    invoiceNo: str = ""
    tolerancePct: float = Field(ge=0, default=2.0)
    forceApprove: bool = False


@router.get("/bom/overview")
def get_bom_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_view", "설계·BOM·ECO 조회")
    return get_engineering_overview(db)


@router.post("/bom/baselines")
def post_bom_baseline(
    req: BomBaselineCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_edit", "설계·BOM·ECO 편집")
    try:
        bundle, warnings = create_bom_baseline(db, req.model_dump())
        return {"bundle": bundle, "warnings": warnings}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/bom/baselines/{baseline_id}/derive")
def post_bom_derive(
    baseline_id: str,
    req: BomDeriveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_edit", "설계·BOM·ECO 편집")
    try:
        bundle = derive_view_baseline(
            db,
            source_baseline_id=baseline_id,
            view_kind=req.viewKind,
            variant_key=req.variantKey,
            baseline_label=req.baselineLabel,
            view_only_items=req.viewOnlyItems,
        )
        return {"bundle": bundle}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/bom/diff")
def get_bom_diff(
    leftId: str = Query(...),
    rightId: str = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_view", "설계·BOM·ECO 조회")
    try:
        return compare_baselines(db, leftId, rightId)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/bom/impact")
def post_bom_impact(
    req: BomImpactRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_view", "설계·BOM·ECO 조회")
    try:
        return run_change_impact(
            db,
            target_item_code=req.targetItemCode,
            from_baseline_id=req.fromBaselineId,
            to_baseline_id=req.toBaselineId,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/bom/ecos")
def post_bom_eco(
    req: EcoCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_edit", "설계·BOM·ECO 편집")
    try:
        return {"eco": create_eco_order(db, req.model_dump(), current_user)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/bom/ecos/{eco_id}/release")
def post_bom_eco_release(
    eco_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "eng_edit", "설계·BOM·ECO 릴리즈")
    try:
        eco = release_eco_order(db, eco_id, current_user)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="ENG",
            action="RELEASE",
            entity_type="ECO",
            entity_id=eco["ecoNo"],
            summary=f"설계변경 릴리즈 ({eco['ecoNo']} · {eco['targetItemCode']})",
        )
        return {"eco": eco}
    except ValueError as exc:
        msg = str(exc)
        raise HTTPException(status_code=400 if "워크플로우" in msg else 404, detail=msg) from exc


@router.post("/plm/bom-sync")
async def post_plm_bom_sync(
    request: Request,
    jeolsemiein_session: str | None = Cookie(default=None),
    x_techmentor_signature: str = Header(default="", alias="X-TechMentor-Signature"),
    db: Session = Depends(get_db),
):
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body.decode("utf-8")) if raw_body else {}
    except Exception as exc:
        raise HTTPException(status_code=400, detail="유효하지 않은 JSON 페이로드입니다.") from exc

    binding = get_or_create_binding(db)
    actor_email = "techmentor-s2s"
    if x_techmentor_signature:
        if not verify_plm_signature(binding.shared_secret, raw_body, x_techmentor_signature):
            raise HTTPException(status_code=403, detail="TechMentor HMAC 서명 검증에 실패했습니다.")
    else:
        sess = verify_session_token(jeolsemiein_session)
        if not sess:
            raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
        actor = db.query(User).filter(User.id == sess.get("uid"), User.is_active.is_(True)).first()
        if not actor:
            raise HTTPException(status_code=401, detail="유효하지 않은 계정입니다.")
        _require_permission(db, actor, "eng_edit", "TechMentor BOM 양방향 동기화")
        actor_email = actor.email

    try:
        res = sync_bom_with_techmentor(
            db,
            direction=str(payload.get("direction") or "OUTBOUND"),
            baseline_id=str(payload.get("baselineId") or ""),
            incoming_payload=payload.get("payload") if isinstance(payload.get("payload"), dict) else payload,
            actor_email=actor_email,
        )
        record_audit_log(
            db,
            actor_email=actor_email,
            actor_name=actor_email,
            module="PLM",
            action="SYNC",
            entity_type="BOM",
            entity_id=str(res.get("bundle", {}).get("baseline", {}).get("id") or payload.get("baselineId") or ""),
            summary=f"TechMentor BOM {res.get('direction')} 동기화",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/inventory/overview")
def get_inv_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_view", "자재·재고 조회")
    return get_inventory_overview(db)


@router.post("/inventory/txns")
def post_inv_txn(
    req: InventoryTxnRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_edit", "자재 입출고·조정·폐기")
    try:
        return record_inventory_txn(db, req.model_dump(), actor_name=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/inventory/trace/{lot_no}")
def get_inv_lot_trace(
    lot_no: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_view", "자재·재고 Lot 추적")
    try:
        return trace_lot(db, lot_no)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/inventory/auto-pr")
def post_inv_auto_pr(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not (user_has_permission(db, current_user, "inv_edit") or user_has_permission(db, current_user, "purch_edit")):
        _require_permission(db, current_user, "inv_edit", "부족자재 구매요청(PR) 생성")
    return generate_auto_prs_for_shortages(db, actor_name=current_user.email)


@router.get("/purchasing/overview")
def get_purch_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_view", "구매·발주 조회")
    return get_purchasing_overview(db)


@router.post("/purchasing/prs")
def post_purch_pr(
    req: PurchaseRequestCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_edit", "구매요청(PR) 등록")
    try:
        return create_purchase_request(db, req.model_dump(), actor_name=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/purchasing/pos")
def post_purch_po(
    req: PurchaseOrderCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_edit", "발주서(PO) 발행")
    try:
        return create_purchase_order(db, req.model_dump(), actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/purchasing/pos/{po_id}/receive")
def post_purch_receive(
    po_id: str,
    req: PurchaseReceiveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not (user_has_permission(db, current_user, "purch_edit") or user_has_permission(db, current_user, "inv_edit")):
        _require_permission(db, current_user, "purch_edit", "발주 입고(GR) 처리")
    try:
        return receive_purchase_order(
            db,
            po_id=po_id,
            receipt_date=req.receiptDate,
            warehouse_code=req.warehouseCode,
            line_receipts=req.lines,
            lot_prefix=req.lotPrefix,
            actor_name=current_user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/purchasing/pos/{po_id}/match-invoice")
def post_purch_match_invoice(
    po_id: str,
    req: PurchaseMatchInvoiceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_edit", "3-Way 매칭 매입확정")
    if req.forceApprove:
        _require_admin_user(db, current_user, "허용오차 초과 매칭 강제 승인은 관리자만 실행할 수 있습니다.")
    try:
        return match_po_invoice_3way(
            db,
            po_id=po_id,
            invoice_date=req.invoiceDate,
            invoice_supply_amt=req.invoiceSupplyAmt,
            invoice_vat_amt=req.invoiceVatAmt,
            invoice_no=req.invoiceNo,
            tolerance_pct=req.tolerancePct,
            force_approve=req.forceApprove,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/purchasing/pos/{po_id}/cancel")
def post_purch_po_cancel(
    po_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "purch_edit", "발주서(PO) 취소")
    try:
        return cancel_purchase_order(db, po_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Phase 3: Sales (SD) & Production / MES (PP) ====================


class SalesQuoteCreateRequest(BaseModel):
    partnerCode: str
    quoteDate: str = ""
    validUntil: str = ""
    currency: str = "KRW"
    exchangeRate: float | None = None
    note: str = ""
    lines: list[dict[str, Any]]


class SalesOrderCreateRequest(BaseModel):
    quoteId: str = ""
    partnerCode: str = ""
    orderDate: str = ""
    dueDate: str = ""
    currency: str = ""
    exchangeRate: float | None = None
    note: str = ""
    lines: list[dict[str, Any]] = []


class SalesShipRequest(BaseModel):
    shipDate: str = ""
    warehouseCode: str = "WH-FG"
    lines: list[dict[str, Any]] = []


class SalesBillRequest(BaseModel):
    billDate: str = ""
    invoiceNo: str = ""


class ArPaymentRequest(BaseModel):
    payDate: str = ""
    amountKrw: float = Field(gt=0)
    method: str = "BANK_TRANSFER"
    note: str = ""


class WorkOrderCreateRequest(BaseModel):
    productItemCode: str
    qtyPlanned: float = Field(gt=0)
    soId: str = ""
    startDate: str = ""
    dueDate: str = ""
    requireSopApproval: bool = False
    note: str = ""


class WorkOrderIssueRequest(BaseModel):
    issueDate: str = ""


class MesReportRequest(BaseModel):
    stepNo: int = 20
    opName: str = ""
    workCenterCode: str = "WC-ASM"
    reportDate: str = ""
    qtyGood: float = Field(ge=0, default=0)
    qtyScrap: float = Field(ge=0, default=0)
    runHours: float = Field(ge=0, default=0)
    defectReason: str = ""
    operatorName: str = ""


class WorkOrderCompleteRequest(BaseModel):
    completeDate: str = ""
    qtyGood: float = Field(gt=0)
    warehouseCode: str = "WH-FG"


@router.get("/sales/overview")
def get_sal_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_view", "영업·견적·수주·채권 조회")
    return get_sales_overview(db)


@router.post("/sales/quotes")
def post_sal_quote(
    req: SalesQuoteCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "견적 등록")
    try:
        return create_sales_quote(db, req.model_dump(), actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sales/quotes/{quote_id}/cancel")
def post_sal_quote_cancel(
    quote_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "견적서 취소")
    try:
        return cancel_sales_quote(db, quote_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sales/orders")
def post_sal_order(
    req: SalesOrderCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "수주 등록")
    try:
        return create_sales_order(db, req.model_dump(), actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sales/orders/{so_id}/cancel")
def post_sal_order_cancel(
    so_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "수주서 취소")
    try:
        return cancel_sales_order(db, so_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sales/orders/{so_id}/approve-credit")
def post_sal_approve_credit(
    so_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # 여신 보류는 결재(SAL-01) 승인으로 풀리는 것이 원칙이다. 결재 없이 직접 푸는 것은 관리자만 할 수 있다
    if not _is_admin_user(db, current_user):
        _require_permission(db, current_user, "sales_edit", "여신 보류 수주 승인")
        so_row = db.query(ErpSalesOrder).filter(ErpSalesOrder.id == so_id).first()
        case = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.id == (so_row.workflow_case_id if so_row else "")).first() if so_row and so_row.workflow_case_id else None
        if case is None or case.state != "SUCCEEDED":
            raise HTTPException(status_code=403, detail="여신 보류는 여신 결재가 승인되어야 풀 수 있습니다. 결재 없이 해제하려면 관리자에게 요청하세요.")
    try:
        return approve_so_credit_hold(db, so_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sales/orders/{so_id}/ship")
def post_sal_ship(
    so_id: str,
    req: SalesShipRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not (user_has_permission(db, current_user, "sales_edit") or user_has_permission(db, current_user, "inv_edit")):
        _require_permission(db, current_user, "sales_edit", "수주 출하 처리")
    try:
        return ship_sales_order(
            db,
            so_id=so_id,
            ship_date=req.shipDate,
            warehouse_code=req.warehouseCode,
            line_ships=req.lines,
            actor_name=current_user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sales/orders/{so_id}/bill")
def post_sal_bill(
    so_id: str,
    req: SalesBillRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "매출확정 및 세금계산서 반영")
    try:
        return bill_sales_order(db, so_id=so_id, bill_date=req.billDate, invoice_no=req.invoiceNo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sales/orders/{so_id}/payments")
def post_sal_payment(
    so_id: str,
    req: ArPaymentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "sales_edit", "매출채권 수금 등록")
    try:
        return record_ar_payment(
            db,
            so_id=so_id,
            pay_date=req.payDate,
            amount_krw=req.amountKrw,
            method=req.method,
            note=req.note,
            actor_name=current_user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/production/overview")
def get_prod_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_view", "생산·MRP·작업지시 조회")
    return get_production_overview(db)


@router.get("/production/mrp")
def get_prod_mrp(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_view", "MRP 자재소요 전개")
    return run_mrp_explosion(db)


@router.post("/production/mrp/create-prs")
def post_prod_mrp_prs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not (user_has_permission(db, current_user, "prod_edit") or user_has_permission(db, current_user, "purch_edit")):
        _require_permission(db, current_user, "prod_edit", "MRP 부족자재 구매요청 생성")
    return create_prs_from_mrp(db, actor_name=current_user.email)


@router.post("/production/work-orders")
def post_prod_wo(
    req: WorkOrderCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_edit", "작업지시(WO) 생성")
    try:
        return create_work_order(db, req.model_dump(), actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/production/work-orders/{wo_id}/issue-materials")
def post_prod_issue_materials(
    wo_id: str,
    req: WorkOrderIssueRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not (user_has_permission(db, current_user, "prod_edit") or user_has_permission(db, current_user, "inv_edit")):
        _require_permission(db, current_user, "prod_edit", "작업지시 자재불출")
    try:
        return issue_work_order_materials(db, wo_id=wo_id, issue_date=req.issueDate, actor_name=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/production/work-orders/{wo_id}/mes-report")
def post_prod_mes_report(
    wo_id: str,
    req: MesReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_edit", "공정 실적(MES) 보고")
    try:
        return record_mes_progress(db, wo_id=wo_id, payload=req.model_dump(), actor_name=current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/production/work-orders/{wo_id}/complete")
def post_prod_complete(
    wo_id: str,
    req: WorkOrderCompleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_edit", "작업지시 완료 및 완제품 입고")
    try:
        return complete_work_order(
            db,
            wo_id=wo_id,
            complete_date=req.completeDate,
            qty_good=req.qtyGood,
            warehouse_code=req.warehouseCode,
            actor_name=current_user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/production/work-orders/{wo_id}/cancel")
def post_prod_wo_cancel(
    wo_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_edit", "작업지시(WO) 취소")
    try:
        return cancel_work_order(db, wo_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Phase 4: Quality (QM) & AS Service (CS) ====================


class QcInspectionCreateRequest(BaseModel):
    inspType: Literal["IQC", "IPQC", "OQC"] = "IQC"
    inspDate: str = ""
    itemCode: str
    lotNo: str = ""
    refDocType: str = ""
    refDocId: str = ""
    sampleQty: float = Field(gt=0, default=1.0)
    defectQty: float = Field(ge=0, default=0.0)
    result: str = ""
    severity: Literal["MINOR", "MAJOR", "CRITICAL"] = "MAJOR"
    notes: str = ""
    autoCreateNcr: bool = True


class NcrCreateRequest(BaseModel):
    sourceType: Literal["IQC", "IPQC", "OQC", "AS"] = "IQC"
    sourceRef: str = ""
    itemCode: str
    lotNo: str = ""
    defectQty: float = Field(gt=0, default=1.0)
    severity: Literal["MINOR", "MAJOR", "CRITICAL"] = "MAJOR"
    defectDesc: str


class NcrDisposeRequest(BaseModel):
    disposition: Literal["USE_AS_IS", "REWORK", "RETURN_VENDOR", "SCRAP"] = "REWORK"
    scrapDate: str = ""
    warehouseCode: str = "WH-QUAR"
    lotNo: str = ""
    postScrapToLedger: bool = False


class CapaCreateRequest(BaseModel):
    title: str = ""
    containmentD3: str = ""
    rootCauseD4: str = ""
    correctiveD5: str = ""
    preventiveD7: str = ""
    verificationD8: str = ""
    dueDate: str = ""


class CapaUpdateRequest(BaseModel):
    containmentD3: str | None = None
    rootCauseD4: str | None = None
    correctiveD5: str | None = None
    preventiveD7: str | None = None
    verificationD8: str | None = None
    state: Literal["OPEN", "IN_PROGRESS", "VERIFIED", "CLOSED"] | None = None


class GaugeCalibrateRequest(BaseModel):
    calibratedDate: str
    nextDueDate: str
    certNo: str = ""


class AsAssetRegisterRequest(BaseModel):
    serialNo: str
    productItemCode: str
    partnerCode: str = ""
    partnerName: str = ""
    soNo: str = ""
    woNo: str = ""
    lotNo: str = ""
    sbomLabel: str = ""
    sbomBaselineId: str = ""
    shippedDate: str = ""
    warrantyUntil: str = "2027-12-31"
    installSite: str = ""


class AsTicketCreateRequest(BaseModel):
    serialNo: str
    productItemCode: str = ""
    partnerCode: str = ""
    receivedDate: str = ""
    symptom: str
    warrantyType: str = ""
    triggerWorkflow: bool = False


class AsRepairRequest(BaseModel):
    issueDate: str = ""
    itemCode: str = ""
    qty: float = Field(ge=0, default=1.0)
    warehouseCode: str = "WH-AS"
    laborFeeKrw: float = Field(ge=0, default=0.0)
    diagnosis: str = ""


class AsBillRequest(BaseModel):
    billDate: str = ""
    invoiceNo: str = ""


class AsEscalateNcrRequest(BaseModel):
    severity: Literal["MINOR", "MAJOR", "CRITICAL"] = "MAJOR"


@router.get("/quality/overview")
def get_qc_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "qc_view", "품질·검사·NCR·CAPA 조회")
    return get_quality_overview(db)


@router.post("/quality/inspections")
def post_qc_inspection(
    req: QcInspectionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "qc_edit", "품질검사 등록")
    try:
        return record_qc_inspection(db, req.model_dump(), actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/quality/ncrs")
def post_qc_ncr(
    req: NcrCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "qc_edit", "부적합 보고(NCR) 등록")
    try:
        ncr = create_ncr_report(db, req.model_dump(), actor=current_user)
        return {"ncr": {"id": ncr.id, "ncrNo": ncr.ncr_no, "workflowCaseId": ncr.workflow_case_id, "state": ncr.state}}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/quality/ncrs/{ncr_id}/dispose")
def post_qc_ncr_dispose(
    ncr_id: str,
    req: NcrDisposeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "qc_edit", "NCR MRB 처분")
    try:
        return dispose_ncr(
            db,
            ncr_id=ncr_id,
            disposition=req.disposition,
            scrap_date=req.scrapDate,
            warehouse_code=req.warehouseCode,
            lot_no=req.lotNo,
            post_scrap_to_ledger=req.postScrapToLedger,
            actor_name=current_user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/quality/ncrs/{ncr_id}/capa")
def post_qc_ncr_capa(
    ncr_id: str,
    req: CapaCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "qc_edit", "CAPA 8D 생성")
    try:
        return create_capa_from_ncr(db, ncr_id=ncr_id, payload=req.model_dump(), actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/quality/capas/{capa_id}")
def patch_qc_capa(
    capa_id: str,
    req: CapaUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "qc_edit", "CAPA 8D 진행 수정")
    try:
        return update_capa_progress(db, capa_id=capa_id, payload=req.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/quality/ncrs/{ncr_id}/escalate-ecr")
def post_qc_ncr_ecr(
    ncr_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not (user_has_permission(db, current_user, "qc_edit") or user_has_permission(db, current_user, "eng_edit")):
        _require_permission(db, current_user, "qc_edit", "NCR 설계개선(ECR) 승격")
    try:
        return escalate_ncr_to_ecr(db, ncr_id=ncr_id, actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/quality/gauges/{gauge_id}/calibrate")
def post_qc_gauge_cal(
    gauge_id: str,
    req: GaugeCalibrateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "qc_edit", "계측기 교정 이력 갱신")
    try:
        return calibrate_gauge(
            db,
            gauge_id=gauge_id,
            calibrated_date=req.calibratedDate,
            next_due_date=req.nextDueDate,
            cert_no=req.certNo,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/as/overview")
def get_cs_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "as_view", "AS·시리얼·보증·RMA 조회")
    return get_as_overview(db)


@router.post("/as/assets")
def post_cs_asset(
    req: AsAssetRegisterRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "as_edit", "AS 시리얼 자산 등록")
    try:
        return register_as_asset(db, req.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/as/tickets")
def post_cs_ticket(
    req: AsTicketCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "as_edit", "AS RMA 티켓 접수")
    try:
        return create_as_ticket(db, req.model_dump(), actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/as/tickets/{ticket_id}/repair")
def post_cs_repair(
    ticket_id: str,
    req: AsRepairRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not (user_has_permission(db, current_user, "as_edit") or user_has_permission(db, current_user, "inv_edit")):
        _require_permission(db, current_user, "as_edit", "AS S-BOM 부품 출고 및 수리")
    try:
        return consume_as_parts(
            db,
            ticket_id=ticket_id,
            issue_date=req.issueDate,
            item_code=req.itemCode,
            qty=req.qty,
            warehouse_code=req.warehouseCode,
            labor_fee_krw=req.laborFeeKrw,
            diagnosis=req.diagnosis,
            actor_name=current_user.email,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/as/tickets/{ticket_id}/bill")
def post_cs_bill(
    ticket_id: str,
    req: AsBillRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "as_edit", "유상 AS 매출 확정")
    try:
        return bill_as_ticket(db, ticket_id=ticket_id, bill_date=req.billDate, invoice_no=req.invoiceNo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/as/tickets/{ticket_id}/escalate-ncr")
def post_cs_escalate_ncr(
    ticket_id: str,
    req: AsEscalateNcrRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not (user_has_permission(db, current_user, "as_edit") or user_has_permission(db, current_user, "qc_edit")):
        _require_permission(db, current_user, "as_edit", "AS 클레임 품질 NCR 연계")
    try:
        return escalate_ticket_to_ncr(db, ticket_id=ticket_id, severity=req.severity, actor=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/erp/ops-summary")
def get_erp_ops_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    is_adm = _is_admin_user(db, current_user)
    out: dict[str, Any] = {}

    if is_adm or user_has_permission(db, current_user, "workflow_use"):
        radar = build_workflow_radar(db, current_user)
        out["workflow"] = radar["kpis"]

    if is_adm or user_has_permission(db, current_user, "sales_view"):
        sal = get_sales_overview(db)
        out["sales"] = {
            **sal["kpis"],
            "creditHoldCount": sum(1 for o in sal["orders"] if o["state"] == "HOLD_CREDIT"),
        }

    if is_adm or user_has_permission(db, current_user, "eng_view"):
        eng = get_engineering_overview(db)
        out["engineering"] = {
            "baselineCount": len(eng["baselines"]),
            "activeEcoCount": sum(1 for e in eng["ecos"] if e["state"] != "RELEASED"),
            "totalEcoCount": len(eng["ecos"]),
        }

    if is_adm or user_has_permission(db, current_user, "prod_view"):
        prd = get_production_overview(db)
        out["production"] = prd["kpis"]

    if is_adm or user_has_permission(db, current_user, "purch_view"):
        purch = get_purchasing_overview(db)
        out["purchasing"] = purch["kpis"]

    if is_adm or user_has_permission(db, current_user, "inv_view"):
        inv = get_inventory_overview(db)
        out["inventory"] = {
            "totalValuationKrw": inv["kpis"]["totalValuationKrw"],
            "redAlertCount": inv["kpis"]["redAlertCount"],
            "yellowAlertCount": inv["kpis"]["yellowAlertCount"],
            "lotCount": inv["kpis"]["lotCount"],
        }

    if is_adm or user_has_permission(db, current_user, "qc_view"):
        qc = get_quality_overview(db)
        out["quality"] = qc["kpis"]

    if is_adm or user_has_permission(db, current_user, "as_view"):
        cs = get_as_overview(db)
        out["as"] = cs["kpis"]

    if is_adm or user_has_permission(db, current_user, "eng_view"):
        binding = get_or_create_binding(db)
        pending_outbox = db.query(ErpPlmSyncOutbox).filter(ErpPlmSyncOutbox.state == "PENDING").count()
        out["plmSync"] = {
            "enabled": bool(binding.enabled),
            "pendingOutboxCount": pending_outbox,
            "lastSyncedAt": binding.last_synced_at.isoformat() if binding.last_synced_at else "",
        }

    return out


def _build_backup_snapshot(db: Session) -> dict[str, Any]:
    return {
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "company": {
            c.key: c.value
            for c in db.query(CompanyConfig).all()
            if c.key not in SECRET_CONFIG_KEYS
        },
        "ledger": [serialize_ledger_row(r) for r in db.query(TxLedger).all()],
        "employees": [
            {"id": e.emp_id, "name": e.name, "rawType": e.raw_type, "base": int(e.base_salary), "meal": int(e.non_tax_meal)}
            for e in db.query(MasterEmployee).all()
        ],
        "grants": [
            {"id": g.grant_id, "title": g.title, "benefit": int(g.est_cash_benefit), "apply": g.apply_to_sim}
            for g in db.query(GrantMatched).all()
        ],
        "erpSnapshot": {
            "counts": {
                "items": db.query(ErpItem).count(),
                "partners": db.query(ErpPartner).count(),
                "workflowCases": db.query(ErpWorkflowCase).count(),
                "bomBaselines": db.query(ErpBomBaseline).count(),
                "ecos": db.query(ErpEcoChangeOrder).count(),
                "stockLots": db.query(ErpStockLot).count(),
                "purchaseOrders": db.query(ErpPurchaseOrder).count(),
                "salesOrders": db.query(ErpSalesOrder).count(),
                "workOrders": db.query(ErpWorkOrder).count(),
                "ncrs": db.query(ErpNcrReport).count(),
                "capas": db.query(ErpCapaAction).count(),
                "asAssets": db.query(ErpAsAsset).count(),
                "asTickets": db.query(ErpAsTicket).count(),
            },
            "items": [_serialize_item(it) for it in db.query(ErpItem).all()],
            "partners": [_serialize_partner(p) for p in db.query(ErpPartner).all()],
            "salesOrders": [
                {"soNo": o.so_no, "partner": o.partner_name, "totalKrw": round(float(o.total_krw)), "paidKrw": round(float(o.paid_krw)), "state": o.state}
                for o in db.query(ErpSalesOrder).all()
            ],
            "purchaseOrders": [
                {"poNo": o.po_no, "partner": o.partner_name, "totalSupply": round(float(o.total_supply)), "state": o.state}
                for o in db.query(ErpPurchaseOrder).all()
            ],
            "workOrders": [
                {"woNo": w.wo_no, "itemCode": w.product_item_code, "qtyPlanned": float(w.qty_planned), "qtyGood": float(w.qty_good), "state": w.state}
                for w in db.query(ErpWorkOrder).all()
            ],
        },
    }


@router.get("/backup/export")
def export_backup(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, _user, "DB 백업 다운로드는 관리자만 사용할 수 있습니다.")
    snapshot = _build_backup_snapshot(db)
    body = json.dumps(snapshot, ensure_ascii=False, indent=2)
    return Response(
        content=body,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="jeolsemiein-backup.json"'},
    )


def _terminate_self() -> None:
    try:
        get_engine().dispose()
    except Exception:
        pass
    try:
        os.kill(os.getpid(), signal.SIGINT)
    except Exception:
        os._exit(0)


@router.post("/system/shutdown")
def graceful_shutdown(
    request: Request,
    x_shutdown_token: str = Header(default="", alias="X-Shutdown-Token"),
    db: Session = Depends(get_db),
):
    client_host = (request.client.host if request.client else "").strip().lower()
    if client_host not in {"127.0.0.1", "::1", "localhost", "testclient"}:
        raise HTTPException(status_code=403, detail="로컬 호스트에서만 안전 종료를 호출할 수 있습니다.")

    expected_token = str(getattr(request.app.state, "shutdown_token", "") or "")
    if not expected_token or not x_shutdown_token or not hmac.compare_digest(x_shutdown_token, expected_token):
        raise HTTPException(status_code=403, detail="유효하지 않은 종료 토큰입니다.")

    db.commit()
    snapshot = _build_backup_snapshot(db)
    logs_dir = Path(__file__).resolve().parents[2] / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    backup_path = logs_dir / "last_shutdown_backup.json"
    backup_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")

    if client_host != "testclient":
        timer = threading.Timer(0.25, _terminate_self)
        timer.daemon = True
        timer.start()

    return {
        "ok": True,
        "backupPath": str(backup_path),
        "ledgerCount": len(snapshot["ledger"]),
    }


# ==================== Phase 6 (Enterprise Readiness): WMS, MRP/POP, Finance Hub, Consolidation ====================


@router.get("/inventory/bins")
def get_inv_bins(
    warehouseCode: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_view", "창고 로케이션(Bin) 조회")
    return list_warehouse_bins(db, warehouseCode)


@router.post("/inventory/bins")
def post_inv_bin(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_edit", "창고 로케이션(Bin) 등록")
    try:
        res = create_warehouse_bin(db, payload)
        record_audit_log(db, actor_email=current_user.email, actor_name=current_user.name, module="INV", action="CREATE", entity_type="BIN", entity_id=res["bin"]["binCode"], summary=f"Bin 등록 ({res['bin']['warehouseCode']}/{res['bin']['binCode']})")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/inventory/transfers")
def get_inv_transfers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_view", "창고 이동 지시 조회")
    return list_transfer_orders(db)


@router.post("/inventory/transfers")
def post_inv_transfer(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_edit", "창고 이동 지시 생성")
    try:
        res = create_transfer_order(db, payload, current_user)
        tr = res["transfer"]
        record_audit_log(db, actor_email=current_user.email, actor_name=current_user.name, module="INV", action="CREATE", entity_type="TRANSFER", entity_id=tr["transferNo"], summary=f"창고 이동 요청 ({tr['fromWarehouseCode']}→{tr['toWarehouseCode']})")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/inventory/transfers/{transfer_id}/approve")
def post_inv_transfer_approve(
    transfer_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_edit", "창고 이동 승인")
    try:
        return approve_transfer_order(db, transfer_id, current_user, is_admin=_is_admin_user(db, current_user))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/inventory/transfers/{transfer_id}/ship")
def post_inv_transfer_ship(
    transfer_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_edit", "창고 이동 출고")
    try:
        return ship_transfer_order(db, transfer_id, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/inventory/transfers/{transfer_id}/receive")
def post_inv_transfer_receive(
    transfer_id: str,
    payload: dict[str, Any] | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_edit", "창고 이동 입고 확정")
    try:
        return receive_transfer_order(db, transfer_id, current_user, receive_date=(payload or {}).get("receiveDate", ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/inventory/barcode-scan")
def post_inv_barcode_scan(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    act = str(payload.get("action") or "LOOKUP").strip().upper()
    _require_permission(db, current_user, "inv_view" if act == "LOOKUP" else "inv_edit", "WMS 바코드 스캔")
    try:
        return process_barcode_scan(db, payload, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/inventory/batch-import")
async def post_inv_batch_import(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "inv_edit", "재고 수불 CSV/엑셀 일괄 입력")
    content = await file.read()
    try:
        return batch_import_inventory_txns(db, file.filename or "inventory.csv", content, current_user.email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/production/mrp/pegging")
def get_prod_mrp_pegging(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_view", "다단계 MRP 페깅 조회")
    return run_multilevel_mrp_pegging(db, current_user.email, save_run=False)


@router.post("/production/mrp/pegging")
def post_prod_mrp_pegging(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_edit", "다단계 MRP 페깅 실행 및 스냅샷 저장")
    res = run_multilevel_mrp_pegging(db, current_user.email, save_run=True)
    record_audit_log(db, actor_email=current_user.email, actor_name=current_user.name, module="PROD", action="CREATE", entity_type="MRP_RUN", entity_id=res["runNo"], summary=f"다단계 MRP 실행 ({res['runNo']} · 부족 {res['shortageCount']}건)")
    return res


@router.get("/production/mrp/runs")
def get_prod_mrp_runs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_view", "MRP 실행 이력 조회")
    return list_mrp_runs(db)


@router.post("/production/mrp/runs/{run_id}/execute")
def post_prod_mrp_execute(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not (user_has_permission(db, current_user, "prod_edit") or user_has_permission(db, current_user, "purch_edit")):
        _require_permission(db, current_user, "prod_edit", "MRP 계획 오더(Sub-WO/PR) 일괄 생성")
    try:
        return execute_mrp_planned_orders(db, run_id, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/production/work-orders/{wo_id}/steps")
def get_prod_wo_steps(
    wo_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "prod_view", "작업지시 공정 단계 조회")
    try:
        return list_wo_routing_steps(db, wo_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/production/pop/action")
def post_prod_pop_action(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    act = str(payload.get("action") or "SCAN_WO").strip().upper()
    _require_permission(db, current_user, "prod_view" if act == "SCAN_WO" else "prod_edit", "현장 POP 바코드 터미널")
    try:
        return process_pop_terminal_action(db, payload, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/finance/connectors")
def get_fin_connectors(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_view", "ledger_edit"], "외부 금융·홈택스 연계 허브")
    return get_connector_hub(db)


@router.put("/finance/connectors/{provider_code}")
def put_fin_connector(
    provider_code: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "외부 금융·홈택스 API 연계 설정은 관리자만 변경할 수 있습니다.")
    try:
        res = update_connector_config(db, provider_code, payload)
        record_audit_log(db, actor_email=current_user.email, actor_name=current_user.name, module="FIN", action="UPDATE", entity_type="CONNECTOR", entity_id=provider_code, summary=f"외부 금융 연계 설정 변경 ({provider_code} · {res['connector']['mode']})")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/finance/connectors/{provider_code}/test")
def post_fin_connector_test(
    provider_code: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "외부 금융·홈택스 연결 테스트는 관리자만 실행할 수 있습니다.")
    try:
        return test_connector(db, provider_code, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/finance/connectors/{provider_code}/sync")
def post_fin_connector_sync(
    provider_code: str,
    payload: dict[str, Any] | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not _is_admin_user(db, current_user):
        _require_permission(db, current_user, "ledger_edit", "외부 금융·카드·홈택스 거래 수집")
    try:
        return sync_external_transactions(db, provider_code, payload or {}, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/finance/etax-invoices")
def get_fin_etax_invoices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_view", "ledger_edit", "sales_view"], "전자세금계산서 조회")
    return {"invoices": get_connector_hub(db)["etaxInvoices"]}


@router.post("/finance/etax-invoices")
def post_fin_etax_invoice(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_edit", "sales_edit"], "전자세금계산서 발행")
    try:
        return issue_etax_invoice(db, payload, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/finance/etax-invoices/{invoice_id}/cancel")
def post_fin_etax_cancel(
    invoice_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_edit", "sales_edit"], "전자세금계산서 취소")
    try:
        return cancel_etax_invoice(db, invoice_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/finance/payment-batches")
def get_fin_payment_batches(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_view", "ledger_edit", "purch_view"], "대량 이체 배치 조회")
    return {"batches": get_connector_hub(db)["paymentBatches"]}


@router.post("/finance/payment-batches")
def post_fin_payment_batch(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_edit", "purch_edit"], "대량 이체 배치 생성")
    try:
        return create_payment_transfer_batch(db, payload, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/finance/payment-batches/{batch_id}/process")
def post_fin_payment_batch_process(
    batch_id: str,
    payload: dict[str, Any] | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_edit", "purch_edit"], "CMS 실행 또는 은행 CSV 내보내기")
    try:
        return process_payment_batch(db, batch_id, (payload or {}).get("action", "EXPORT_CSV"), current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/finance/entities")
def get_fin_entities(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["dashboard", "ledger_view", "mdm_view"], "법인 목록 조회")
    return list_legal_entities(db)


@router.post("/finance/entities")
def post_fin_entity(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "다법인 연결 실체 등록·수정은 관리자만 실행할 수 있습니다.")
    try:
        res = upsert_legal_entity(db, payload)
        record_audit_log(db, actor_email=current_user.email, actor_name=current_user.name, module="FIN", action="UPSERT", entity_type="LEGAL_ENTITY", entity_id=res["entity"]["entityCode"], summary=f"법인 등록/수정 ({res['entity']['name']})")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/finance/entities/{entity_code}")
def del_fin_entity(
    entity_code: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_admin_user(db, current_user, "법인 삭제는 관리자만 실행할 수 있습니다.")
    try:
        return delete_legal_entity(db, entity_code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/finance/eliminations")
def get_fin_eliminations(
    year: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["dashboard", "ledger_view"], "연결 내부거래 제거 조회")
    return list_eliminations(db, year)


@router.post("/finance/eliminations")
def post_fin_elimination(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ledger_edit", "연결 제거 분개 등록")
    try:
        res = create_elimination_entry(db, payload, current_user)
        record_audit_log(db, actor_email=current_user.email, actor_name=current_user.name, module="FIN", action="CREATE", entity_type="ELIMINATION", entity_id=res["elimination"]["elimNo"], summary=f"연결 제거 분개 등록 ({res['elimination']['amountKrw']:,}원)")
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/finance/eliminations/auto-detect")
def post_fin_eliminations_auto(
    payload: dict[str, Any] | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ledger_edit", "내부거래 자동 탐지")
    # 연도 기본값은 한국 시간 기준 (1월 1일 0~9시에 전년도로 잡히지 않게)
    yr = str((payload or {}).get("year") or datetime.now(timezone(timedelta(hours=9))).year)
    return auto_detect_intercompany_eliminations(db, yr, current_user)


@router.delete("/finance/eliminations/{elim_id}")
def del_fin_elimination(
    elim_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ledger_edit", "연결 제거 분개 삭제")
    try:
        return delete_elimination_entry(db, elim_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/finance/consolidation/statements")
def get_fin_consolidation_statements(
    year: int = Query(default=2026),
    months: str = Query(default=""),
    scope: str = Query(default="CONSOLIDATED"),
    entityCode: str = Query(default="HQ"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["dashboard", "ledger_view"], "다법인 연결·별도 재무제표 조회")
    m_list = [int(x) for x in months.split(",") if x.strip().isdigit()] if months.strip() else None
    return get_consolidated_statements(db, year=year, months=m_list, scope=scope, entity_code=entityCode)


# ==================== Sprint 5-1: User-Scoped Persistent AI Chat Sessions ====================


class AiChatSessionUpsertRequest(BaseModel):
    title: str | None = None
    isPinned: bool | None = None
    messages: list[dict[str, Any]] | None = None


def _derive_chat_title(messages: list[dict[str, Any]], explicit_title: str | None) -> str:
    t = str(explicit_title or "").strip()
    if t:
        return t[:180]
    for msg in messages:
        if isinstance(msg, dict) and str(msg.get("role") or "") == "user":
            txt = re.sub(r"\s+", " ", str(msg.get("text") or "").strip())
            if txt:
                return (txt[:42] + "...") if len(txt) > 42 else txt
    return "새 대화"


def _serialize_chat_session(row: AiChatSession, *, include_messages: bool = False) -> dict[str, Any]:
    msgs = list(row.messages_json or [])
    preview = ""
    for msg in reversed(msgs):
        if isinstance(msg, dict) and str(msg.get("role") or "") == "assistant" and str(msg.get("text") or "").strip():
            preview = re.sub(r"\s+", " ", str(msg.get("text") or "").strip())[:90]
            break
    if not preview:
        for msg in msgs:
            if isinstance(msg, dict) and str(msg.get("text") or "").strip():
                preview = re.sub(r"\s+", " ", str(msg.get("text") or "").strip())[:90]
                break
    out: dict[str, Any] = {
        "id": row.id,
        "title": row.title,
        "isPinned": bool(row.is_pinned),
        "messageCount": int(row.message_count or len(msgs)),
        "preview": preview,
        "createdAt": row.created_at.isoformat() if row.created_at else "",
        "updatedAt": row.updated_at.isoformat() if row.updated_at else "",
    }
    if include_messages:
        out["messages"] = msgs
    return out


@router.get("/ai/sessions")
def list_ai_sessions(
    q: str = Query(default=""),
    sort: Literal["desc", "asc"] = Query(default="desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ai_chat", "절세AI 대화 기록 조회")
    order_col = AiChatSession.updated_at.asc() if sort == "asc" else AiChatSession.updated_at.desc()
    rows = (
        db.query(AiChatSession)
        .filter(AiChatSession.user_email == current_user.email)
        .order_by(AiChatSession.is_pinned.desc(), order_col)
        .all()
    )
    ql = str(q or "").strip().lower()
    if ql:
        matched: list[AiChatSession] = []
        for r in rows:
            if ql in str(r.title or "").lower():
                matched.append(r)
                continue
            hit_body = any(
                isinstance(m, dict) and ql in str(m.get("text") or "").lower()
                for m in (r.messages_json or [])
            )
            if hit_body:
                matched.append(r)
        rows = matched
    return {"sessions": [_serialize_chat_session(r, include_messages=False) for r in rows]}


@router.get("/ai/sessions/{session_id}")
def get_ai_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ai_chat", "절세AI 대화 불러오기")
    row = (
        db.query(AiChatSession)
        .filter(AiChatSession.id == session_id, AiChatSession.user_email == current_user.email)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="저장된 대화를 찾을 수 없습니다.")
    return {"session": _serialize_chat_session(row, include_messages=True)}


@router.post("/ai/sessions")
def create_ai_session(
    req: AiChatSessionUpsertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ai_chat", "절세AI 대화 저장")
    msgs = list(req.messages or [])
    title = _derive_chat_title(msgs, req.title)
    now = datetime.now(timezone.utc)
    row = AiChatSession(
        id=str(uuid4()),
        user_email=current_user.email,
        title=title,
        is_pinned=bool(req.isPinned) if req.isPinned is not None else False,
        messages_json=msgs,
        message_count=len(msgs),
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"session": _serialize_chat_session(row, include_messages=True)}


@router.put("/ai/sessions/{session_id}")
def update_ai_session(
    session_id: str,
    req: AiChatSessionUpsertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ai_chat", "절세AI 대화 수정")
    row = (
        db.query(AiChatSession)
        .filter(AiChatSession.id == session_id, AiChatSession.user_email == current_user.email)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="수정할 대화를 찾을 수 없습니다.")
    if req.messages is not None:
        msgs = list(req.messages)
        row.messages_json = msgs
        row.message_count = len(msgs)
        if not req.title and (row.title == "새 대화" or not row.title):
            row.title = _derive_chat_title(msgs, None)
    if req.title is not None:
        cleaned = str(req.title).strip()
        if cleaned:
            row.title = cleaned[:180]
    if req.isPinned is not None:
        row.is_pinned = bool(req.isPinned)
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return {"session": _serialize_chat_session(row, include_messages=True)}


@router.delete("/ai/sessions/{session_id}")
def delete_ai_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ai_chat", "절세AI 대화 삭제")
    row = (
        db.query(AiChatSession)
        .filter(AiChatSession.id == session_id, AiChatSession.user_email == current_user.email)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="삭제할 대화를 찾을 수 없습니다.")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": session_id}


# ==================== Sprint 5-2 Routes: Zero-Friction Input Engine ====================


class LedgerBulkPasteRequest(BaseModel):
    rows: list[dict[str, Any]] = []


class LedgerBulkActionRequest(BaseModel):
    txIds: list[str] = []
    action: str


class OrdersBulkPasteRequest(BaseModel):
    kind: Literal["SO", "PO"] = "SO"
    rows: list[dict[str, Any]] = []


class SmartIntakeParseRequest(BaseModel):
    text: str = ""


class SmartIntakeCommitRequest(BaseModel):
    kind: Literal["LEDGER", "SALES_ORDER", "PURCHASE_ORDER"] = "LEDGER"
    fields: dict[str, Any] = {}


def _template_perm_for_kind(kind: str) -> tuple[str, str]:
    k = str(kind or "LEDGER").strip().upper()
    if k == "SALES_ORDER":
        return "sales_edit", "수주 즐겨찾기 템플릿"
    if k == "PURCHASE_ORDER":
        return "purch_edit", "발주 즐겨찾기 템플릿"
    return "ledger_edit", "전표 즐겨찾기 템플릿"


@router.get("/erp/templates")
def get_doc_templates_route(
    kind: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_view", "sales_view", "purch_view"], "즐겨찾기 템플릿 조회")
    return list_doc_templates(db, kind=kind)


@router.post("/erp/templates")
def post_doc_template_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    perm, label = _template_perm_for_kind(str(payload.get("templateKind") or "LEDGER"))
    _require_permission(db, current_user, perm, label)
    try:
        res = create_doc_template(db, payload, current_user)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="ERP",
            action="CREATE_TEMPLATE",
            entity_type="ERP_TEMPLATE",
            entity_id=res["template"]["id"],
            summary=f"즐겨찾기 템플릿 저장 ({res['template']['name']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/erp/templates/{template_id}")
def delete_doc_template_route(
    template_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_edit", "sales_edit", "purch_edit"], "즐겨찾기 템플릿 삭제")
    try:
        return delete_doc_template(db, template_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/erp/templates/{template_id}/apply")
def apply_doc_template_route(
    template_id: str,
    payload: dict[str, Any] | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models import ErpDocTemplate

    tpl = db.query(ErpDocTemplate).filter(ErpDocTemplate.id == template_id).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="즐겨찾기 템플릿을 찾을 수 없습니다.")
    perm, label = _template_perm_for_kind(tpl.template_kind)
    _require_permission(db, current_user, perm, f"{label} 즉시 적용")
    try:
        target_date = str((payload or {}).get("date") or "").strip()
        res = apply_doc_template(db, template_id, current_user, target_date=target_date)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="ERP",
            action="APPLY_TEMPLATE",
            entity_type=res["templateKind"],
            entity_id=res["docNo"],
            summary=f"템플릿 즉시 등록 ({tpl.name} → {res['docNo']})",
        )
        return res
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/ledger/bulk-paste")
def post_ledger_bulk_paste(
    req: LedgerBulkPasteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ledger_edit", "원장 엑셀 고속 붙여넣기")
    try:
        res = bulk_paste_ledger(db, req.rows, current_user)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="LEDGER",
            action="BULK_PASTE",
            entity_type="TX_LEDGER",
            entity_id=f"{res['createdCount']}rows",
            summary=f"원장 고속 붙여넣기 {res['createdCount']}건 등록",
        )
        return res
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/ledger/bulk-action")
def post_ledger_bulk_action(
    req: LedgerBulkActionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ledger_edit", "원장 다중 선택 일괄 처리")
    try:
        res = bulk_action_ledger(db, req.txIds, req.action, current_user)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="LEDGER",
            action=f"BULK_{res['action']}",
            entity_type="TX_LEDGER",
            entity_id=f"{res['affectedCount']}rows",
            summary=f"원장 다중 선택 {res['action']} ({res['affectedCount']}건)",
        )
        return res
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/erp/orders/bulk-paste")
def post_orders_bulk_paste(
    req: OrdersBulkPasteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    perm = "sales_edit" if req.kind == "SO" else "purch_edit"
    _require_permission(db, current_user, perm, f"{req.kind} 엑셀 붙여넣기 일괄 등록")
    try:
        res = bulk_paste_orders(db, req.kind, req.rows, current_user)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module=req.kind,
            action="BULK_PASTE",
            entity_type=req.kind,
            entity_id=f"{res['createdCount']}docs",
            summary=f"{req.kind} 엑셀 붙여넣기 {res['createdCount']}건 등록",
        )
        return res
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/ai/intake/parse")
def post_ai_intake_parse(
    req: SmartIntakeParseRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ai_chat", "절세AI 자연어 원샷 입력 분석")
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="분석할 입력 내용을 입력하세요.")
    return {"draft": parse_smart_intake(db, req.text)}


@router.post("/ai/intake/parse-file")
async def post_ai_intake_parse_file(
    file: UploadFile = File(...),
    prompt: str = Form(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ai_chat", "절세AI 첨부파일 원샷 입력 분석")
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="첨부 파일은 10MB 이하만 지원합니다.")
    return {"draft": parse_smart_intake(db, prompt, filename=file.filename or "upload.csv", file_bytes=content)}


@router.post("/ai/intake/commit")
def post_ai_intake_commit(
    req: SmartIntakeCommitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if req.kind == "SALES_ORDER":
        _require_permission(db, current_user, "sales_edit", "절세AI 원샷 수주 등록")
    elif req.kind == "PURCHASE_ORDER":
        _require_permission(db, current_user, "purch_edit", "절세AI 원샷 발주 등록")
    else:
        _require_permission(db, current_user, "ledger_edit", "절세AI 원샷 전표 등록")
    try:
        res = commit_smart_intake(db, {"kind": req.kind, "fields": req.fields}, current_user)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="AI_INTAKE",
            action="COMMIT",
            entity_type=res["kind"],
            entity_id=res["docNo"],
            summary=res["message"],
        )
        return res
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Sprint 5-3 Routes: Budgeting BVA, Project P&L, HR Attendance/Leave, Expense Claims ====================


@router.get("/erp/budgets")
def get_budgets_route(
    year: int = Query(default=2026),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["dashboard", "ledger_view", "mdm_view"], "예산 대비 실적(BVA) 조회")
    return list_budgets_bva(db, year=year)


@router.post("/erp/budgets")
def post_budget_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_edit", "mdm_edit"], "부서·계정 예산 편성")
    try:
        res = upsert_budget(db, payload, current_user)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="BUDGET",
            action="UPSERT",
            entity_type="ERP_BUDGET",
            entity_id=str(res["budget"]["id"] if res["budget"] else ""),
            summary=f"예산 편성 ({payload.get('dept','전사')} · {payload.get('accountCode','')})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/erp/budgets/{budget_id}")
def delete_budget_route(
    budget_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_edit", "mdm_edit"], "예산 삭제")
    try:
        return delete_budget(db, budget_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/erp/projects")
def get_projects_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["dashboard", "sales_view", "mdm_view", "ledger_view"], "프로젝트 손익 조회")
    return list_projects_pnl(db)


@router.post("/erp/projects")
def post_project_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["sales_edit", "mdm_edit", "ledger_edit"], "프로젝트 등록·수정")
    try:
        res = upsert_project(db, payload)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="PROJECT",
            action="UPSERT",
            entity_type="ERP_PROJECT",
            entity_id=str(res["project"]["projectCode"] if res["project"] else ""),
            summary=f"프로젝트 등록/갱신 ({payload.get('name','')})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/erp/projects/{project_id}")
def delete_project_route(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["sales_edit", "mdm_edit"], "프로젝트 삭제")
    try:
        return delete_project(db, project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404 if "찾을 수 없" in str(exc) else 409, detail=str(exc)) from exc


@router.get("/payroll/month-basis")
def get_payroll_month_basis_route(
    year: int = Query(...),
    month: int = Query(..., ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """급여 결산과 같은 기준으로 그 달의 기본급·휴직 여부를 돌려준다 (발령 이력 반영). 현재 값과 다른 직원만 담는다."""
    _require_permission(db, current_user, "payroll_view", "월별 급여 기준 조회")
    emps = [_serialize_employee(e) for e in db.query(MasterEmployee).all()]
    out: dict[str, dict[str, Any]] = {}
    for cur, adj in zip(emps, _emps_as_of_month(db, emps, int(year), int(month))):
        if adj.get("base") != cur.get("base") or adj.get("status") != cur.get("status"):
            out[str(cur.get("id"))] = {"base": adj.get("base"), "status": adj.get("status")}
    return {"year": int(year), "month": int(month), "employees": out}


@router.get("/payroll/attendance")
def get_payroll_attendance_route(
    workYm: str = Query(default="2026-12"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "payroll_view", "근태·연차 현황 조회")
    return get_hr_attendance_overview(db, workYm)


@router.post("/payroll/attendance")
def post_payroll_attendance_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "payroll_edit", "월 근태·연장수당 기록")
    try:
        return upsert_attendance_log(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/payroll/leaves")
def post_leave_request_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["payroll_view", "payroll_edit"], "휴가·연차 신청")
    try:
        return create_leave_request(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/payroll/leaves/{req_id}/decide")
def post_decide_leave_route(
    req_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "payroll_edit", "휴가·연차 승인/반려")
    try:
        return decide_leave_request(db, req_id, str(payload.get("decision") or "APPROVE"), current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/payroll/expenses")
def get_expense_claims_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_view", "ledger_view", "dashboard"], "경비 지출결의 조회")
    can_view_all = (
        _is_admin_user(db, current_user)
        or user_has_permission(db, current_user, "ledger_edit")
        or user_has_permission(db, current_user, "payroll_edit")
    )
    return list_expense_claims(db, current_user=current_user, is_admin=can_view_all)


@router.post("/payroll/expenses")
def post_expense_claim_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"], "경비 지출결의 상신")
    try:
        return create_expense_claim(db, payload, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/payroll/expenses/bulk-action")
def post_bulk_action_expense_claims_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"], "경비 지출결의 일괄 처리")
    is_admin = _is_admin_user(db, current_user)
    can_approve = (
        is_admin
        or user_has_permission(db, current_user, "ledger_edit")
        or user_has_permission(db, current_user, "payroll_edit")
    )
    try:
        res = bulk_action_expense_claims(
            db,
            list(payload.get("claimIds") or []),
            str(payload.get("action") or ""),
            current_user,
            is_admin=is_admin,
            can_approve=can_approve,
            reject_reason=str(payload.get("rejectReason") or ""),
        )
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="EXPENSE",
            action=f"BULK_{res['action']}",
            entity_type="EXPENSE_CLAIM",
            entity_id=",".join(res["processedIds"][:5]) or "-",
            summary=f"경비 일괄 {res['action']} {res['processedCount']}건 (건너뜀 {res['skippedCount']}건)",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/payroll/expenses/{claim_id}/decide")
def post_decide_expense_claim_route(
    claim_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_edit", "payroll_edit"], "경비 지출결의 승인·원장 전기")
    try:
        res = decide_expense_claim(
            db,
            claim_id,
            str(payload.get("decision") or "APPROVE"),
            current_user,
            reject_reason=str(payload.get("rejectReason") or ""),
        )
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="EXPENSE",
            action=str(payload.get("decision") or "APPROVE").upper(),
            entity_type="EXPENSE_CLAIM",
            entity_id=res["claim"]["claimNo"],
            summary=f"지출결의 {res['claim']['state']} ({res['claim']['vendor']} {res['claim']['supplyAmt']:,}원)",
        )
        return res
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/payroll/expenses/{claim_id}")
def put_expense_claim_route(
    claim_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"], "경비 지출결의 수정")
    can_manage_all = (
        _is_admin_user(db, current_user)
        or user_has_permission(db, current_user, "ledger_edit")
        or user_has_permission(db, current_user, "payroll_edit")
    )
    try:
        res = update_expense_claim(db, claim_id, payload, actor=current_user, is_admin=can_manage_all)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="EXPENSE",
            action="UPDATE",
            entity_type="EXPENSE_CLAIM",
            entity_id=res["claim"]["claimNo"],
            summary=f"지출결의 수정 ({res['claim']['vendor']} {res['claim']['supplyAmt']:,}원)",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/payroll/expenses/{claim_id}")
def delete_expense_claim_route(
    claim_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_edit", "ledger_edit", "payroll_view", "ledger_view", "dashboard"], "경비 지출결의 삭제")
    can_manage_all = (
        _is_admin_user(db, current_user)
        or user_has_permission(db, current_user, "ledger_edit")
        or user_has_permission(db, current_user, "payroll_edit")
    )
    try:
        res = delete_expense_claim(db, claim_id, actor=current_user, is_admin=can_manage_all)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="EXPENSE",
            action="DELETE",
            entity_type="EXPENSE_CLAIM",
            entity_id=res["claimNo"],
            summary=f"지출결의 삭제 ({res['claimNo']})",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Sprint 5-4 Routes: Closing Cockpit, FX Revaluation & Document Dispatch ====================


@router.get("/finance/closing-cockpit")
def get_closing_cockpit_route(
    periodYm: str = "2026-12",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["dashboard", "ledger_view", "mdm_view"], "월말·연말 결산 콕핏 조회")
    try:
        return get_closing_cockpit(db, periodYm)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/finance/fx-revaluation")
def get_fx_revaluation_route(
    periodYm: str = "2026-12",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["dashboard", "ledger_view", "mdm_view"], "기말 외화 환산평가 조회")
    try:
        return compute_fx_revaluation(db, periodYm)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/finance/fx-revaluation/post")
def post_fx_revaluation_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_permission(db, current_user, "ledger_edit", "기말 외화 환산평가 전표 원장 반영")
    try:
        res = post_fx_revaluation_to_ledger(
            db,
            str(payload.get("periodYm") or "2026-12"),
            current_user,
            closing_rates=payload.get("closingRates") if isinstance(payload.get("closingRates"), dict) else None,
        )
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="CLOSING",
            action="FX_REVAL_POST",
            entity_type="TX_LEDGER",
            entity_id=res["txId"],
            summary=f"{res['periodYm']} 외화환산평가 {res['accountCode']} ({res['netFxDiffKrw']:+,}원)",
        )
        return res
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/erp/doc-dispatch")
def get_doc_dispatches_route(
    docType: str = "",
    docNo: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["sales_view", "purch_view", "payroll_view", "ledger_view", "mdm_view"],
        "거래문서 발송 이력 조회",
    )
    return list_doc_dispatches(db, doc_type=docType, doc_no=docNo)


@router.post("/erp/doc-dispatch/preview")
def post_preview_doc_dispatch_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["sales_view", "purch_view", "payroll_view", "ledger_view", "mdm_view"],
        "거래문서 발송 미리보기",
    )
    try:
        return preview_doc_dispatch(
            db,
            str(payload.get("docType") or "SO"),
            str(payload.get("docNo") or ""),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/erp/doc-dispatch")
def post_dispatch_erp_doc_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["sales_edit", "purch_edit", "ledger_edit", "payroll_edit"],
        "거래문서 발송 및 이력 기록",
    )
    try:
        res = dispatch_erp_document(db, payload, current_user)
        item = res["item"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="DISPATCH",
            action="SEND_DOC",
            entity_type=item["docType"],
            entity_id=item["docNo"],
            summary=f"{item['docTypeLabel']} {item['docNo']} {item['channel']} ({item['status']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Sprint 5-5 Routes: JeolseAI 4.0 Enterprise Anomalies & What-If Simulator ====================


@router.get("/ai/anomalies")
def get_ai_anomalies_route(
    periodYm: str = "2026-12",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["dashboard", "ai_chat", "ledger_view", "mdm_view", "sales_view", "purch_view"],
        "전사 12개 도메인 이상 탐지",
    )
    allowed_domains = _user_allowed_search_domains(db, current_user)
    return detect_enterprise_anomalies(db, allowed_domains, period_ym=periodYm)


@router.post("/ai/what-if")
def post_ai_what_if_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["dashboard", "ledger_view"],
        "What-If 경영·세무 시뮬레이션",
    )
    try:
        return run_what_if_simulation(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Sprint 6-1 Routes: Account-Scoped Cards, CSV/Excel Batches & Reimbursement ====================


@router.get("/expenses/cards")
def get_expense_cards_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_view", "ledger_view", "dashboard"], "경비 카드 목록 조회")
    return list_expense_cards(db, current_user, is_admin=_is_admin_user(db, current_user))


@router.post("/expenses/cards")
def post_expense_card_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"], "경비 카드 등록")
    try:
        return upsert_expense_card(db, payload, current_user, is_admin=_is_admin_user(db, current_user))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/expenses/cards/{card_id}")
def delete_expense_card_route(
    card_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"], "경비 카드 삭제")
    try:
        return delete_expense_card(db, card_id, current_user, is_admin=_is_admin_user(db, current_user))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/expenses/batches")
def get_expense_batches_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_view", "ledger_view", "dashboard"], "경비 배치 목록 조회")
    return list_expense_batches(db, current_user, is_admin=_is_admin_user(db, current_user))


@router.post("/expenses/batches/import-file")
async def post_import_expense_batch_file_route(
    file: UploadFile = File(...),
    cardKind: str = Form(default="CORP_CARD"),
    cardLast4: str = Form(default=""),
    empId: str = Form(default=""),
    dept: str = Form(default="전사공통"),
    projectCode: str = Form(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"], "카드사 CSV·엑셀 일괄 업로드")
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="파일 크기는 10MB 이하만 지원합니다.")
    try:
        return import_card_statement_batch(
            db,
            filename=file.filename or "statement.csv",
            file_bytes=content,
            actor=current_user,
            card_kind=cardKind,
            card_last4=cardLast4,
            emp_id=empId,
            dept=dept,
            project_code=projectCode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/expenses/batches/{batch_id}")
def put_expense_batch_route(
    batch_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"], "경비 배치 수정")
    try:
        items = list(payload.get("items") or [])
        return update_expense_batch(db, batch_id, items, current_user, is_admin=_is_admin_user(db, current_user))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/expenses/batches/{batch_id}/commit")
def post_commit_expense_batch_route(
    batch_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"], "경비 배치 지출결의 일괄 상신")
    can_approve = (
        _is_admin_user(db, current_user)
        or user_has_permission(db, current_user, "ledger_edit")
        or user_has_permission(db, current_user, "payroll_edit")
    )
    auto_approve = bool(payload.get("autoApprove", False)) and can_approve
    try:
        res = commit_expense_batch(
            db,
            batch_id,
            current_user,
            is_admin=_is_admin_user(db, current_user),
            selected_indices=payload.get("selectedIndices"),
            items_override=payload.get("items"),
            emp_id=str(payload.get("empId") or ""),
            dept=str(payload.get("dept") or "전사공통"),
            auto_approve=auto_approve,
        )
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="EXPENSE_BATCH",
            action="COMMIT",
            entity_type="EXPENSE_BATCH",
            entity_id=res["batch"]["batchNo"],
            summary=f"카드내역 일괄 상신 {res['createdCount']}건 (중복건너뜀 {res['skippedDuplicates']}건)",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/payroll/expenses/{claim_id}/reimburse")
def post_reimburse_expense_route(
    claim_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_edit", "payroll_edit"], "개인카드 임직원 환급 정산")
    try:
        res = mark_expense_reimbursed(db, claim_id, current_user)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="EXPENSE",
            action="REIMBURSE",
            entity_type="EXPENSE_CLAIM",
            entity_id=res["claim"]["claimNo"],
            summary=f"개인카드 환급 완료 ({res['claim']['empName']} {res['claim']['supplyAmt']:,}원)",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Sprint 6-2 Routes: Receipt Camera Capture, Hybrid OCR & Split Viewer ====================


@router.post("/expenses/receipts/scan")
async def post_scan_receipt_images_route(
    files: list[UploadFile] = File(...),
    cardKind: str = Form(default="CORP_CARD"),
    cardLast4: str = Form(default=""),
    empId: str = Form(default=""),
    dept: str = Form(default="전사공통"),
    projectCode: str = Form(default=""),
    ocrTextHint: str = Form(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "모바일 카메라·영수증 이미지 OCR 스캔",
    )
    files_data: list[tuple[str, str, bytes]] = []
    for f in files:
        content = await f.read()
        files_data.append((f.filename or "receipt.jpg", f.content_type or "", content))
    runtime_ai = _merge_runtime_ai_config(db, None)
    try:
        res = await scan_receipt_images_to_batch(
            db,
            files_data,
            current_user,
            card_kind=cardKind,
            card_last4=cardLast4,
            emp_id=empId,
            dept=dept,
            project_code=projectCode,
            ocr_text_hint=ocrTextHint,
            runtime_ai=runtime_ai,
        )
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="EXPENSE_OCR",
            action="SCAN",
            entity_type="EXPENSE_BATCH",
            entity_id=res["batch"]["batchNo"],
            summary=f"영수증 이미지 OCR 분석 {len(res['receipts'])}건",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/expenses/receipts/{receipt_id}/file")
def get_receipt_image_file_route(
    receipt_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "영수증 이미지 조회",
    )
    can_view_all = (
        _is_admin_user(db, current_user)
        or user_has_permission(db, current_user, "ledger_edit")
        or user_has_permission(db, current_user, "payroll_edit")
    )
    try:
        target, mime_type, _ = get_receipt_file_for_user(db, receipt_id, current_user, is_admin=can_view_all)
        return FileResponse(path=str(target), media_type=mime_type)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/expenses/receipts/{receipt_id}/reparse")
async def post_reparse_receipt_route(
    receipt_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "영수증 이미지 OCR 재분석",
    )
    can_manage_all = (
        _is_admin_user(db, current_user)
        or user_has_permission(db, current_user, "ledger_edit")
        or user_has_permission(db, current_user, "payroll_edit")
    )
    runtime_ai = _merge_runtime_ai_config(db, None)
    try:
        return await reparse_receipt_item(
            db,
            receipt_id,
            current_user,
            is_admin=can_manage_all,
            ocr_text_hint=str(payload.get("ocrTextHint") or ""),
            runtime_ai=runtime_ai,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Sprint 6-3 Routes: 2-Track Scanned PDF Analyzer & Row Split ====================


@router.post("/expenses/pdf/scan")
async def post_scan_pdf_statement_route(
    file: UploadFile = File(...),
    cardKind: str = Form(default="CORP_CARD"),
    cardLast4: str = Form(default=""),
    empId: str = Form(default=""),
    dept: str = Form(default="전사공통"),
    projectCode: str = Form(default=""),
    pdfTextHint: str = Form(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "스캔 PDF 명세서 자동 분석",
    )
    pdf_bytes = await file.read()
    runtime_ai = _merge_runtime_ai_config(db, None)
    try:
        res = await scan_pdf_statement_to_batch(
            db,
            filename=file.filename or "statement.pdf",
            pdf_bytes=pdf_bytes,
            actor=current_user,
            card_kind=cardKind,
            card_last4=cardLast4,
            emp_id=empId,
            dept=dept,
            project_code=projectCode,
            pdf_text_hint=pdfTextHint,
            runtime_ai=runtime_ai,
        )
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="EXPENSE_PDF",
            action="SCAN",
            entity_type="EXPENSE_BATCH",
            entity_id=res["batch"]["batchNo"],
            summary=f"PDF 명세서 분석 {res['batch']['parsedRows']}건 ({res['pageCount']}p · {res['track']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/expenses/batches/{batch_id}/split-row")
def post_split_expense_batch_row_route(
    batch_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "경비 행 분할(사적금액·프로젝트 분리)",
    )
    try:
        row_index = int(payload.get("rowIndex", -1))
        split_total = int(round(float(payload.get("splitTotalKrw") or 0)))
        return split_expense_batch_row(
            db,
            batch_id,
            row_index,
            split_total,
            current_user,
            is_admin=_is_admin_user(db, current_user),
            split_label=str(payload.get("splitLabel") or "사적사용·분리"),
            exclude_split_row=bool(payload.get("excludeSplitRow", True)),
            split_project_code=str(payload.get("splitProjectCode") or ""),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Sprint 6-4 Routes: Tax Guard, Vehicle Logs, Trips & Reimburse Batches ====================


@router.get("/expenses/tax-guard")
def get_expense_tax_guard_route(
    year: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "경비 세무 리스크 점검",
    )
    can_view_all = (
        _is_admin_user(db, current_user)
        or user_has_permission(db, current_user, "ledger_edit")
        or user_has_permission(db, current_user, "payroll_edit")
    )
    return evaluate_expense_tax_risks(db, current_user=current_user, is_admin=can_view_all, year=year)


@router.get("/expenses/vehicles")
def get_vehicle_logs_route(
    year: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "차량운행일지 조회",
    )
    can_view_all = (
        _is_admin_user(db, current_user)
        or user_has_permission(db, current_user, "ledger_edit")
        or user_has_permission(db, current_user, "payroll_edit")
    )
    return list_vehicle_logs(db, current_user=current_user, is_admin=can_view_all, year=year)


@router.post("/expenses/vehicles")
def post_vehicle_log_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "차량운행일지 등록",
    )
    try:
        res = create_vehicle_log(db, payload, current_user)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="EXPENSE_VEHICLE",
            action="CREATE",
            entity_type="VEHICLE_LOG",
            entity_id=res["log"]["logNo"],
            summary=f"차량운행 {res['log']['vehicleNo']} {res['log']['distanceKm']}km ({res['log']['purpose']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/expenses/vehicles/{log_id}")
def delete_vehicle_log_route(
    log_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "차량운행일지 삭제",
    )
    try:
        return delete_vehicle_log(db, log_id, current_user, is_admin=_is_admin_user(db, current_user))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/expenses/trips")
def get_trip_settlements_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "출장 정산서 조회",
    )
    can_view_all = (
        _is_admin_user(db, current_user)
        or user_has_permission(db, current_user, "ledger_edit")
        or user_has_permission(db, current_user, "payroll_edit")
    )
    return list_trip_settlements(db, current_user=current_user, is_admin=can_view_all)


@router.post("/expenses/trips")
def post_trip_settlement_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "출장 정산서 작성",
    )
    try:
        return create_trip_settlement(db, payload, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/expenses/trips/{trip_id}/submit-claim")
def post_submit_trip_claim_route(
    trip_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "출장 정산 지출결의 상신",
    )
    try:
        res = submit_trip_to_expense_claim(db, trip_id, current_user, is_admin=_is_admin_user(db, current_user))
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="EXPENSE_TRIP",
            action="SUBMIT_CLAIM",
            entity_type="TRIP_SETTLEMENT",
            entity_id=res["trip"]["tripNo"],
            summary=f"출장 정산 상신 {res['trip']['destination']} ({res['trip']['totalKrw']:,}원)",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/expenses/trips/{trip_id}")
def delete_trip_settlement_route(
    trip_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "출장 정산서 삭제",
    )
    try:
        return delete_trip_settlement(db, trip_id, current_user, is_admin=_is_admin_user(db, current_user))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/expenses/reimburse-batches")
def get_reimburse_batches_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(
        db,
        current_user,
        ["expense", "payroll_view", "payroll_edit", "ledger_view", "ledger_edit", "dashboard"],
        "개인카드 환급 배치 조회",
    )
    return list_reimburse_batches(db)


@router.post("/expenses/reimburse-batches/execute")
def post_execute_reimburse_batch_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["ledger_edit", "payroll_edit"], "개인카드 일괄 환급 정산 배치 실행")
    try:
        res = execute_reimburse_batch(
            db,
            claim_ids=payload.get("claimIds"),
            pay_month=str(payload.get("payMonth") or ""),
            payout_method=str(payload.get("payoutMethod") or "CMS_TRANSFER"),
            actor=current_user,
        )
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="EXPENSE_REIMBURSE",
            action="EXECUTE",
            entity_type="REIMBURSE_BATCH",
            entity_id=res["batch"]["batchNo"],
            summary=f"개인카드 일괄환급 {res['batch']['totalClaims']}건 ({res['batch']['totalKrw']:,}원)",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Sprint 7-1 Routes: Company Job Roles, Departments & 3-Tier HR Overview ====================


@router.get("/auth/roles")
def get_job_roles_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ = current_user
    return list_job_roles(db)


@router.post("/auth/roles")
def post_job_role_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "직무 역할 추가")
    try:
        res = create_job_role(db, payload)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_ROLE",
            action="CREATE",
            entity_type="JOB_ROLE",
            entity_id=res["role"]["roleCode"],
            summary=f"직무 역할 추가 ({res['role']['name']} · Tier {res['role']['approvalTier']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/auth/roles/{role_id}")
def put_job_role_route(
    role_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "직무 역할 수정")
    try:
        res = update_job_role(db, role_id, payload)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_ROLE",
            action="UPDATE",
            entity_type="JOB_ROLE",
            entity_id=res["role"]["roleCode"],
            summary=f"직무 역할 수정 ({res['role']['name']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/auth/roles/{role_id}")
def delete_job_role_route(
    role_id: str,
    reassignToRoleId: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "직무 역할 삭제")
    try:
        res = delete_job_role(db, role_id, reassign_to_role_id=reassignToRoleId)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_ROLE",
            action="DELETE",
            entity_type="JOB_ROLE",
            entity_id=role_id,
            summary=f"직무 역할 삭제 ({res['name']} · 이관 {res['reassignedUsers']}명)",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/hr/overview")
def get_hr_overview_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "인사·HR 조회")
    return get_hr_overview(
        db,
        current_user=current_user,
        is_admin=_is_admin_user(db, current_user),
        can_hr_admin=user_has_permission(db, current_user, "hr_admin"),
        can_hr_team=user_has_permission(db, current_user, "hr_team"),
    )


@router.get("/hr/departments")
def get_hr_departments_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "부서·조직도 조회")
    return list_departments(db)


@router.post("/hr/departments")
def post_hr_department_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "부서·팀 등록")
    try:
        res = create_department(db, payload)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_ORG",
            action="CREATE",
            entity_type="DEPARTMENT",
            entity_id=res["department"]["deptCode"],
            summary=f"부서 등록 ({res['department']['name']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/hr/org/assign")
def post_hr_org_assign_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "조직도 인원 배치")
    from app.services.hr_org_role_service import assign_employee_in_org

    try:
        res = assign_employee_in_org(db, payload)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_ORG",
            action="UPDATE",
            entity_type="EMPLOYEE_ORG",
            entity_id=res["empId"],
            summary=f"조직도 배치 변경 ({res['empId']} · 부서 {res['deptId'] or '미배정'})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/hr/departments/{dept_id}")
def put_hr_department_route(
    dept_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "부서·팀 수정")
    try:
        res = update_department(db, dept_id, payload)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_ORG",
            action="UPDATE",
            entity_type="DEPARTMENT",
            entity_id=res["department"]["deptCode"],
            summary=f"부서 수정 ({res['department']['name']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/hr/departments/{dept_id}")
def delete_hr_department_route(
    dept_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "부서·팀 삭제")
    try:
        res = delete_department(db, dept_id)
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_ORG",
            action="DELETE",
            entity_type="DEPARTMENT",
            entity_id=dept_id,
            summary=f"부서 삭제 ({res['name']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Sprint 7-2 Routes: Core HR Profile, Appointments & Electronic Certificates/Contracts ====================


@router.get("/hr/employees/{emp_id}/profile")
def get_hr_employee_profile_route(
    emp_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "인사기록카드 조회")
    try:
        return get_employee_hr_profile(
            db,
            emp_id,
            current_user=current_user,
            is_admin=_is_admin_user(db, current_user),
            can_hr_admin=user_has_permission(db, current_user, "hr_admin"),
            can_hr_team=user_has_permission(db, current_user, "hr_team"),
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/hr/employees/{emp_id}/profile")
def put_hr_employee_profile_route(
    emp_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_admin"], "인사기록카드 수정")
    try:
        res = update_employee_hr_profile(
            db,
            emp_id,
            payload,
            current_user=current_user,
            is_admin=_is_admin_user(db, current_user),
            can_hr_admin=user_has_permission(db, current_user, "hr_admin"),
        )
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_PROFILE",
            action="UPDATE",
            entity_type="EMPLOYEE",
            entity_id=res["profile"]["empId"],
            summary=f"인사기록카드 수정 ({res['profile']['name']} · {res['profile']['deptName']})",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/hr/appointments")
def get_hr_appointments_route(
    empId: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "인사발령 이력 조회")
    return list_hr_appointments(
        db,
        current_user=current_user,
        is_admin=_is_admin_user(db, current_user),
        can_hr_admin=user_has_permission(db, current_user, "hr_admin"),
        can_hr_team=user_has_permission(db, current_user, "hr_team"),
        emp_id=empId,
    )


@router.post("/hr/appointments")
def post_hr_appointment_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "인사발령 확정")
    try:
        res = create_hr_appointment(db, payload, actor=current_user)
        a = res["appointment"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_APPT",
            action=a["appType"],
            entity_type="APPOINTMENT",
            entity_id=a["appNo"],
            summary=f"인사발령 {a['empName']} ({a['appType']} · {a['effectiveDate']})",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/hr/appointments/{app_id}")
def delete_hr_appointment_route(
    app_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "인사발령 이력 삭제")
    try:
        return delete_hr_appointment(db, app_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/hr/documents")
def get_hr_documents_route(
    empId: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "인사 증명서·계약서 조회")
    return list_hr_documents(
        db,
        current_user=current_user,
        is_admin=_is_admin_user(db, current_user),
        can_hr_admin=user_has_permission(db, current_user, "hr_admin"),
        emp_id=empId,
    )


@router.post("/hr/documents")
def post_hr_document_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "인사 증명서·계약서 발급")
    try:
        res = issue_hr_document(
            db,
            payload,
            current_user=current_user,
            is_admin=_is_admin_user(db, current_user),
            can_hr_admin=user_has_permission(db, current_user, "hr_admin"),
        )
        doc = res["document"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_DOC",
            action="ISSUE",
            entity_type=doc["docType"],
            entity_id=doc["docNo"],
            summary=f"인사문서 발급 ({doc['title']} · {doc['state']})",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/hr/documents/{doc_id}/sign")
def post_sign_hr_document_route(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "인사 계약서 전자동의")
    try:
        res = sign_hr_document(
            db,
            doc_id,
            current_user=current_user,
            is_admin=_is_admin_user(db, current_user),
            can_hr_admin=user_has_permission(db, current_user, "hr_admin"),
        )
        doc = res["document"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_DOC",
            action="SIGN",
            entity_type=doc["docType"],
            entity_id=doc["docNo"],
            summary=f"계약서 전자동의 완료 ({doc['empName']} · {doc['signatureHash'][:12]})",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/hr/documents/{doc_id}")
def delete_hr_document_route(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "인사 문서 삭제")
    try:
        return delete_hr_document(db, doc_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Sprint 7-3 Routes: Clock Punch, 52-Hour Workweek Monitor & MSS Leave Approval ====================


def _client_ip(request: Request) -> str:
    fwd = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return fwd or (request.client.host if request.client else "")


def _hr_time_flags(db: Session, user: User) -> dict[str, bool]:
    return {
        "is_admin": _is_admin_user(db, user),
        "can_hr_admin": user_has_permission(db, user, "hr_admin"),
        "can_hr_team": user_has_permission(db, user, "hr_team"),
    }


@router.get("/hr/weekly-hours")
def get_hr_weekly_hours_route(
    workYm: str = "",
    weekDate: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "출퇴근·주 52시간 현황 조회")
    return get_hr_time_52h_overview(db, current_user, work_ym=workYm, week_date=weekDate, **_hr_time_flags(db, current_user))


@router.get("/hr/punches/today")
def get_hr_today_punch_route(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "오늘 출퇴근 조회")
    ov = get_hr_time_52h_overview(db, current_user, **_hr_time_flags(db, current_user))
    return {"myEmpId": ov["myEmpId"], "todayPunch": ov["todayPunch"], "myWeeklySummary": ov["myWeeklySummary"]}


@router.post("/hr/punches/clock-in")
def post_hr_clock_in_route(
    payload: dict[str, Any],
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "출근 체크")
    flags = _hr_time_flags(db, current_user)
    is_mgr = flags["is_admin"] or flags["can_hr_admin"]
    try:
        res = record_clock_in(
            db,
            current_user,
            # 근무일자 지정과 타인 대리 펀치는 HR 관리자만 허용하고, 본인은 항상 오늘 날짜로 기록한다.
            work_date=str(payload.get("workDate") or "") if is_mgr else "",
            work_mode=str(payload.get("workMode") or "OFFICE"),
            note=str(payload.get("note") or ""),
            emp_id=str(payload.get("empId") or ""),
            is_admin=flags["is_admin"],
            can_hr_admin=flags["can_hr_admin"],
            client_ip=_client_ip(request),
        )
        p = res["punch"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_TIME",
            action="CLOCK_IN",
            entity_type="PUNCH",
            entity_id=p["id"],
            summary=f"출근 체크 ({p['empName']} · {p['workDate']} · {p['workMode']})",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/hr/punches/clock-out")
def post_hr_clock_out_route(
    payload: dict[str, Any],
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "퇴근 체크")
    flags = _hr_time_flags(db, current_user)
    is_mgr = flags["is_admin"] or flags["can_hr_admin"]

    def _opt_float(key: str) -> float | None:
        raw = payload.get(key)
        return None if raw is None or raw == "" else float(raw)

    try:
        res = record_clock_out(
            db,
            current_user,
            work_date=str(payload.get("workDate") or "") if is_mgr else "",
            # 본인 퇴근 체크는 출퇴근 시각 차이로만 계산하고, 시간 직접 지정은 HR 관리자만 허용한다.
            regular_hours=_opt_float("regularHours") if is_mgr else None,
            overtime_hours=_opt_float("overtimeHours") if is_mgr else None,
            night_hours=float(payload.get("nightHours") or 0.0) if is_mgr else 0.0,
            holiday_hours=float(payload.get("holidayHours") or 0.0) if is_mgr else 0.0,
            note=str(payload.get("note") or ""),
            emp_id=str(payload.get("empId") or ""),
            is_admin=flags["is_admin"],
            can_hr_admin=flags["can_hr_admin"],
            client_ip=_client_ip(request),
        )
        p = res["punch"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_TIME",
            action="CLOCK_OUT",
            entity_type="PUNCH",
            entity_id=p["id"],
            summary=f"퇴근 체크 ({p['empName']} · {p['workDate']} · 총 {p['totalHours']}h)",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/hr/punches/manual")
def post_hr_manual_punch_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "출퇴근 기록 수기 보정")
    flags = _hr_time_flags(db, current_user)
    try:
        res = upsert_manual_punch(
            db,
            payload,
            current_user,
            is_admin=flags["is_admin"],
            can_hr_admin=flags["can_hr_admin"],
        )
        p = res["punch"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_TIME",
            action="MANUAL",
            entity_type="PUNCH",
            entity_id=p["id"],
            summary=f"출퇴근 수기 보정 ({p['empName']} · {p['workDate']} · 정규 {p['regularHours']}h · 연장 {p['overtimeHours']}h)",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/hr/leaves")
def post_hr_leave_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "휴가 신청")
    flags = _hr_time_flags(db, current_user)
    try:
        return submit_hr_leave_scoped(
            db,
            payload,
            current_user,
            is_admin=flags["is_admin"],
            can_hr_admin=flags["can_hr_admin"],
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/hr/leaves/{req_id}/decide")
def post_hr_leave_decide_route(
    req_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_team", "hr_admin"], "휴가 1차 결재")
    try:
        res = decide_hr_leave_scoped(
            db,
            req_id,
            str(payload.get("decision") or "APPROVE"),
            current_user,
            **_hr_time_flags(db, current_user),
        )
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_LEAVE",
            action=res["state"],
            entity_type="LEAVE",
            entity_id=res["requestNo"],
            summary=f"휴가 결재 ({res['requestNo']} · {res['state']})",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/hr/overtime-requests")
def post_hr_overtime_request_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "연장근로 사전 신청")
    flags = _hr_time_flags(db, current_user)
    try:
        res = submit_overtime_request(
            db, payload, current_user, is_admin=flags["is_admin"], can_hr_admin=flags["can_hr_admin"]
        )
        r = res["request"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_OT",
            action="SUBMIT",
            entity_type="OVERTIME",
            entity_id=r["requestNo"],
            summary=f"연장근로 신청 ({r['empName']} · {r['workDate']} · {r['otTypeLabel']} {r['hours']}h)",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/hr/overtime-requests/{req_id}/decide")
def post_hr_overtime_decide_route(
    req_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_team", "hr_admin"], "연장근로 1차 결재")
    try:
        res = decide_overtime_request(
            db,
            req_id,
            str(payload.get("decision") or "APPROVE"),
            current_user,
            **_hr_time_flags(db, current_user),
        )
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_OT",
            action=res["state"],
            entity_type="OVERTIME",
            entity_id=res["requestNo"],
            summary=f"연장근로 결재 ({res['requestNo']} · {res['state']})",
        )
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/hr/leave-promotion/notices")
def post_hr_leave_promotion_notices_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "연차사용촉진 통보 기록")
    try:
        res = record_leave_promotion_notices(db, payload, current_user)
        for c in res["created"]:
            record_audit_log(
                db,
                actor_email=current_user.email,
                actor_name=current_user.name,
                module="HR_LEAVE",
                action=f"PROMOTION_{c['stage']}",
                entity_type="LEAVE_PROMOTION",
                entity_id=c["noticeNo"],
                summary=f"연차촉진 {c['stage']}차 통보 ({c['empName']} · 잔여 {c['remainingDays']}일)",
            )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ==================== Sprint 7-4 Routes: Severance Simulator, Executive Limits, Insurance & Youth Guards ====================


@router.get("/hr/retirement-simulation")
def get_hr_retirement_simulation_route(
    refDate: str = "",
    execMultiplier: float = 1.0,
    articlesRule: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "퇴직금 시뮬레이션 조회")
    flags = _hr_time_flags(db, current_user)
    return get_retirement_simulation(
        db,
        current_user,
        ref_date=refDate,
        exec_multiplier=execMultiplier,
        articles_rule=articlesRule,
        is_admin=flags["is_admin"],
        can_hr_admin=flags["can_hr_admin"],
    )


@router.post("/hr/retirement-accrual/post")
def post_hr_retirement_accrual_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "퇴직급여충당부채 원장 반영")
    if not (_is_admin_user(db, current_user) or user_has_permission(db, current_user, "ledger_edit")):
        raise HTTPException(status_code=403, detail="장부 편집 권한이 있어야 원장에 전표를 반영할 수 있습니다.")
    try:
        res = post_severance_accrual(db, current_user, str(payload.get("refDate") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    record_audit_log(
        db,
        actor_email=current_user.email,
        actor_name=current_user.name,
        module="HR_RETIRE",
        action="POST_ACCRUAL",
        entity_type="LEDGER",
        entity_id=res["txId"],
        summary=f"{res['periodYm']} 퇴직급여충당부채 설정 {res['amountKrw']:,}원 원장 반영",
    )
    return res


@router.get("/hr/compliance")
def get_hr_compliance_route(
    refDate: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "4대보험·청년감면 가드 조회")
    return get_hr_compliance_overview(db, ref_date=refDate)


@router.post("/hr/insurance-tasks/{task_id}/done")
def post_hr_insurance_task_done_route(
    task_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "4대보험 신고 처리 기록")
    try:
        res = complete_insurance_task(db, task_id, current_user, done=bool(payload.get("done", True)))
        t = res["task"]
        record_audit_log(
            db,
            actor_email=current_user.email,
            actor_name=current_user.name,
            module="HR_INS",
            action="DONE" if t["done"] else "REOPEN",
            entity_type="INSURANCE_TASK",
            entity_id=t["id"],
            summary=f"{t['empName']} {t['title']} {'처리 완료' if t['done'] else '완료 취소'}",
        )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ==================== Sprint 7-5 Routes: Lightweight Evaluation, Bonus Recommendation, Statutory Training & Certificates ====================


def _hr_talent_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/hr/evaluations")
def get_hr_evaluations_route(
    period: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "성과평가 조회")
    return _hr_talent_call(list_evaluations, db, current_user, period, **_hr_time_flags(db, current_user))


@router.post("/hr/evaluations")
def post_hr_evaluation_goals_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "성과평가 목표 등록")
    return _hr_talent_call(
        save_evaluation_goals,
        db,
        current_user,
        str(payload.get("empId") or ""),
        str(payload.get("period") or ""),
        payload.get("goals"),
        **_hr_time_flags(db, current_user),
    )


@router.post("/hr/evaluations/{eval_id}/self")
def post_hr_evaluation_self_route(
    eval_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "자기평가 입력")
    return _hr_talent_call(
        submit_self_evaluation, db, current_user, eval_id, str(payload.get("grade") or ""), str(payload.get("comment") or "")
    )


@router.post("/hr/evaluations/{eval_id}/lead")
def post_hr_evaluation_lead_route(
    eval_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_team", "hr_admin"], "팀장 평가 입력")
    return _hr_talent_call(
        submit_lead_evaluation,
        db,
        current_user,
        eval_id,
        str(payload.get("grade") or ""),
        str(payload.get("comment") or ""),
        **_hr_time_flags(db, current_user),
    )


@router.post("/hr/evaluations/{eval_id}/approve")
def post_hr_evaluation_approve_route(
    eval_id: str,
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "성과평가 최종 승인")
    flags = _hr_time_flags(db, current_user)
    res = _hr_talent_call(
        approve_evaluation,
        db,
        current_user,
        eval_id,
        str(payload.get("finalGrade") or ""),
        is_admin=flags["is_admin"],
        can_hr_admin=flags["can_hr_admin"],
    )
    ev = res["evaluation"]
    record_audit_log(
        db,
        actor_email=current_user.email,
        actor_name=current_user.name,
        module="HR_EVAL",
        action="APPROVE",
        entity_type="EVALUATION",
        entity_id=ev["id"],
        summary=f"{ev['empName']} {ev['period']} 최종 등급 {ev['finalGrade']} 승인",
    )
    return res


@router.get("/hr/evaluations/bonus-recommendation")
def get_hr_bonus_recommendation_route(
    period: str,
    poolKrw: int = 0,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "성과 보너스 추천 조회")
    return _hr_talent_call(get_bonus_recommendation, db, period, poolKrw)


@router.post("/hr/evaluations/bonus-recommendation/apply")
def post_hr_bonus_recommendation_apply_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_admin"], "성과 보너스 급여 반영")
    if not (_is_admin_user(db, current_user) or user_has_permission(db, current_user, "payroll")):
        raise HTTPException(status_code=403, detail="급여·보너스 권한이 있어야 개별 보너스에 반영할 수 있습니다.")
    res = _hr_talent_call(
        apply_bonus_recommendation, db, str(payload.get("period") or ""), int(payload.get("poolKrw") or 0)
    )
    record_audit_log(
        db,
        actor_email=current_user.email,
        actor_name=current_user.name,
        module="HR_EVAL",
        action="APPLY_BONUS",
        entity_type="BONUS_RECOMMENDATION",
        entity_id=res["period"],
        summary=f"{res['period']} 성과 보너스 {res['appliedCount']}명 · {res['allocatedKrw']:,}원 개별 보너스 반영",
    )
    return res


@router.get("/hr/trainings")
def get_hr_trainings_route(
    refYear: int = 0,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "법정교육·자격 조회")
    return _hr_talent_call(list_trainings, db, current_user, refYear or None, **_hr_time_flags(db, current_user))


@router.post("/hr/trainings")
def post_hr_training_route(
    payload: dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "법정교육·자격 등록")
    flags = _hr_time_flags(db, current_user)
    return _hr_talent_call(
        add_training, db, current_user, payload, is_admin=flags["is_admin"], can_hr_admin=flags["can_hr_admin"]
    )


@router.delete("/hr/trainings/{training_id}")
def delete_hr_training_route(
    training_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_any_permission(db, current_user, ["hr_self", "hr_team", "hr_admin"], "법정교육·자격 삭제")
    flags = _hr_time_flags(db, current_user)
    return _hr_talent_call(
        delete_training, db, current_user, training_id, is_admin=flags["is_admin"], can_hr_admin=flags["can_hr_admin"]
    )
