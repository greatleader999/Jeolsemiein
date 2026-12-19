"""Sprint 6-4 Service: Vehicle Logs (1,500만/800만 Ratio), Trip Settlements, Reimburse Batches & Korean Tax Risk Guard."""

from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    ErpExpenseClaim,
    ErpExpenseReceipt,
    ErpReimburseBatch,
    ErpTripSettlement,
    ErpVehicleLog,
    MasterEmployee,
    User,
)
from app.services.enterprise_ops_v5_service import create_expense_claim
from app.services.erp_crud_service import next_doc_no

_RISK_NON_DEDUCT_KEYWORDS = (
    "골프",
    "주점",
    "유흥",
    "룸",
    "와인",
    "백화점",
    "주유",
    "gs칼텍스",
    "sk에너지",
    "에쓰오일",
    "택시",
    "카카오t",
    "항공",
)


def _resolve_emp_identity(db: Session, emp_id_raw: str, actor: User, payload_name: str = "") -> tuple[str, str, str]:
    emp_id = emp_id_raw.strip().upper()
    emp = None
    if emp_id:
        emp = db.query(MasterEmployee).filter(MasterEmployee.emp_id == emp_id).first()
    elif getattr(actor, "email", ""):
        emp = db.query(MasterEmployee).filter(MasterEmployee.email == actor.email).first()
    if emp:
        return emp.emp_id, emp.name, (emp.dept or "전사공통")
    return emp_id, (payload_name.strip() or actor.name or actor.email), "전사공통"


# ==================== 1. Korean Tax Risk Guard ====================


