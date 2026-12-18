from app.services.payroll_service import allocate_by_weights, calculate_monthly_payroll_settlement


def _emp(i, raw_type, base):
    return {"id": f"E{i}", "rawType": raw_type, "base": base, "meal": 200000, "status": "ACTIVE"}


EMPS = [
    _emp(1, "CORP_CEO", 4_000_000),
    _emp(2, "EXECUTIVE", 3_000_000),
    _emp(3, "REGULAR", 3_000_000),
    _emp(4, "REGULAR", 3_000_000),
]


def test_allocate_by_weights_keeps_exact_total():
    shares = allocate_by_weights(120_750_000, [4_000_000, 3_000_000, 3_000_000, 3_000_000])
    assert sum(shares) == 120_750_000
    assert shares == [37_153_846, 27_865_385, 27_865_385, 27_865_384]
    assert allocate_by_weights(100, [0, 1, 1, 1]) == [0, 34, 33, 33]
    assert allocate_by_weights(5, [0, 0]) == [0, 0]


def test_settlement_bonus_sum_equals_pool_for_every_mode():
    for mode in ("PROPORTIONAL", "EQUAL", "STAFF_ONLY"):
        for pool in (120_750_000, 5_200_000, 1, 7):
            res = calculate_monthly_payroll_settlement(EMPS, mode, pool, entity_type="CORP")
            assert res["grossBonus"] == pool, (mode, pool, res["grossBonus"])
            assert res["grossPay"] == 13_000_000 + pool


def test_settlement_includes_overtime_per_employee():
    base = calculate_monthly_payroll_settlement(EMPS, "PROPORTIONAL", 5_000_000, entity_type="CORP")
    with_ot = calculate_monthly_payroll_settlement(
        EMPS, "PROPORTIONAL", 5_000_000, entity_type="CORP", overtime_by_emp={"E3": 241_148, "E9": 999_999}
    )
    # 재직자에게만 반영하고, 급여 비용과 4대보험(국민연금 제외)이 함께 늘어난다
    assert with_ot["overtimePay"] == 241_148
    assert with_ot["deductibleGross"] == base["deductibleGross"] + 241_148
    assert with_ot["overtimeEmployerIns"] > 0
    assert with_ot["employerIns"] == base["employerIns"] + with_ot["overtimeEmployerIns"]
    assert with_ot["grossPay"] == base["grossPay"]
