"""100% deterministic Korean 4-insurance & year-end bonus tax-saving simulation engine."""

from __future__ import annotations

import calendar
import math
import re
from datetime import date
from typing import Any

from app.services.tax_service import calculate_income_or_corp_tax, is_individual_entity


def floor10(v: float | int) -> int:
    return int(math.floor(float(v or 0) / 10.0) * 10)


def clamp_val(val: float, cap_min: float | None, cap_max: float | None) -> float:
    v = float(val or 0)
    if cap_min is not None:
        v = max(float(cap_min), v)
    if cap_max is not None:
        v = min(float(cap_max), v)
    return v


NON_TAX_MONTHLY_CAP = 200_000  # 소득세법 시행령 제12조·제17조의2: 식대·자가운전보조금·연구보조비 월 20만원


def capped_non_tax(meal: int, car: int, childcare: int, research: int, childcare_kids: int = 1) -> int:
    """비과세 한도를 넘는 금액은 과세 급여로 본다. 보육수당은 6세 이하 자녀 1명당 월 20만원까지 (소득세법 시행령 제17조의2)."""
    cap = NON_TAX_MONTHLY_CAP
    kids = max(0, int(childcare_kids or 0))
    return min(max(0, meal), cap) + min(max(0, car), cap) + min(max(0, childcare), cap * kids) + min(max(0, research), cap)


def _childcare_kids(e: dict[str, Any]) -> int:
    v = e.get("childcareKids") if e.get("childcareKids") is not None else e.get("childcare_kids")
    return 1 if v is None else max(0, int(v))


def statutory_insurance_defaults(ref_ym: str | None = None) -> dict[str, float]:
    """기준월에 시행 중인 법정 4대보험 요율과 국민연금 기준소득월액 상·하한."""
    ym = (ref_ym or date.today().isoformat())[:7]
    if ym >= "2026-07":
        nps_min, nps_max = 410_000.0, 6_590_000.0  # 2026.7~2027.6 (국민연금심의위원회 2026.1.9)
    elif ym >= "2025-07":
        nps_min, nps_max = 400_000.0, 6_370_000.0
    else:
        nps_min, nps_max = 390_000.0, 6_170_000.0
    y2026 = ym >= "2026-01"
    return {
        "nps_emp": 0.0475 if y2026 else 0.045,  # 2026년 9.5% (국민연금법 개정, 매년 0.5%p 인상)
        "nps_er": 0.0475 if y2026 else 0.045,
        "nps_min": nps_min,
        "nps_max": nps_max,
        "nhis_emp": 0.03595 if y2026 else 0.03545,  # 2026년 7.19%
        "nhis_er": 0.03595 if y2026 else 0.03545,
        "nhis_min": 279_266.0,
        "nhis_max": 119_150_700.0,
        "ltc_rate": 0.1314 if y2026 else 0.1295,  # 2026년 0.9448% (건강보험료의 13.14%)
        "ei_emp": 0.009,
        "ei_er": 0.0115,  # 실업급여 0.9% + 고용안정·직업능력개발 0.25% (150인 미만)
        "ei_stab_er": 0.0025,
        "iaci_er": 0.0147,  # 2026년 산재보험 평균요율 (업종별 요율은 설정에서 입력)
    }


# 고용보험 고용안정·직업능력개발사업 사업주 부담률 (고용보험 및 산업재해보상보험의 보험료징수 등에 관한 법률 시행령 제12조)
EI_STABILITY_TIERS: dict[str, tuple[float, str]] = {
    "UNDER150": (0.0025, "상시근로자 150인 미만"),
    "PRIORITY150": (0.0045, "150인 이상 우선지원대상기업"),
    "TO999": (0.0065, "150인 이상 1,000인 미만"),
    "OVER1000": (0.0085, "1,000인 이상·국가·지방자치단체"),
}
EXEC_RAW_TYPES = {"CORP_CEO", "SOLE_OWNER", "EXECUTIVE"}


def resolve_ei_tier(tier: str | None, headcount: int) -> str:
    t = str(tier or "AUTO").strip().upper()
    if t in EI_STABILITY_TIERS:
        return t
    return "UNDER150" if headcount < 150 else "PRIORITY150"


