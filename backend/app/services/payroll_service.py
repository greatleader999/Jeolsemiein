"""100% deterministic Korean 4-insurance & year-end bonus tax-saving simulation engine."""

from __future__ import annotations

import math
import re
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


def _extract_insurance_rates(active_rates: list[dict[str, Any]] | None) -> dict[str, float]:
    rates: dict[str, float] = {
        "nps_emp": 0.045,
        "nps_er": 0.045,
        "nps_min": 390_000.0,
        "nps_max": 6_170_000.0,
        "nhis_emp": 0.03545,
        "nhis_er": 0.03545,
        "nhis_min": 279_266.0,
        "nhis_max": 119_150_700.0,
        "ltc_rate": 0.1295,
        "ei_emp": 0.009,
        "ei_er": 0.0115,
        "iaci_er": 0.007,
    }
    for row in active_rates or []:
        rid = str(row.get("rule_id") or row.get("id") or "")
        key = str(row.get("rule_key") or row.get("key") or "")
        disp = str(row.get("rate_display") or row.get("val") or "")
        rval = float(row.get("rate_value") or 0)
        if rval <= 0:
            continue
        if rid.startswith("NPS") or key == "NPS":
            rates["nps_emp"] = rval
            rates["nps_er"] = rval
            if "637" in disp:
                rates["nps_min"], rates["nps_max"] = 400_000.0, 6_370_000.0
        elif rid.startswith("NHIS") or key == "NHIS":
            rates["nhis_emp"] = rval
            rates["nhis_er"] = rval
        elif rid.startswith("LTC") or key == "LTC":
            rates["ltc_rate"] = rval
        elif rid.startswith("EI") or key == "EI":
            rates["ei_emp"] = rval
            m_er = re.search(r"사업주\s*([\d.]+)%", disp)
            if m_er:
                rates["ei_er"] = float(m_er.group(1)) / 100.0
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
) -> dict[str, Any]:
    B = max(0, int(bonus_total or 0))
    mode = str(distribution_mode or "PROPORTIONAL").upper()
    is_sole = is_individual_entity(entity_type)
    ins = _extract_insurance_rates(active_rates)

    active_emps = [e for e in employees if str(e.get("status", "ACTIVE")) == "ACTIVE"]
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
        if mode == "PROPORTIONAL" and total_base > 0:
            share = round((B / scale_all) * (base_sal / total_base))
        elif mode == "STAFF_ONLY":
            share = 0 if owner else round(B / staff_headcount)
        else:
            share = round(B / headcount)

        if owner:
            owner_bonus_sum += share

        monthly_taxable = max(0, base_sal - meal)
        skip_ins = is_sole and owner

        nps_before = clamp_val(monthly_taxable, ins["nps_min"], ins["nps_max"])
        nps_after = clamp_val(monthly_taxable + (share / 12.0), ins["nps_min"], ins["nps_max"])
        nps_delta = 0 if skip_ins else floor10(12 * max(0.0, nps_after - nps_before) * ins["nps_er"])

        annual_max_nhis = ins["nhis_max"] * 12.0
        eligible_nhis_share = max(0.0, min(float(share), annual_max_nhis - monthly_taxable * 12.0))
        nhis_base_delta = 0 if skip_ins else floor10(eligible_nhis_share * ins["nhis_er"])
        ltc_delta = 0 if skip_ins else floor10(nhis_base_delta * ins["ltc_rate"])
        nhis_delta = nhis_base_delta + ltc_delta

        ei_iaci = 0 if owner else (floor10(share * ins["ei_er"]) + floor10(share * ins["iaci_er"]))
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

    ins_delta = floor10(weighted_ins_delta)
    deductible_bonus = max(0, B - owner_bonus_sum) if is_sole else B
    p_before = max(0, int(profit_before or 0))
    p_after = max(0, p_before - deductible_bonus - ins_delta)

    tax_before = calculate_income_or_corp_tax(p_before, entity_type=entity_type, is_sme=is_sme)["total"]
    tax_after = calculate_income_or_corp_tax(p_after, entity_type=entity_type, is_sme=is_sme)["total"]
    tax_saving = max(0, tax_before - tax_after)
    net_cash_out = B + ins_delta - tax_saving

    return {
        "bonusTotal": B,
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