def evaluate_expense_tax_risks(
    db: Session,
    current_user: User | None = None,
    is_admin: bool = True,
    year: int | None = None,
) -> dict[str, Any]:
    q = db.query(ErpExpenseClaim).filter(ErpExpenseClaim.state != "REJECTED")
    if current_user is not None and not is_admin:
        q = q.filter(ErpExpenseClaim.owner_email == current_user.email)
    rows = q.order_by(ErpExpenseClaim.claim_date.desc(), ErpExpenseClaim.created_at.desc()).all()
    if year:
        yr_prefix = f"{int(year):04d}-"
        rows = [r for r in rows if str(r.claim_date or "").startswith(yr_prefix)]

    claim_ids = [r.id for r in rows if r.id]
    time_by_claim: dict[str, str] = {}
    if claim_ids:
        for rec in db.query(ErpExpenseReceipt).filter(ErpExpenseReceipt.claim_id.in_(claim_ids)).all():
            if isinstance(rec.extracted_json, dict) and rec.extracted_json.get("claimTime"):
                time_by_claim[rec.claim_id] = str(rec.extracted_json["claimTime"])

    flags: list[dict[str, Any]] = []
    flagged_ids: set[str] = set()
    non_deduct_mismatch = 0

    day_vendor_groups: dict[tuple[str, str], list[ErpExpenseClaim]] = defaultdict(list)
    for r in rows:
        day_vendor_groups[(str(r.claim_date or "")[:10], str(r.vendor or "").strip().lower())].append(r)

    for r in rows:
        total = int(r.supply_amt or 0) + int(r.vat_amt or 0)
        cdate = str(r.claim_date or "")[:10]
        cat = (getattr(r, "expense_category", "CORP_CARD") or "CORP_CARD").upper()
        acct = str(r.account_code or "")
        ded = str(r.deduct or "Y").upper()
        vendor_desc = f"{r.vendor or ''} {r.description or ''}".lower()

        def _add_flag(code: str, severity: str, title: str, advice: str) -> None:
            flagged_ids.add(r.id)
            flags.append(
                {
                    "claimId": r.id,
                    "claimNo": r.claim_no,
                    "claimDate": cdate,
                    "empName": r.emp_name,
                    "ownerEmail": getattr(r, "owner_email", "") or "",
                    "vendor": r.vendor,
                    "accountCode": acct,
                    "totalAmt": total,
                    "ruleCode": code,
                    "severity": severity,
                    "title": title,
                    "advice": advice,
                }
            )

        # 1) Weekend usage (non-TRIP)
        try:
            dt = date.fromisoformat(cdate)
            if dt.weekday() in (5, 6) and cat != "TRIP":
                _add_flag(
                    "WEEKEND_USAGE",
                    "WARN",
                    "주말(토/일) 결제 의심",
                    "사적 사용이 아닌 업무 관련 지출임을 증명할 출장명령서·회의록 등 소명 적요를 보완하세요.",
                )
        except Exception:
            pass

        # 2) Late night usage (22:00 ~ 05:59)
        tm_src = f"{time_by_claim.get(r.id, '')} {r.description or ''}"
        tm_m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", tm_src)
        if tm_m:
            hr = int(tm_m.group(1))
            if hr >= 22 or hr < 6:
                _add_flag(
                    "LATE_NIGHT",
                    "WARN",
                    f"심야 시간대({tm_m.group(0)}) 지출",
                    "심야 접대·식대는 야근·고객 미팅 증빙을 첨부하고 사적 사용 시 행 분할로 제외하세요.",
                )

        # 3) Non-deductible VAT claimed as Y
        if ded == "Y" and (
            acct in {"접대비", "차량유지비"} or any(k in vendor_desc for k in _RISK_NON_DEDUCT_KEYWORDS)
        ):
            non_deduct_mismatch += 1
            _add_flag(
                "NON_DEDUCT_RISK",
                "HIGH",
                "매입세액 불공제 의심(현재 공제 Y)",
                "접대비·비영업용 소형승용차 유류/정비·항공/택시는 부가세 불공제(N) 전환이 필요합니다.",
            )

        # 4) Simple cash receipt > 30,000 KRW (적격증빙 가산세 2%)
        if cat == "CASH_SIMPLE" and total > 30_000:
            _add_flag(
                "SIMPLE_RECEIPT_30K",
                "HIGH",
                "3만원 초과 간이·현금영수증 (적격증빙 미비)",
                "3만원 초과 지출은 세금계산서·카드전표·현금영수증 미수취 시 증빙불비가산세 2% 대상입니다.",
            )

        # 5) Entertainment > 30,000 via personal/cash (손금불산입 리스크)
        if acct == "접대비" and total > 30_000 and cat in {"PERSONAL_CARD", "CASH_SIMPLE"}:
            _add_flag(
                "ENTERTAINMENT_30K",
                "HIGH",
                "3만원 초과 접대비 법인카드 미사용",
                "건당 3만원 초과 접대비는 법인명의 신용카드 미사용 시 전액 손금불산입됩니다.",
            )

        # 6) Split payment suspect (same date & vendor >= 2 claims >= 100k total)
        grp = day_vendor_groups.get((cdate, str(r.vendor or "").strip().lower()), [])
        if len(grp) >= 2 and grp[0].id == r.id:
            grp_sum = sum(int(x.supply_amt or 0) + int(x.vat_amt or 0) for x in grp)
            if grp_sum >= 100_000:
                _add_flag(
                    "SPLIT_PAYMENT_SUSPECT",
                    "WARN",
                    f"동일 일자·가맹점 분할결제 의심 ({len(grp)}건 합계 {grp_sum:,}원)",
                    "한도 회피용 분할 결제 여부를 확인하고 합산 적격증빙 규정을 점검하세요.",
                )

    high_cnt = sum(1 for f in flags if f["severity"] == "HIGH")
    warn_cnt = sum(1 for f in flags if f["severity"] == "WARN")
    return {
        "summary": {
            "totalScanned": len(rows),
            "flaggedClaims": len(flagged_ids),
            "highCount": high_cnt,
            "warnCount": warn_cnt,
            "nonDeductMismatchCount": non_deduct_mismatch,
            "scopeMode": "ADMIN_ALL" if (current_user is None or is_admin) else "PERSONAL",
        },
        "flags": flags,
    }


# ==================== 2. Vehicle Logs & Business Use Ratio (1,500만 / 800만 Cap) ====================