def apply_company_insurance_settings(rates: dict[str, float], company: dict[str, Any] | None, headcount: int = 0) -> dict[str, float]:
    """사업장 규모(고용안정 요율)와 업종별 산재보험료율을 반영한다."""
    company = company or {}
    tier = resolve_ei_tier(company.get("ins_size_tier"), headcount)
    stab = EI_STABILITY_TIERS[tier][0]
    rates["ei_stab_er"] = stab
    rates["ei_er"] = round(float(rates.get("ei_emp", 0.009)) + stab, 6)
    try:
        iaci_pct = float(str(company.get("iaci_rate_pct") or "").strip() or 0)
    except ValueError:
        iaci_pct = 0.0
    if 0 < iaci_pct < 20:
        rates["iaci_er"] = round(iaci_pct / 100.0, 6)
    return rates


def _rows_in_force(active_rates: list[dict[str, Any]] | None, ref_ym: str | None) -> list[dict[str, Any]]:
    """같은 항목의 요율이 여러 건이면 기준월에 시행 중인 행만 남긴다 (없으면 가장 최근에 시행된 행)."""
    if not ref_ym:
        return list(active_rates or [])
    ref_day = f"{ref_ym[:7]}-01"
    by_key: dict[str, list[dict[str, Any]]] = {}
    for row in active_rates or []:
        key = str(row.get("rule_key") or row.get("key") or row.get("rule_id") or row.get("id") or "")
        by_key.setdefault(key, []).append(row)
    picked: list[dict[str, Any]] = []
    for rows in by_key.values():
        def _from(r: dict[str, Any]) -> str:
            return str(r.get("effective_from") or r.get("effFrom") or "0000-00-00")

        def _to(r: dict[str, Any]) -> str:
            return str(r.get("effective_to") or r.get("effTo") or "9999-12-31")

        cover = [r for r in rows if _from(r) <= ref_day <= _to(r)]
        if cover:
            picked.append(max(cover, key=_from))
            continue
        started = [r for r in rows if _from(r) <= ref_day]
        if started:
            picked.append(max(started, key=_from))
    return picked


def _parse_man_won(disp: str, label: str) -> float | None:
    m = re.search(label + r"\s*([\d,.]+)\s*만", disp)
    if not m:
        return None
    return float(m.group(1).replace(",", "")) * 10_000.0


def _extract_insurance_rates(active_rates: list[dict[str, Any]] | None, ref_ym: str | None = None) -> dict[str, float]:
    rates: dict[str, float] = statutory_insurance_defaults(ref_ym)
    for row in _rows_in_force(active_rates, ref_ym):
        rid = str(row.get("rule_id") or row.get("id") or "")
        key = str(row.get("rule_key") or row.get("key") or "")
        disp = str(row.get("rate_display") or row.get("val") or "")
        rval = float(row.get("rate_value") or row.get("rateValue") or 0)
        if rval <= 0:
            continue
        if rid.startswith("NPS") or key == "NPS":
            rates["nps_emp"] = rval
            rates["nps_er"] = rval
            hi = _parse_man_won(disp, "상한")
            lo = _parse_man_won(disp, "하한")
            if hi:
                rates["nps_max"] = hi
            if lo:
                rates["nps_min"] = lo
        elif rid.startswith("NHIS") or key == "NHIS":
            rates["nhis_emp"] = rval
            rates["nhis_er"] = rval
        elif rid.startswith("LTC") or key == "LTC":
            rates["ltc_rate"] = rval
        elif rid.startswith("EI") or key == "EI":
            # 근로자 부담분(실업급여)만 요율 행에서 읽고, 사업주 부담은 실업급여 + 규모별 고용안정 요율로 계산한다
            rates["ei_emp"] = rval
            rates["ei_er"] = round(rval + rates.get("ei_stab_er", 0.0025), 6)
        elif rid.startswith("IACI") or key == "IACI":
            rates["iaci_er"] = rval
    return rates


