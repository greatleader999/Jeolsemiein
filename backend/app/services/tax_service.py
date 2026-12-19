"""100% deterministic Korean tax, VAT, tax-adjustment cap, and financial statement engine."""

from __future__ import annotations

import math
from datetime import date
from typing import Any

# 2023~2025 사업연도
CORP_BRACKETS_2023 = [
    (0, 200_000_000, 0.09, 0),
    (200_000_000, 20_000_000_000, 0.19, 20_000_000),
    (20_000_000_000, 300_000_000_000, 0.21, 420_000_000),
    (300_000_000_000, 999_999_999_999_999, 0.24, 9_420_000_000),
]
# 2026.1.1 이후 개시 사업연도 (법인세법 제55조, 2025.12 개정: 구간별 1%p 인상)
CORP_BRACKETS_2026 = [
    (0, 200_000_000, 0.10, 0),
    (200_000_000, 20_000_000_000, 0.20, 20_000_000),
    (20_000_000_000, 300_000_000_000, 0.22, 420_000_000),
    (300_000_000_000, 999_999_999_999_999, 0.25, 9_420_000_000),
]
CORP_BRACKETS = CORP_BRACKETS_2026


def corp_brackets_for(tax_year: int | None = None, rate_rows: list[dict[str, Any]] | None = None) -> list[tuple[int, int, float, int]]:
    """법인세 구간. 세율·4대보험 화면에서 승인한 CORP_1~4 세율(사업연도 1월 1일 시행분)이 있으면 그 세율을 쓴다."""
    y = int(tax_year or date.today().year)
    base = CORP_BRACKETS_2026 if y >= 2026 else CORP_BRACKETS_2023
    if not rate_rows:
        return base
    day = f"{y:04d}-01-01"
    rates: list[float] = []
    for i, (_lo, _hi, default_rate, _ded) in enumerate(base, start=1):
        cands = [
            r
            for r in rate_rows
            if str(r.get("rule_key") or r.get("key") or "") == f"CORP_{i}"
            and str(r.get("effective_from") or r.get("effFrom") or "0000-00-00") <= day <= str(r.get("effective_to") or r.get("effTo") or "9999-12-31")
        ]
        cands.sort(key=lambda r: str(r.get("effective_from") or r.get("effFrom") or ""), reverse=True)
        v = float(cands[0].get("rate_value") or cands[0].get("rateValue") or 0) if cands else 0.0
        rates.append(v if 0 < v < 1 else default_rate)
    out: list[tuple[int, int, float, int]] = []
    ded = 0.0
    prev_rate = 0.0
    for (lo, hi, _r, _d), rate in zip(base, rates):
        # 누진공제액 = 앞 구간 공제액 + 구간 하한 x (이번 세율 - 앞 세율)
        ded = ded + lo * (rate - prev_rate)
        out.append((lo, hi, rate, int(round(ded))))
        prev_rate = rate
    return out

INC_BRACKETS = [
    (0, 14_000_000, 0.06, 0),
    (14_000_000, 50_000_000, 0.15, 1_260_000),
    (50_000_000, 88_000_000, 0.24, 5_760_000),
    (88_000_000, 150_000_000, 0.35, 15_440_000),
    (150_000_000, 300_000_000, 0.38, 19_940_000),
    (300_000_000, 500_000_000, 0.40, 25_940_000),
    (500_000_000, 1_000_000_000, 0.42, 35_940_000),
    (1_000_000_000, 999_999_999_999_999, 0.45, 65_940_000),
]


def floor10(val: float | int) -> int:
    return int(math.floor(float(val or 0) / 10.0) * 10)


def is_individual_entity(entity_type: str | None) -> bool:
    return str(entity_type or "CORP").upper() in {"SOLE", "INDIVIDUAL"}