def _serialize_vehicle_log(r: ErpVehicleLog) -> dict[str, Any]:
    dist = float(r.distance_km or 0.0)
    bdist = float(r.business_km or 0.0)
    return {
        "id": r.id,
        "logNo": r.log_no,
        "vehicleNo": r.vehicle_no,
        "vehicleName": r.vehicle_name,
        "driveDate": r.drive_date,
        "empId": r.emp_id,
        "empName": r.emp_name,
        "ownerEmail": r.owner_email,
        "departure": r.departure,
        "destination": r.destination,
        "purpose": r.purpose,
        "purposeNote": r.purpose_note,
        "odometerStartKm": float(r.odometer_start_km or 0.0),
        "odometerEndKm": float(r.odometer_end_km or 0.0),
        "distanceKm": round(dist, 1),
        "businessKm": round(bdist, 1),
        "fuelTollKrw": int(r.fuel_toll_krw or 0),
        "claimId": r.claim_id,
    }


def list_vehicle_logs(
    db: Session,
    current_user: User | None = None,
    is_admin: bool = True,
    year: int | None = None,
) -> dict[str, Any]:
    q = db.query(ErpVehicleLog)
    if current_user is not None and not is_admin:
        q = q.filter(ErpVehicleLog.owner_email == current_user.email)
    rows = q.order_by(ErpVehicleLog.drive_date.desc(), ErpVehicleLog.created_at.desc()).all()
    if year:
        yr = f"{int(year):04d}-"
        rows = [r for r in rows if str(r.drive_date or "").startswith(yr)]

    by_car: dict[str, dict[str, Any]] = {}
    for r in rows:
        vno = str(r.vehicle_no or "미지정차량").strip() or "미지정차량"
        slot = by_car.setdefault(
            vno,
            {
                "vehicleNo": vno,
                "vehicleName": r.vehicle_name or vno,
                "logCount": 0,
                "totalDistanceKm": 0.0,
                "businessDistanceKm": 0.0,
                "fuelTollKrw": 0,
            },
        )
        if r.vehicle_name and slot["vehicleName"] == vno:
            slot["vehicleName"] = r.vehicle_name
        slot["logCount"] += 1
        slot["totalDistanceKm"] += float(r.distance_km or 0.0)
        slot["businessDistanceKm"] += float(r.business_km or 0.0)
        slot["fuelTollKrw"] += int(r.fuel_toll_krw or 0)

    car_summaries = []
    for slot in by_car.values():
        tot_km = round(slot["totalDistanceKm"], 1)
        biz_km = round(slot["businessDistanceKm"], 1)
        ratio = round((biz_km / tot_km) * 100.0, 1) if tot_km > 0 else 0.0
        has_log = slot["logCount"] > 0 and tot_km > 0
        # 법인세법 제27조의2: 운행기록부 작성 시 업무사용비율만큼 손금산입(감가상각 800만 한도), 미작성 시 연 1,500만 한도
        disallowed = round(slot["fuelTollKrw"] * max(0.0, 100.0 - ratio) / 100.0) if has_log else max(0, slot["fuelTollKrw"] - 15_000_000)
        car_summaries.append(
            {
                **slot,
                "totalDistanceKm": tot_km,
                "businessDistanceKm": biz_km,
                "businessRatioPct": ratio,
                "taxRuleMode": "운행기록부 업무비율 적용 (감가상각 800만 한도)" if has_log else "운행기록부 미작성 (연 1,500만 한도)",
                "deductibleCapKrw": 0 if has_log else 15_000_000,
                "depreciationCapKrw": 8_000_000,
                "estimatedDisallowedKrw": disallowed,
            }
        )

    return {
        "logs": [_serialize_vehicle_log(r) for r in rows],
        "vehicleSummary": car_summaries,
        "scopeMode": "ADMIN_ALL" if (current_user is None or is_admin) else "PERSONAL",
    }