def simulate_year_end_bonus(
    bonus_total: int,
    distribution_mode: str,
    target_headcount: int,
    employees: list[dict[str, Any]],
    profit_before: int,
    entity_type: str = "CORP",
    is_sme: bool = True,
    active_rates: list[dict[str, Any]] | None = None,
    company: dict[str, Any] | None = None,
) -> dict[str, Any]:
    B = max(0, int(bonus_total or 0))
    mode = str(distribution_mode or "PROPORTIONAL").upper()
    is_sole = is_individual_entity(entity_type)
    active_emps = [e for e in employees if str(e.get("status", "ACTIVE")) == "ACTIVE"]
    ins = apply_company_insurance_settings(
        _extract_insurance_rates(active_rates, date.today().isoformat()[:7]), company, len(active_emps)
    )
    headcount = max(len(active_emps), int(target_headcount or len(active_emps) or 1))

    def is_owner(e: dict[str, Any]) -> bool:
        return str(e.get("rawType") or e.get("raw_type") or e.get("employment_type") or "").upper() in {
            "CORP_CEO",
            "SOLE_OWNER",
        }

    staff_emps = [e for e in active_emps if not is_owner(e)]
    owner_count = len(active_emps) - len(staff_emps)
    staff_headcount = max(1, headcount - owner_count)
    scale_all = (headcount / len(active_emps)) if active_emps else 1.0
    scale_staff = (staff_headcount / len(staff_emps)) if staff_emps else 1.0
    total_base = sum(int(e.get("base") if e.get("base") is not None else (e.get("base_salary") or 0)) for e in active_emps)

    weighted_ins_delta = 0.0
    owner_bonus_sum = 0
    breakdown = []

    for e in active_emps:
        owner = is_owner(e)
        base_sal = int(e.get("base") if e.get("base") is not None else (e.get("base_salary") or 0))
        meal = int(e.get("meal") if e.get("meal") is not None else (e.get("non_tax_meal") or 0))
        car_alw = int(e.get("carAllowance") if e.get("carAllowance") is not None else (e.get("non_tax_car") or 0))
        child_alw = int(e.get("childcareAllowance") if e.get("childcareAllowance") is not None else (e.get("non_tax_childcare") or 0))
        res_alw = int(e.get("researchAllowance") if e.get("researchAllowance") is not None else (e.get("non_tax_research") or 0))
        custom_b = int(e.get("customBonus") if e.get("customBonus") is not None else (e.get("custom_bonus") or 0))
        total_non_tax = capped_non_tax(meal, car_alw, child_alw, res_alw, _childcare_kids(e))

        if mode == "INDIVIDUAL":
            share = custom_b
        elif mode == "PROPORTIONAL" and total_base > 0:
            share = round((B / scale_all) * (base_sal / total_base))
        elif mode == "STAFF_ONLY":
            share = 0 if owner else round(B / staff_headcount)
        else:
            share = round(B / headcount)

        if owner:
            owner_bonus_sum += share

        monthly_taxable = max(0, base_sal - total_non_tax)
        skip_ins = is_sole and owner

        nps_before = clamp_val(monthly_taxable, ins["nps_min"], ins["nps_max"])
        nps_after = clamp_val(monthly_taxable + (share / 12.0), ins["nps_min"], ins["nps_max"])
        nps_delta = 0 if skip_ins else floor10(12 * max(0.0, nps_after - nps_before) * ins["nps_er"])

        annual_max_nhis = ins["nhis_max"] * 12.0
        eligible_nhis_share = max(0.0, min(float(share), annual_max_nhis - monthly_taxable * 12.0))
        nhis_base_delta = 0 if skip_ins else floor10(eligible_nhis_share * ins["nhis_er"])
        ltc_delta = 0 if skip_ins else floor10(nhis_base_delta * ins["ltc_rate"])
        nhis_delta = nhis_base_delta + ltc_delta

        # 대표·등기임원은 고용보험·산재보험 적용 대상이 아니다
        is_exec = str(e.get("rawType") or e.get("raw_type") or "").upper() in EXEC_RAW_TYPES
        ei_iaci = 0 if (owner or is_exec) else (floor10(share * ins["ei_er"]) + floor10(share * ins["iaci_er"]))
        emp_delta = nps_delta + nhis_delta + ei_iaci
        weighted_ins_delta += (0 if owner else emp_delta * scale_staff) if mode == "STAFF_ONLY" else (emp_delta * scale_all)

        breakdown.append(
            {
                "id": e.get("id") or e.get("emp_id"),
                "name": e.get("name"),
                "type": ("개인 대표(비용제외)" if (is_sole and owner) else (e.get("type") or e.get("employment_type"))),
                "rawType": ("SOLE_OWNER" if (is_sole and owner) else (e.get("rawType") or e.get("raw_type"))),
                "base": base_sal,
                "share": share,
                "npsDelta": nps_delta,
                "nhisDelta": nhis_delta,
                "eiIaci": ei_iaci,
                "employerInsDelta": emp_delta,
            }
        )

    effective_B = sum(item["share"] for item in breakdown) if mode == "INDIVIDUAL" else B
    ins_delta = floor10(weighted_ins_delta)
    deductible_bonus = max(0, effective_B - owner_bonus_sum) if is_sole else effective_B
    p_before = max(0, int(profit_before or 0))
    p_after = max(0, p_before - deductible_bonus - ins_delta)

    tax_before = calculate_income_or_corp_tax(p_before, entity_type=entity_type, is_sme=is_sme, rate_rows=active_rates)["total"]
    tax_after = calculate_income_or_corp_tax(p_after, entity_type=entity_type, is_sme=is_sme, rate_rows=active_rates)["total"]
    tax_saving = max(0, tax_before - tax_after)
    net_cash_out = effective_B + ins_delta - tax_saving

    return {
        "bonusTotal": effective_B,
        "deductibleBonus": deductible_bonus,
        "employerInsDelta": ins_delta,
        "profitBefore": p_before,
        "profitAfter": p_after,
        "taxBefore": tax_before,
        "taxAfter": tax_after,
        "taxSavingEst": tax_saving,
        "netCashOut": net_cash_out,
        "breakdown": breakdown,
    }