def calculate_income_or_corp_tax(
    taxable_base: float | int,
    entity_type: str = "CORP",
    is_sme: bool = True,
    general_credits: float | int = 0,
    exempt_credits: float | int = 0,
    tax_year: int | None = None,
    rate_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    is_indiv = is_individual_entity(entity_type)
    tax_label = "종합소득세" if is_indiv else "법인세"
    base = max(0, int(round(taxable_base or 0)))

    if base <= 0:
        return {
            "taxLabel": tax_label,
            "taxableBase": 0,
            "calculatedNational": 0,
            "minTaxFloor": 0,
            "national": 0,
            "local": 0,
            "total": 0,
        }

    brackets = INC_BRACKETS if is_indiv else corp_brackets_for(tax_year, rate_rows)
    rate, deduction = brackets[-1][2], brackets[-1][3]
    for b_min, b_max, b_rate, b_ded in brackets:
        if (b_min < base <= b_max) or (b_min == 0 and base <= b_max):
            rate, deduction = b_rate, b_ded
            break

    calculated_national = floor10(max(0.0, base * rate - deduction))
    # 최저한세 (조세특례제한법 제132조): 중소기업 7%, 일반법인 100억 이하 10%·1,000억 이하 12%·초과 17%
    if is_indiv:
        min_tax_floor = 0
    elif is_sme:
        min_tax_floor = floor10(base * 0.07)
    else:
        min_tax_floor = floor10(min(base, 10_000_000_000) * 0.10 + min(max(0, base - 10_000_000_000), 90_000_000_000) * 0.12 + max(0, base - 100_000_000_000) * 0.17)

    after_general = calculated_national
    gen_cred = max(0, int(round(general_credits or 0)))
    if gen_cred > 0:
        if not is_indiv:
            allowed = max(0, calculated_national - min_tax_floor)
            after_general = calculated_national - min(gen_cred, allowed)
        else:
            after_general = max(0, calculated_national - gen_cred)

    ex_cred = min(max(0, int(round(exempt_credits or 0))), after_general)
    final_national = max(0, after_general - ex_cred)
    # 법인지방소득세는 과세표준에 지방세율(국세 세율의 1/10)을 따로 적용하므로 국세 세액공제로 줄지 않는다.
    # 개인지방소득세는 국세 결정세액의 10%로 본다.
    local_tax = floor10(final_national * 0.1) if is_indiv else floor10(calculated_national * 0.1)
    return {
        "taxLabel": tax_label,
        "taxableBase": base,
        "appliedRate": rate,
        "appliedDeduction": deduction,
        "calculatedNational": calculated_national,
        "minTaxFloor": min_tax_floor,
        "national": final_national,
        "local": local_tax,
        "total": final_national + local_tax,
    }


def calc_entertainment_limit(annual_rev: float | int, is_sme: bool = True, months_count: int = 12) -> dict[str, int]:
    rev = max(0, int(round(annual_rev or 0)))
    base = 36_000_000 if is_sme else 12_000_000
    if rev <= 10_000_000_000:
        rev_add = rev * 0.003
    elif rev <= 50_000_000_000:
        rev_add = 30_000_000 + (rev - 10_000_000_000) * 0.002
    else:
        rev_add = 110_000_000 + (rev - 50_000_000_000) * 0.0003
    annual_limit = int(round(base + rev_add))
    period_limit = int(round(annual_limit * (max(1, months_count) / 12.0)))
    return {"annualLimit": annual_limit, "periodLimit": period_limit, "base": base, "revAdd": int(round(rev_add))}


def calc_vehicle_limit(vehicle_count: int = 1, log_written: bool = False, months_count: int = 12) -> dict[str, Any]:
    count = max(0, int(vehicle_count or 0))
    per_car = 8_000_000 if log_written else 15_000_000
    annual_limit = count * per_car
    period_limit = int(round(annual_limit * (max(1, months_count) / 12.0)))
    return {"annualLimit": annual_limit, "periodLimit": period_limit, "perCar": per_car, "count": count}


def aggregate_period_ledger(
    tx_rows: list[dict[str, Any]],
    months: list[int] | None = None,
    year: str | None = None,
) -> dict[str, Any]:
    target_months = set(months) if months else set(range(12))
    period_rows = []
    for r in tx_rows:
        date_str = str(r.get("date") or r.get("tx_date") or "")
        if year and date_str[:4] != str(year):
            continue
        try:
            m_idx = int(date_str[5:7]) - 1
        except Exception:
            continue
        if m_idx in target_months:
            period_rows.append(r)

    revenue = total_cost = cogs = labor = sales = rent = admin = 0
    vat_out = vat_in = non_deduct_vat = deduct_purchase_gross = card_sales_gross = 0

    for r in period_rows:
        t = str(r.get("type") or r.get("tx_type") or "")
        acct = str(r.get("acct") or r.get("account_code") or "")
        ev = str(r.get("evidence") or r.get("evidence_type") or "")
        sup = int(r.get("supply") if r.get("supply") is not None else (r.get("supply_amt") or 0))
        v = int(r.get("vat") if r.get("vat") is not None else (r.get("vat_amt") or 0))
        deduct = str(r.get("deduct") if r.get("deduct") is not None else (r.get("vat_deductible") or "Y")).upper()

        if t == "매출":
            revenue += sup
            vat_out += v
            if ev in {"법인카드", "법인카드(취소)", "현금영수증", "CORP_CARD", "CASH_RECEIPT"}:
                card_sales_gross += sup + v
        else:
            is_non_deduct = deduct == "N"
            cost_amt = sup + v if is_non_deduct else sup
            total_cost += cost_amt
            if not is_non_deduct:
                vat_in += v
                if ev in {
                    "전자세금계산서",
                    "수정세금계산서(취소)",
                    "법인카드",
                    "법인카드(취소)",
                    "현금영수증",
                    "TAX_INVOICE",
                    "CORP_CARD",
                    "CASH_RECEIPT",
                }:
                    deduct_purchase_gross += sup + v
            else:
                non_deduct_vat += v

            if t == "매입" or acct in {"외주용역비", "외주가공비"}:
                cogs += cost_amt
            elif "인건비" in acct or "복지" in acct:
                labor += cost_amt
            elif acct in {"판매비", "판촉비", "판촉비(광고선전비)", "접대비", "출장비", "출장비(여비교통비)"}:
                sales += cost_amt
            elif "차량" in acct or "장비" in acct:
                rent += cost_amt
            else:
                admin += cost_amt

    return {
        "monthsCount": len(target_months),
        "revenue": revenue,
        "totalCost": total_cost,
        "cogs": cogs,
        "sga": total_cost - cogs,
        "labor": labor,
        "admin": admin,
        "sales": sales,
        "rent": rent,
        "opProfit": revenue - total_cost,
        "vatOut": vat_out,
        "vatIn": vat_in,
        "nonDeductVat": non_deduct_vat,
        "deductiblePurchaseGross": deduct_purchase_gross,
        "cardSalesGross": card_sales_gross,
    }


def calculate_vat_estimate(stats: dict[str, Any], vat_type: str = "GENERAL", entity_type: str = "CORP") -> dict[str, Any]:
    months_count = max(1, int(stats.get("monthsCount") or 12))
    is_indiv = is_individual_entity(entity_type)

    if vat_type in {"EXEMPT", "면세사업자"}:
        return {"vatOut": stats["vatOut"], "vatIn": 0, "cardCredit": 0, "estVat": 0, "vatMode": "EXEMPT"}

    if vat_type in {"SIMPLIFIED", "간이과세자"}:
        annualized = (stats["revenue"] + stats["vatOut"]) * (12.0 / months_count)
        if annualized < 48_000_000:
            return {"vatOut": stats["vatOut"], "vatIn": 0, "cardCredit": 0, "estVat": 0, "vatMode": "SIMPLIFIED", "exempted": True}
        s_out = max(0, int(round((stats["revenue"] + stats["vatOut"]) * 0.30 * 0.1)))
        s_cred = int(round(max(0, stats.get("deductiblePurchaseGross", 0)) * 0.005))
        # 신용카드 등 발행세액공제는 간이과세자도 받는다 (화면 계산과 같은 기준)
        s_card = 0
        if stats.get("cardSalesGross", 0) > 0:
            s_card = min(int(round(10_000_000 * (months_count / 12.0))), int(round(stats["cardSalesGross"] * 0.013)))
        return {"vatOut": s_out, "vatIn": s_cred, "cardCredit": s_card, "estVat": floor10(max(0, s_out - s_cred - s_card)), "vatMode": "SIMPLIFIED", "exempted": False}

    card_credit = 0
    # 10억원 기준은 부가세를 뺀 공급가액이다
    annual_gross = stats["revenue"] * (12.0 / months_count)
    card_sales = max(0, stats.get("cardSalesGross", 0))
    if is_indiv and annual_gross <= 1_000_000_000 and card_sales > 0:
        card_credit = min(int(round(10_000_000 * (months_count / 12.0))), int(round(card_sales * 0.013)))

    # 매입세액이 더 크면 환급(음수). 카드 발행세액공제는 납부세액까지만 공제한다
    card_credit = min(card_credit, max(0, stats["vatOut"] - stats["vatIn"]))
    est_vat = stats["vatOut"] - stats["vatIn"] - card_credit
    return {"vatOut": stats["vatOut"], "vatIn": stats["vatIn"], "cardCredit": card_credit, "estVat": est_vat, "vatMode": "GENERAL"}