def create_vehicle_log(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    vehicle_no = str(payload.get("vehicleNo") or "").strip().upper()
    if not vehicle_no:
        raise ValueError("차량번호를 입력하세요. (예: 12가3456)")
    drive_date = str(payload.get("driveDate") or date.today().isoformat())[:10]
    purpose = str(payload.get("purpose") or "BUSINESS").strip().upper()
    if purpose not in {"BUSINESS", "COMMUTE", "PERSONAL"}:
        purpose = "BUSINESS"

    odo_start = max(0.0, float(payload.get("odometerStartKm") or 0.0))
    odo_end = max(0.0, float(payload.get("odometerEndKm") or 0.0))
    dist = float(payload.get("distanceKm") or 0.0)
    if dist <= 0 and odo_end > odo_start:
        dist = odo_end - odo_start
    if dist <= 0:
        raise ValueError("주행거리(km) 또는 주행 전·후 누적거리를 정확히 입력하세요.")

    biz_km = dist if purpose in {"BUSINESS", "COMMUTE"} else 0.0
    fuel_toll = max(0, int(round(float(payload.get("fuelTollKrw") or 0))))
    emp_id, emp_name, dept = _resolve_emp_identity(db, str(payload.get("empId") or ""), actor, str(payload.get("empName") or ""))

    claim_id = ""
    if bool(payload.get("createClaim")) and fuel_toll > 0:
        sup = max(1, round(fuel_toll / 1.1))
        vat = max(0, fuel_toll - sup)
        clm_res = create_expense_claim(
            db,
            {
                "claimDate": drive_date,
                "empId": emp_id,
                "dept": dept,
                "projectCode": str(payload.get("projectCode") or "").strip().upper(),
                "vendor": str(payload.get("vendor") or f"차량유류·통행 ({vehicle_no})").strip(),
                "description": f"[운행일지 {vehicle_no}] {payload.get('departure') or ''}→{payload.get('destination') or ''} ({dist:.1f}km)",
                "accountCode": "차량유지비",
                "supplyAmt": sup,
                "vatAmt": vat,
                "deduct": "N",
                "expenseCategory": "VEHICLE",
                "ownerEmail": actor.email,
            },
            actor,
        )
        claim_id = clm_res["claim"]["id"]

    row = ErpVehicleLog(
        id=str(uuid4()),
        log_no=next_doc_no(db, ErpVehicleLog, ErpVehicleLog.log_no, "VHL", width=4),
        vehicle_no=vehicle_no,
        vehicle_name=str(payload.get("vehicleName") or vehicle_no).strip(),
        drive_date=drive_date,
        emp_id=emp_id,
        emp_name=emp_name,
        owner_email=actor.email,
        departure=str(payload.get("departure") or "").strip(),
        destination=str(payload.get("destination") or "").strip(),
        purpose=purpose,
        purpose_note=str(payload.get("purposeNote") or "").strip(),
        odometer_start_km=odo_start,
        odometer_end_km=odo_end if odo_end > 0 else (odo_start + dist if odo_start > 0 else 0.0),
        distance_km=round(dist, 1),
        business_km=round(biz_km, 1),
        fuel_toll_krw=fuel_toll,
        claim_id=claim_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"ok": True, "log": _serialize_vehicle_log(row), "claimId": claim_id}


def delete_vehicle_log(db: Session, log_id: str, actor: User, is_admin: bool = False) -> dict[str, Any]:
    row = db.query(ErpVehicleLog).filter(ErpVehicleLog.id == log_id).first()
    if not row:
        raise ValueError("운행일지를 찾을 수 없습니다.")
    if not is_admin and row.owner_email != actor.email:
        raise PermissionError("본인이 작성한 운행일지만 삭제할 수 있습니다.")
    # 승인된 차량비의 운행기록부 근거가 사라지지 않게 막고, 상신 중인 지출결의는 함께 지운다
    linked = db.query(ErpExpenseClaim).filter(ErpExpenseClaim.id == row.claim_id).first() if row.claim_id else None
    if linked is not None and linked.state == "APPROVED":
        raise ValueError("승인된 차량비의 운행일지는 삭제할 수 없습니다. 지출결의 승인을 먼저 취소하세요.")
    if linked is not None and linked.state in {"SUBMITTED", "DRAFT"}:
        db.delete(linked)
    log_no = row.log_no
    db.delete(row)
    db.commit()
    return {"ok": True, "logNo": log_no}


# ==================== 3. Business Trip Settlements ====================


def _serialize_trip(r: ErpTripSettlement, claim_state_map: dict[str, str] | None = None) -> dict[str, Any]:
    st = (claim_state_map or {}).get(r.claim_id, r.state) if r.claim_id else r.state
    return {
        "id": r.id,
        "tripNo": r.trip_no,
        "title": r.title,
        "destination": r.destination,
        "startDate": r.start_date,
        "endDate": r.end_date,
        "daysCount": int(r.days_count or 1),
        "empId": r.emp_id,
        "empName": r.emp_name,
        "dept": r.dept,
        "ownerEmail": r.owner_email,
        "projectCode": r.project_code,
        "perDiemDailyKrw": int(r.per_diem_daily_krw or 0),
        "perDiemTotalKrw": int(r.per_diem_total_krw or 0),
        "lodgingKrw": int(r.lodging_krw or 0),
        "transportKrw": int(r.transport_krw or 0),
        "mealMiscKrw": int(r.meal_misc_krw or 0),
        "totalKrw": int(r.total_krw or 0),
        "paymentKind": r.payment_kind,
        "claimId": r.claim_id,
        "state": st,
        "note": r.note,
    }


def list_trip_settlements(
    db: Session,
    current_user: User | None = None,
    is_admin: bool = True,
) -> dict[str, Any]:
    q = db.query(ErpTripSettlement)
    if current_user is not None and not is_admin:
        q = q.filter(ErpTripSettlement.owner_email == current_user.email)
    rows = q.order_by(ErpTripSettlement.created_at.desc()).all()
    cids = [r.claim_id for r in rows if r.claim_id]
    claim_state_map = {}
    if cids:
        for c in db.query(ErpExpenseClaim).filter(ErpExpenseClaim.id.in_(cids)).all():
            claim_state_map[c.id] = c.state
    return {
        "trips": [_serialize_trip(r, claim_state_map) for r in rows],
        "scopeMode": "ADMIN_ALL" if (current_user is None or is_admin) else "PERSONAL",
    }


def create_trip_settlement(db: Session, payload: dict[str, Any], actor: User) -> dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    dest = str(payload.get("destination") or "").strip()
    if not title or not dest:
        raise ValueError("출장 목적 및 출장지를 입력하세요.")
    s_date = str(payload.get("startDate") or date.today().isoformat())[:10]
    e_date = str(payload.get("endDate") or s_date)[:10]
    try:
        d_s = date.fromisoformat(s_date)
        d_e = date.fromisoformat(e_date)
        calc_days = max(1, (d_e - d_s).days + 1)
    except Exception:
        calc_days = max(1, int(payload.get("daysCount") or 1))
    days_cnt = max(1, int(payload.get("daysCount") or calc_days))

    per_diem_daily = max(0, int(round(float(payload.get("perDiemDailyKrw") or 0))))
    per_diem_tot = days_cnt * per_diem_daily
    lodging = max(0, int(round(float(payload.get("lodgingKrw") or 0))))
    transport = max(0, int(round(float(payload.get("transportKrw") or 0))))
    meal_misc = max(0, int(round(float(payload.get("mealMiscKrw") or 0))))
    total = per_diem_tot + lodging + transport + meal_misc
    if total <= 0:
        raise ValueError("일비·숙박비·교통비·식비 합계가 0원보다 커야 합니다.")

    pkind = str(payload.get("paymentKind") or "PERSONAL_CARD").strip().upper()
    if pkind not in {"PERSONAL_CARD", "CORP_CARD", "CASH_SIMPLE"}:
        pkind = "PERSONAL_CARD"

    emp_id, emp_name, dept = _resolve_emp_identity(db, str(payload.get("empId") or ""), actor, str(payload.get("empName") or ""))
    row = ErpTripSettlement(
        id=str(uuid4()),
        trip_no=next_doc_no(db, ErpTripSettlement, ErpTripSettlement.trip_no, "TRP", width=4),
        title=title,
        destination=dest,
        start_date=s_date,
        end_date=e_date,
        days_count=days_cnt,
        emp_id=emp_id,
        emp_name=emp_name,
        dept=str(payload.get("dept") or dept).strip() or dept,
        owner_email=actor.email,
        project_code=str(payload.get("projectCode") or "").strip().upper(),
        per_diem_daily_krw=per_diem_daily,
        per_diem_total_krw=per_diem_tot,
        lodging_krw=lodging,
        transport_krw=transport,
        meal_misc_krw=meal_misc,
        total_krw=total,
        payment_kind=pkind,
        claim_id="",
        state="DRAFT",
        note=str(payload.get("note") or "").strip(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"ok": True, "trip": _serialize_trip(row)}


def submit_trip_to_expense_claim(
    db: Session,
    trip_id: str,
    actor: User,
    is_admin: bool = False,
) -> dict[str, Any]:
    row = db.query(ErpTripSettlement).filter(ErpTripSettlement.id == trip_id).first()
    if not row:
        raise ValueError("출장 정산서를 찾을 수 없습니다.")
    if not is_admin and row.owner_email != actor.email:
        raise PermissionError("본인이 작성한 출장 정산서만 지출결의로 상신할 수 있습니다.")
    if row.claim_id or row.state != "DRAFT":
        raise ValueError("이미 지출결의가 생성된 출장 정산서입니다.")

    exp_cat = "PERSONAL_CARD" if row.payment_kind == "PERSONAL_CARD" else ("CASH_SIMPLE" if row.payment_kind == "CASH_SIMPLE" else "TRIP")
    # 일비는 면세(부가세 없음), 실비(숙박+교통) 포함 공급가·부가세 근사 분리
    taxable_part = int(row.lodging_krw or 0) + int(row.transport_krw or 0) + int(row.meal_misc_krw or 0)
    sup_part = round(taxable_part / 1.1) if taxable_part > 0 else 0
    vat_part = max(0, taxable_part - sup_part)
    sup = int(row.per_diem_total_krw or 0) + sup_part

    clm_res = create_expense_claim(
        db,
        {
            "claimDate": row.end_date or date.today().isoformat(),
            "empId": row.emp_id,
            "dept": row.dept,
            "projectCode": row.project_code,
            "vendor": f"출장정산 ({row.destination})",
            "description": f"[{row.trip_no}] {row.title} ({row.days_count}일 · 일비 {row.per_diem_total_krw:,}원 / 실비 {taxable_part:,}원)",
            "accountCode": "출장비(여비교통비)",
            "supplyAmt": sup,
            "vatAmt": vat_part,
            "deduct": "Y" if vat_part > 0 and row.payment_kind != "CASH_SIMPLE" else "N",
            "expenseCategory": exp_cat,
            "ownerEmail": row.owner_email or actor.email,
        },
        actor,
    )
    clm = clm_res["claim"]
    row.claim_id = clm["id"]
    row.state = "SUBMITTED"
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return {"ok": True, "trip": _serialize_trip(row), "claim": clm}


def delete_trip_settlement(db: Session, trip_id: str, actor: User, is_admin: bool = False) -> dict[str, Any]:
    row = db.query(ErpTripSettlement).filter(ErpTripSettlement.id == trip_id).first()
    if not row:
        raise ValueError("출장 정산서를 찾을 수 없습니다.")
    if not is_admin and row.owner_email != actor.email:
        raise PermissionError("본인이 작성한 출장 정산서만 삭제할 수 있습니다.")
    # 화면의 상태는 연결된 지출결의에서 오므로, 지출결의가 승인(원장 전기)됐으면 지울 수 없다
    linked = db.query(ErpExpenseClaim).filter(ErpExpenseClaim.id == row.claim_id).first() if row.claim_id else None
    if row.state == "APPROVED" or (linked is not None and linked.state == "APPROVED"):
        raise ValueError("승인 완료된 출장 정산서는 삭제할 수 없습니다.")
    if linked is not None and linked.state in {"SUBMITTED", "DRAFT"}:
        # 상신 중인 지출결의만 남으면 나중에 승인되어 근거 없이 원장에 오르므로 함께 지운다
        db.delete(linked)
    trip_no = row.trip_no
    db.delete(row)
    db.commit()
    return {"ok": True, "tripNo": trip_no}


# ==================== 4. Personal-Card Bulk Reimbursement Batch (CMS / Payroll) ====================


def _serialize_reimburse_batch(b: ErpReimburseBatch) -> dict[str, Any]:
    return {
        "id": b.id,
        "batchNo": b.batch_no,
        "payMonth": b.pay_month,
        "payoutMethod": b.payout_method,
        "claimIds": list(b.claim_ids_json or []),
        "empSummary": list(b.emp_summary_json or []),
        "totalClaims": int(b.total_claims or 0),
        "totalKrw": int(b.total_krw or 0),
        "executedBy": b.executed_by,
        "createdAt": b.created_at.isoformat() if b.created_at else "",
    }


def list_reimburse_batches(db: Session) -> dict[str, Any]:
    rows = db.query(ErpReimburseBatch).order_by(ErpReimburseBatch.created_at.desc()).limit(25).all()
    unpaid_rows = (
        db.query(ErpExpenseClaim)
        .filter(
            ErpExpenseClaim.state == "APPROVED",
            ErpExpenseClaim.is_reimbursable.is_(True),
            ErpExpenseClaim.reimb_state == "UNPAID",
        )
        .all()
    )
    unpaid_total = sum(int(r.supply_amt or 0) + int(r.vat_amt or 0) for r in unpaid_rows)
    return {
        "batches": [_serialize_reimburse_batch(b) for b in rows],
        "unpaidCount": len(unpaid_rows),
        "unpaidTotalKrw": unpaid_total,
    }


def execute_reimburse_batch(
    db: Session,
    *,
    claim_ids: list[str] | None = None,
    pay_month: str = "",
    payout_method: str = "CMS_TRANSFER",
    actor: User,
) -> dict[str, Any]:
    """Settle APPROVED unpaid personal-card claims into a payout batch (no TxLedger double-counting)."""
    q = db.query(ErpExpenseClaim).filter(
        ErpExpenseClaim.state == "APPROVED",
        ErpExpenseClaim.is_reimbursable.is_(True),
        ErpExpenseClaim.reimb_state == "UNPAID",
    )
    if claim_ids:
        q = q.filter(ErpExpenseClaim.id.in_(claim_ids))
    targets = q.order_by(ErpExpenseClaim.claim_date.asc()).all()
    if not targets:
        raise ValueError("정산할 승인완료 미환급 개인카드 내역이 없습니다.")

    pm_norm = pay_month.strip() or date.today().strftime("%Y-%m")
    method_norm = payout_method.strip().upper()
    if method_norm not in {"CMS_TRANSFER", "PAYROLL_ADD"}:
        method_norm = "CMS_TRANSFER"

    by_emp: dict[str, dict[str, Any]] = {}
    claim_ids_done: list[str] = []
    total_krw = 0
    now = datetime.now(timezone.utc)

    for c in targets:
        amt = int(c.supply_amt or 0) + int(c.vat_amt or 0)
        total_krw += amt
        c.reimb_state = "PAID"
        c.updated_at = now
        claim_ids_done.append(c.id)
        key = c.owner_email or c.emp_id or c.emp_name or c.id
        slot = by_emp.setdefault(
            key,
            {
                "empId": c.emp_id,
                "empName": c.emp_name,
                "ownerEmail": c.owner_email,
                "claimCount": 0,
                "totalKrw": 0,
            },
        )
        slot["claimCount"] += 1
        slot["totalKrw"] += amt

    emp_summary = sorted(by_emp.values(), key=lambda x: x["totalKrw"], reverse=True)
    batch = ErpReimburseBatch(
        id=str(uuid4()),
        batch_no=next_doc_no(db, ErpReimburseBatch, ErpReimburseBatch.batch_no, "RMB", width=4),
        pay_month=pm_norm,
        payout_method=method_norm,
        claim_ids_json=claim_ids_done,
        emp_summary_json=emp_summary,
        total_claims=len(claim_ids_done),
        total_krw=total_krw,
        executed_by=actor.name or actor.email,
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["직원코드", "성명", "계정", "정산건수", "지급금액(원)", "지급방식", "귀속월"])
    method_label = "급여합산지급" if method_norm == "PAYROLL_ADD" else "계좌이체(CMS)"
    for row_s in emp_summary:
        writer.writerow(
            [
                row_s["empId"],
                row_s["empName"],
                row_s["ownerEmail"],
                row_s["claimCount"],
                row_s["totalKrw"],
                method_label,
                pm_norm,
            ]
        )

    return {
        "ok": True,
        "batch": _serialize_reimburse_batch(batch),
        "bankCsv": "\ufeff" + buf.getvalue(),
    }