def is_employee_active_in_month(emp: dict[str, Any], year: int, month: int) -> bool:
    """Return True if employee is active during the given YYYY-MM (hire_ym <= target_ym <= resign_ym)."""
    status = str(emp.get("status", "ACTIVE"))
    resign_raw = str(emp.get("resignDate") or emp.get("resign_date") or "").strip()
    # 퇴직자도 퇴직월까지는 급여 대상이다 (지난 달 급여를 다시 계산할 때 빠지지 않게). 휴직자는 무급으로 본다.
    if status == "RESIGNED" and not resign_raw:
        return False
    if status not in {"ACTIVE", "RESIGNED"}:
        return False
    target_ym = f"{year:04d}-{month:02d}"
    hire_ym = str(emp.get("hireDate") or emp.get("hire_date") or "2000-01-01").strip()[:7] or "2000-01"
    if hire_ym > target_ym:
        return False
    resign_raw = str(emp.get("resignDate") or emp.get("resign_date") or "").strip()
    if resign_raw:
        resign_ym = resign_raw[:7]
        if resign_ym < target_ym:
            return False
    return True


def calc_month_proration(emp: dict[str, Any], year: int, month: int) -> tuple[int, int, float]:
    """Calculate worked days, total days in month, and proration ratio for mid-month hire/resignation."""
    days_in_month = calendar.monthrange(year, month)[1]
    target_ym = f"{year:04d}-{month:02d}"

    start_day = 1
    hire_raw = str(emp.get("hireDate") or emp.get("hire_date") or "").strip()
    if len(hire_raw) >= 10 and hire_raw[:7] == target_ym:
        try:
            start_day = max(1, min(days_in_month, int(hire_raw[8:10])))
        except ValueError:
            start_day = 1

    end_day = days_in_month
    resign_raw = str(emp.get("resignDate") or emp.get("resign_date") or "").strip()
    if len(resign_raw) >= 10 and resign_raw[:7] == target_ym:
        try:
            end_day = max(1, min(days_in_month, int(resign_raw[8:10])))
        except ValueError:
            end_day = days_in_month

    worked_days = max(0, end_day - start_day + 1)
    ratio = 1.0 if worked_days >= days_in_month else (worked_days / float(days_in_month))
    return worked_days, days_in_month, ratio


def _ei_employer(pay: float, ins: dict[str, float]) -> int:
    """고용보험 사업주분: 실업급여와 고용안정·직업능력개발을 각각 10원 미만 절사해 더한다 (급여명세서 표기와 같게)."""
    stab = float(ins.get("ei_stab_er", 0.0025))
    unemp = max(0.0, float(ins.get("ei_er", 0.0115)) - stab)
    return floor10(pay * round(unemp, 6)) + floor10(pay * stab)


def allocate_by_weights(total: int, weights: list[float]) -> list[int]:
    """총액을 가중치대로 원 단위로 나누고, 남는 원은 소수점 이하가 큰 순서로 1원씩 더해 합계를 정확히 맞춘다."""
    T = max(0, int(round(total)))
    w = [max(0.0, float(x)) for x in weights]
    w_sum = sum(w)
    if not w or w_sum <= 0:
        return [0 for _ in weights]
    raw = [T * x / w_sum for x in w]
    out = [int(v // 1) for v in raw]
    rest = T - sum(out)
    order = sorted(range(len(raw)), key=lambda i: (-(raw[i] - out[i]), i))
    for i in order[:rest]:
        out[i] += 1
    return out


def calculate_monthly_payroll_settlement(
    employees: list[dict[str, Any]],
    bonus_mode: str,
    bonus_total: int,
    entity_type: str = "CORP",
    active_rates: list[dict[str, Any]] | None = None,
    year: int | None = None,
    month: int | None = None,
    company: dict[str, Any] | None = None,
    overtime_by_emp: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Calculate exact monthly company payroll, bonus, and employer 4-insurance for TxLedger settlement."""
    mode = str(bonus_mode or "PROPORTIONAL").upper()
    B = max(0, int(bonus_total or 0))
    is_sole = is_individual_entity(entity_type)
    ins = _extract_insurance_rates(
        active_rates, f"{year:04d}-{month:02d}" if (year is not None and month is not None) else None
    )

    if year is not None and month is not None:
        active_emps = [e for e in employees if is_employee_active_in_month(e, year, month)]
    else:
        active_emps = [e for e in employees if str(e.get("status", "ACTIVE")) == "ACTIVE"]
    ins = apply_company_insurance_settings(ins, company, len(active_emps))

    def _is_owner(e: dict[str, Any]) -> bool:
        return str(e.get("rawType") or e.get("raw_type") or "").upper() in {"CORP_CEO", "SOLE_OWNER"}

    prepared: list[dict[str, Any]] = []
    for e in active_emps:
        raw_base = int(e.get("base") if e.get("base") is not None else (e.get("base_salary") or 0))
        meal = int(e.get("meal") if e.get("meal") is not None else (e.get("non_tax_meal") or 0))
        car_alw = int(e.get("carAllowance") if e.get("carAllowance") is not None else (e.get("non_tax_car") or 0))
        child_alw = int(e.get("childcareAllowance") if e.get("childcareAllowance") is not None else (e.get("non_tax_childcare") or 0))
        res_alw = int(e.get("researchAllowance") if e.get("researchAllowance") is not None else (e.get("non_tax_research") or 0))
        custom_b = int(e.get("customBonus") if e.get("customBonus") is not None else (e.get("custom_bonus") or 0))
        raw_non_tax = capped_non_tax(meal, car_alw, child_alw, res_alw, _childcare_kids(e))

        # 국민연금·건강보험: 1일이 아닌 날 입사한 달은 부과하지 않고, 퇴사한 달은 일할하지 않은 월 보수에 부과한다
        ph_taxable = max(0, raw_base - raw_non_tax)
        hire_mid_month = False
        if year is not None and month is not None:
            hire_raw = str(e.get("hireDate") or e.get("hire_date") or "").strip()
            hire_mid_month = hire_raw[:7] == f"{year:04d}-{month:02d}" and hire_raw[8:10].isdigit() and int(hire_raw[8:10]) > 1
            worked_days, days_in_month, _ratio = calc_month_proration(e, year, month)
            if worked_days < days_in_month:
                eff_base = floor10((raw_base * worked_days) // days_in_month)
                eff_non_tax = min(eff_base, floor10((raw_non_tax * worked_days) // days_in_month))
            else:
                eff_base = raw_base
                eff_non_tax = raw_non_tax
        else:
            eff_base = raw_base
            eff_non_tax = raw_non_tax

        prepared.append(
            {
                "owner": _is_owner(e),
                "exec": str(e.get("rawType") or e.get("raw_type") or "").upper() in EXEC_RAW_TYPES,
                "eff_base": eff_base,
                "eff_non_tax": eff_non_tax,
                "custom_b": custom_b,
                "ph_taxable": 0 if hire_mid_month else (ph_taxable if eff_base != raw_base else max(0, eff_base - eff_non_tax)),
                "skip_ph": hire_mid_month,
                # 근태에서 산정한 연장·야간·휴일수당 (직원별)
                "ot": max(0, int((overtime_by_emp or {}).get(str(e.get("id") or e.get("emp_id") or ""), 0) or 0)),
            }
        )

    total_base = sum(item["eff_base"] for item in prepared)
    staff_count = sum(1 for item in prepared if not item["owner"])

    gross_base = 0
    gross_bonus = 0
    deductible_gross = 0
    employer_ins_total = 0
    overtime_total = 0
    overtime_ins_total = 0

    if mode == "PROPORTIONAL" and total_base > 0:
        weights = [item["eff_base"] for item in prepared]
    elif mode == "STAFF_ONLY":
        weights = [0 if item["owner"] else 1 for item in prepared]
    else:
        weights = [1 for _ in prepared]
    alloc = allocate_by_weights(B, weights) if mode != "INDIVIDUAL" else [0 for _ in prepared]

    for idx, item in enumerate(prepared):
        owner = item["owner"]
        base_sal = item["eff_base"]
        non_tax = item["eff_non_tax"]
        custom_b = item["custom_b"]
        monthly_taxable = max(0, base_sal - non_tax)

        bonus = custom_b if mode == "INDIVIDUAL" else alloc[idx]

        gross_base += base_sal
        gross_bonus += bonus
        if not (is_sole and owner):
            deductible_gross += base_sal + bonus

        skip_sole = is_sole and owner
        skip_ph = skip_sole or bool(item.get("skip_ph"))
        ph_taxable = int(item.get("ph_taxable", monthly_taxable))
        nps_base = clamp_val(ph_taxable, ins["nps_min"], ins["nps_max"])
        nps_after = clamp_val(ph_taxable + (bonus / 12.0), ins["nps_min"], ins["nps_max"])
        nps_er = (
            0
            if skip_ph
            else floor10(nps_base * ins["nps_er"]) + floor10(12 * max(0.0, nps_after - nps_base) * ins["nps_er"])
        )
        nhis_base_er = 0 if skip_ph else floor10((ph_taxable + bonus) * ins["nhis_er"])
        ltc_er = 0 if skip_ph else floor10(nhis_base_er * ins["ltc_rate"])
        ei_er = 0 if (owner or item.get("exec")) else _ei_employer(monthly_taxable + bonus, ins)
        iaci_er = 0 if (owner or item.get("exec")) else floor10((monthly_taxable + bonus) * ins["iaci_er"])
        employer_ins_total += nps_er + nhis_base_er + ltc_er + ei_er + iaci_er

        # 연장수당은 보수총액에 들어가 건강·장기요양·고용·산재 부담이 늘어난다.
        # 국민연금은 전년도 소득으로 정한 기준소득월액을 쓰므로 당월 수당으로 바꾸지 않는다.
        ot = int(item.get("ot") or 0)
        if ot > 0:
            overtime_total += ot
            if not skip_sole:
                deductible_gross += ot
                with_ot = monthly_taxable + bonus + ot
                nhis_ot = 0 if skip_ph else floor10((ph_taxable + bonus + ot) * ins["nhis_er"])
                ltc_ot = floor10(nhis_ot * ins["ltc_rate"])
                ei_ot = 0 if (owner or item.get("exec")) else _ei_employer(with_ot, ins)
                iaci_ot = 0 if (owner or item.get("exec")) else floor10(with_ot * ins["iaci_er"])
                extra = (nhis_ot + ltc_ot + ei_ot + iaci_ot) - (nhis_base_er + ltc_er + ei_er + iaci_er)
                overtime_ins_total += extra
                employer_ins_total += extra

    return {
        "employeeCount": len(prepared),
        "grossBase": gross_base,
        "grossBonus": gross_bonus,
        "grossPay": gross_base + gross_bonus,
        "deductibleGross": deductible_gross,
        "employerIns": employer_ins_total,
        "overtimePay": overtime_total,
        "overtimeEmployerIns": overtime_ins_total,
        "insuranceRates": ins,
    }
