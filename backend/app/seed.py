"""Idempotent initial database seeding for Jeolsemiein PostgreSQL DB."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import (
    CompanyConfig,
    ConfigTaxRate,
    ErpAsAsset,
    ErpAsPmSchedule,
    ErpAsTicket,
    ErpAttendanceLog,
    ErpAuditLog,
    ErpBomBaseline,
    ErpBomOccurrence,
    ErpBudget,
    ErpCalibrationGauge,
    ErpCapaAction,
    ErpCurrencyRate,
    ErpCustomerPriceList,
    ErpDocTemplate,
    ErpEcoChangeOrder,
    ErpExpenseClaim,
    ErpFixedAsset,
    ErpInvTxn,
    ErpItem,
    ErpLeaveRequest,
    ErpNcrReport,
    ErpPartner,
    ErpProject,
    ErpPurchaseOrder,
    ErpPurchaseOrderLine,
    ErpPurchaseRequest,
    ErpQcInspection,
    ErpQcSpec,
    ErpRoutingStep,
    ErpSalesOrder,
    ErpSalesOrderLine,
    ErpSalesQuote,
    ErpStockLot,
    ErpSubcontractOrder,
    ErpVendorPriceList,
    ErpWarehouse,
    ErpWarehouseBin,
    ErpWorkCenter,
    ErpWorkflowCase,
    ErpWorkOrder,
    ErpMesReport,
    GrantMatched,
    MasterEmployee,
    TxLedger,
    User,
)
from app.services.auth_service import hash_password
from app.services.bom_service import compute_baseline_hash, derive_view_baseline, run_change_impact
from app.services.plm_bridge_service import get_or_create_binding
from app.services.workflow_service import seed_workflow_blueprints_and_samples

MONTHLY_SEED = [
    (1, 95, 82),
    (2, 102, 86),
    (3, 118, 96),
    (4, 110, 94),
    (5, 125, 103),
    (6, 132, 110),
    (7, 121, 105),
    (8, 116, 101),
    (9, 138, 115),
    (10, 142, 117),
    (11, 139, 116),
    (12, 142, 120),
]


def seed_initial_data(db: Session) -> None:
    if db.query(User).count() == 0:
        default_pw = hash_password("jeolsemiein2026!")
        db.add_all(
            [
                User(
                    email="admin@jeolsemiein.local",
                    name="김대표",
                    role="대표자",
                    kind="사내",
                    password_hash=default_pw,
                    avatar_color="#0F766E",
                    avatar_icon="",
                ),
                User(
                    email="acc.park@gmail.com",
                    name="박경리",
                    role="경리담당",
                    kind="개인 Gmail",
                    password_hash=default_pw,
                    avatar_color="#1E3A5F",
                    avatar_icon="briefcase",
                ),
                User(
                    email="tax.lee@gmail.com",
                    name="이세무",
                    role="외부 세무사",
                    kind="개인 Gmail",
                    password_hash=default_pw,
                    avatar_color="#1D4ED8",
                    avatar_icon="shield",
                ),
            ]
        )

    if db.query(CompanyConfig).count() == 0:
        defaults = [
            ("company_name", "(주)퍼펙트텍", "회사명"),
            ("company_logo", "", "회사 로고 Data URL"),
            ("biz_type", "CORP", "사업자 형태 (CORP | INDIVIDUAL)"),
            ("vat_type", "GENERAL", "부가세 과세유형 (GENERAL | SIMPLIFIED | EXEMPT)"),
            ("is_sme", "true", "중소기업 여부"),
            ("target_op_margin_pct", "15.0", "목표 영업이익률(%)"),
            ("vehicle_count", "2", "업무용 승용차 대수"),
            ("vehicle_log_written", "false", "운행기록부 작성 여부"),
            ("business_code", "722000 (소프트웨어 개발)", "업종 코드"),
            ("certifications", "중소기업, 벤처기업, 기업부설연구소", "보유 기업 인증"),
            ("admin_email", "admin@jeolsemiein.local", "주간 브리핑·승인 알림 이메일"),
        ]
        for k, v, desc in defaults:
            db.add(CompanyConfig(key=k, value=v, description=desc))

    if db.query(MasterEmployee).count() == 0:
        db.add_all(
            [
                MasterEmployee(emp_id="EMP001", name="김대표", email="admin@jeolsemiein.local", employment_type="법인 대표", raw_type="CORP_CEO", hire_date="2021-01-01", is_youth="N", dependents_count=3, children_8_20_count=1, base_salary=8_500_000, non_tax_meal=200_000),
                MasterEmployee(emp_id="EMP002", name="이팀장", email="lee.tl@jeolsemiein.local", employment_type="일반 근로", raw_type="REGULAR", hire_date="2022-03-01", is_youth="N", dependents_count=2, children_8_20_count=0, base_salary=6_200_000, non_tax_meal=200_000),
                MasterEmployee(emp_id="EMP003", name="박선임", email="park.sr@jeolsemiein.local", employment_type="일반 근로", raw_type="REGULAR", hire_date="2023-05-15", is_youth="Y", dependents_count=1, children_8_20_count=0, base_salary=4_500_000, non_tax_meal=200_000),
                MasterEmployee(emp_id="EMP004", name="최매니저", email="choi.mg@jeolsemiein.local", employment_type="일반 근로", raw_type="REGULAR", hire_date="2024-02-01", is_youth="Y", dependents_count=1, children_8_20_count=0, base_salary=3_800_000, non_tax_meal=200_000),
                MasterEmployee(emp_id="EMP005", name="정주임", email="jung.jr@jeolsemiein.local", employment_type="일반 근로", raw_type="REGULAR", hire_date="2025-01-10", is_youth="Y", dependents_count=1, children_8_20_count=0, base_salary=3_400_000, non_tax_meal=200_000),
                MasterEmployee(emp_id="EMP006", name="한계약", email="han.ct@jeolsemiein.local", employment_type="계약직", raw_type="CONTRACT", hire_date="2026-01-02", is_youth="N", dependents_count=1, children_8_20_count=0, base_salary=3_000_000, non_tax_meal=200_000),
            ]
        )

    if db.query(GrantMatched).count() == 0:
        db.add_all(
            [
                GrantMatched(grant_id="BIZ-2026-1042", source="기업마당", title="청년일자리 도약장려금 (AI·SW)", agency="고용노동부", deadline="2026-12-31", url="https://www.bizinfo.go.kr", fit_score=94, est_cash_benefit=14_400_000, tax_treatment="익금산입_지원금", min_tax_exempt="N", summary="청년 근로자 비율 45% 충족. 2명 정규직 유지 시 연간 지원.", apply_to_sim=True),
                GrantMatched(grant_id="KST-2026-0881", source="중기부", title="연구·인력개발비 세액공제 특례", agency="중소벤처기업부", deadline="2027-01-20", url="https://www.k-startup.go.kr", fit_score=89, est_cash_benefit=18_500_000, tax_treatment="세액공제", min_tax_exempt="Y", summary="기업부설연구소 전담인력 인건비의 25%를 법인세에서 직접 공제(최저한세 제외).", apply_to_sim=True),
                GrantMatched(grant_id="SBA-2026-312", source="서울시", title="서울시 AI 바우처 수요기업 지원", agency="서울경제진흥원", deadline="2027-02-15", url="https://www.sba.seoul.kr", fit_score=78, est_cash_benefit=20_000_000, tax_treatment="비용절감_바우처", min_tax_exempt="N", summary="서울 소재 벤처기업 클라우드·GPU 바우처 지원 (자부담 20%, 예정 지출 절감).", apply_to_sim=False),
            ]
        )

    if db.query(ConfigTaxRate).count() == 0:
        db.add_all(
            [
                ConfigTaxRate(rule_id="CORP_BRACKET_1", rule_key="CORP_1", category="법인세 (CORP_TAX)", effective_from="2023-01-01", effective_to="9999-12-31", rate_display="2억 이하 9% (지방세 포함 9.9%)", rate_value=0.09, legal_basis="법인세법 제55조", status="ACTIVE"),
                ConfigTaxRate(rule_id="CORP_BRACKET_2", rule_key="CORP_2", category="법인세 (CORP_TAX)", effective_from="2023-01-01", effective_to="9999-12-31", rate_display="2억~200억 19% (지방세 포함 20.9%)", rate_value=0.19, legal_basis="법인세법 제55조", status="ACTIVE"),
                ConfigTaxRate(rule_id="NPS_RATE_EMP", rule_key="NPS", category="국민연금 (NPS)", effective_from="2025-07-01", effective_to="2026-06-30", rate_display="4.5% (상한 617만)", rate_value=0.045, legal_basis="국민연금공단 고시", status="ACTIVE"),
                ConfigTaxRate(rule_id="NHIS_RATE_EMP", rule_key="NHIS", category="건강보험 (NHIS)", effective_from="2026-01-01", effective_to="9999-12-31", rate_display="3.545%", rate_value=0.03545, legal_basis="국민건강보험법 시행령", status="ACTIVE"),
                ConfigTaxRate(rule_id="EI_RATE_EMP", rule_key="EI", category="고용보험 (EI)", effective_from="2026-01-01", effective_to="9999-12-31", rate_display="0.9% (사업주 1.15%)", rate_value=0.009, legal_basis="고용보험법 시행령", status="ACTIVE"),
                ConfigTaxRate(rule_id="NPS_2026_07", rule_key="NPS", category="국민연금 (NPS)", effective_from="2026-07-01", effective_to="9999-12-31", old_display="6,170,000원 / 390,000원", rate_display="4.5% (상한 637만 / 하한 40만)", rate_value=0.045, legal_basis="국민연금법 시행령 고시 제2026-14호", check_status="자동 검산 통과 (상·하한 정합성 OK)", status="DRAFT", approved_by=""),
                ConfigTaxRate(rule_id="NHIS_2027_01", rule_key="NHIS", category="건강보험 (NHIS)", effective_from="2027-01-01", effective_to="9999-12-31", old_display="근로자 3.545% / 사업주 3.545%", rate_display="3.595% (사업주 3.595%)", rate_value=0.03595, legal_basis="국민건강보험법 시행령 개정안", check_status="자동 검산 통과 (변동률 +1.41% 정상)", status="DRAFT", approved_by=""),
            ]
        )

    if db.query(TxLedger).count() == 0:
        curated = [
            TxLedger(tx_id="TX261201-01", tx_date="2026-12-01", evidence_type="전자세금계산서", tx_type="매출", vendor="(주)한빛솔루션", description="AI 엔진 연간 라이선스", supply_amt=45_000_000, vat_amt=4_500_000, account_code="용역·상품매출", vat_deductible="Y", ai_confidence=0.99, confirmed="Y"),
            TxLedger(tx_id="TX261203-14", tx_date="2026-12-03", evidence_type="법인카드", tx_type="비용", vendor="스타벅스 강남역점", description="개발팀 야근 간식 지원", supply_amt=120_000, vat_amt=12_000, account_code="직원복지(복리후생비)", vat_deductible="Y", ai_confidence=0.94, confirmed="Y"),
            TxLedger(tx_id="TX261204-18", tx_date="2026-12-04", evidence_type="전자세금계산서", tx_type="비용", vendor="롯데렌터카", description="법인 업무용 차량 월 렌트료", supply_amt=890_000, vat_amt=89_000, account_code="차량 렌트(임차료)", vat_deductible="N", ai_confidence=0.96, confirmed="Y"),
            TxLedger(tx_id="TX261205-21", tx_date="2026-12-05", evidence_type="법인카드", tx_type="비용", vendor="SK에너지 서초주유소", description="업무용 승용차 주유", supply_amt=95_000, vat_amt=9_500, account_code="차량유지비", vat_deductible="N", ai_confidence=0.78, confirmed="N"),
            TxLedger(tx_id="TX261207-29", tx_date="2026-12-07", evidence_type="전자세금계산서", tx_type="비용", vendor="(주)한국렌탈", description="GPU 워크스테이션 3대 장비 렌트", supply_amt=1_800_000, vat_amt=180_000, account_code="장비 렌트(리스·임차료)", vat_deductible="Y", ai_confidence=0.95, confirmed="Y"),
            TxLedger(tx_id="TX261208-33", tx_date="2026-12-08", evidence_type="법인카드", tx_type="비용", vendor="청담한우", description="거래처 연말 미팅 식대", supply_amt=480_000, vat_amt=48_000, account_code="접대비", vat_deductible="N", ai_confidence=0.81, confirmed="N"),
            TxLedger(tx_id="TX261209-38", tx_date="2026-12-09", evidence_type="현금영수증", tx_type="비용", vendor="메타(Meta) 광고", description="신규 서비스 SNS 판촉 광고", supply_amt=1_500_000, vat_amt=150_000, account_code="판촉비(광고선전비)", vat_deductible="Y", ai_confidence=0.92, confirmed="Y"),
            TxLedger(tx_id="TX261210-42", tx_date="2026-12-10", evidence_type="전자세금계산서", tx_type="매입", vendor="AWS Korea", description="클라우드 서버 이용료", supply_amt=3_200_000, vat_amt=320_000, account_code="지급수수료", vat_deductible="Y", ai_confidence=0.97, confirmed="Y"),
            TxLedger(tx_id="TX261211-51", tx_date="2026-12-11", evidence_type="간이영수증·현금", tx_type="비용", vendor="코레일·택시(현금)", description="부산 고객사 출장 교통비", supply_amt=119_600, vat_amt=0, account_code="미분류", vat_deductible="N", ai_confidence=0.0, confirmed="N"),
        ]
        all_rows = list(curated)

        rev_vendors = [
            ("(주)넥스트클라우드", "엔터프라이즈 AI 세무 모듈 구독"),
            ("삼성SDS 파트너스", "ERP 연동 데이터 파이프라인 용역"),
            ("신한데이터시스템", "API 자동분개 라이선스 공급"),
            ("카카오엔터프라이즈", "클라우드 회계 정산 플랫폼 용역"),
        ]
        sub_vendors = [
            ("스마트비즈 SaaS", "월간 정기 구독 결제 집계"),
            ("온라인스토어 정산", "B2B 셀프세무 플랜 이용료"),
        ]
        buy_vendors = ["AWS Korea", "메가존클라우드", "(주)데이터코어", "KT Cloud"]

        for m_num, m_rev, m_cost in MONTHLY_SEED:
            mm = f"{m_num:02d}"
            ex_rev = sum(r.supply_amt for r in curated if r.tx_date[5:7] == mm and r.tx_type == "매출")
            ex_cost = sum(r.supply_amt for r in curated if r.tx_date[5:7] == mm and r.tx_type != "매출")

            rem_rev = max(0, m_rev * 1_000_000 - ex_rev)
            if rem_rev > 0:
                r1 = round(rem_rev * 0.45)
                r2 = round(rem_rev * 0.33)
                r3 = rem_rev - r1 - r2
                v1 = rev_vendors[(m_num - 1) % len(rev_vendors)]
                v2 = rev_vendors[m_num % len(rev_vendors)]
                v3 = sub_vendors[(m_num - 1) % len(sub_vendors)]
                all_rows.extend(
                    [
                        TxLedger(tx_id=f"TX26{mm}05-R1", tx_date=f"2026-{mm}-05", evidence_type="전자세금계산서", tx_type="매출", vendor=v1[0], description=f"{m_num}월 {v1[1]}", supply_amt=r1, vat_amt=round(r1 * 0.1), account_code="용역·상품매출", vat_deductible="Y", ai_confidence=0.99, confirmed="Y"),
                        TxLedger(tx_id=f"TX26{mm}18-R2", tx_date=f"2026-{mm}-18", evidence_type="전자세금계산서", tx_type="매출", vendor=v2[0], description=f"{m_num}월 {v2[1]}", supply_amt=r2, vat_amt=round(r2 * 0.1), account_code="용역·상품매출", vat_deductible="Y", ai_confidence=0.99, confirmed="Y"),
                        TxLedger(tx_id=f"TX26{mm}26-R3", tx_date=f"2026-{mm}-26", evidence_type=("현금영수증" if (m_num - 1) % 2 == 0 else "법인카드"), tx_type="매출", vendor=v3[0], description=f"{m_num}월 {v3[1]}", supply_amt=r3, vat_amt=round(r3 * 0.1), account_code="용역·상품매출", vat_deductible="Y", ai_confidence=0.98, confirmed="Y"),
                    ]
                )

            rem_cost = max(0, m_cost * 1_000_000 - ex_cost)
            if rem_cost > 0:
                c1 = round(rem_cost * 0.42)
                c2 = round(rem_cost * 0.32)
                c3 = round(rem_cost * 0.12)
                c4 = round(rem_cost * 0.08)
                c5 = rem_cost - c1 - c2 - c3 - c4
                b_vendor = buy_vendors[(m_num - 1) % len(buy_vendors)]
                is_equip = (m_num - 1) % 2 == 0
                all_rows.extend(
                    [
                        TxLedger(tx_id=f"TX26{mm}10-C1", tx_date=f"2026-{mm}-10", evidence_type="전자세금계산서", tx_type="매입", vendor=b_vendor, description=f"{m_num}월 인프라·외주 매입", supply_amt=c1, vat_amt=round(c1 * 0.1), account_code="원재료·상품매입", vat_deductible="Y", ai_confidence=0.98, confirmed="Y"),
                        TxLedger(tx_id=f"TX26{mm}25-C2", tx_date=f"2026-{mm}-25", evidence_type="계약서·기타", tx_type="비용", vendor="임직원 급여대장", description=f"{m_num}월 정규직·대표자 급여", supply_amt=c2, vat_amt=0, account_code="인건비", vat_deductible="N", ai_confidence=1.0, confirmed="Y"),
                        TxLedger(tx_id=f"TX26{mm}14-C3", tx_date=f"2026-{mm}-14", evidence_type="전자세금계산서", tx_type="비용", vendor="강남빌딩관리단", description=f"{m_num}월 사무실 임차·관리비", supply_amt=c3, vat_amt=round(c3 * 0.1), account_code="관리비", vat_deductible="Y", ai_confidence=0.96, confirmed="Y"),
                        TxLedger(tx_id=f"TX26{mm}20-C4", tx_date=f"2026-{mm}-20", evidence_type="법인카드", tx_type="비용", vendor="네이버·구글 광고", description=f"{m_num}월 퍼포먼스 마케팅 판촉", supply_amt=c4, vat_amt=round(c4 * 0.1), account_code="판촉비(광고선전비)", vat_deductible="Y", ai_confidence=0.93, confirmed="Y"),
                        TxLedger(tx_id=f"TX26{mm}22-C5", tx_date=f"2026-{mm}-22", evidence_type="전자세금계산서", tx_type="비용", vendor=("(주)한국렌탈" if is_equip else "롯데렌터카"), description=f"{m_num}월 {'서버·GPU 장비 렌트' if is_equip else '업무용 차량 렌트료'}", supply_amt=c5, vat_amt=round(c5 * 0.1), account_code=("장비 렌트(리스·임차료)" if is_equip else "차량 렌트(임차료)"), vat_deductible=("Y" if is_equip else "N"), ai_confidence=0.95, confirmed="Y"),
                    ]
                )

        db.add_all(all_rows)

    if db.query(ErpItem).count() == 0:
        db.add_all(
            [
                ErpItem(item_code="PRD-CTRL-01", name="차세대 스마트 제어기 본체", item_type="FINISHED", spec="24V DC / AI Edge MCU", uom="EA", standard_cost=285_000, currency="KRW", lead_time_days=5, safety_stock=25, techmentor_part_id="TM-PART-1001", rev_label="Rev.B"),
                ErpItem(item_code="ASM-PWR-02", name="고신뢰성 SMPS 전원모듈", item_type="SEMI", spec="480W / 450V 내압", uom="EA", standard_cost=94_000, currency="KRW", lead_time_days=7, safety_stock=40, techmentor_part_id="TM-PART-1002", rev_label="Rev.A"),
                ErpItem(item_code="RAW-MCU-03", name="산업용 ARM Cortex-M7 MCU", item_type="RAW", spec="LQFP-144 / 480MHz", uom="EA", standard_cost=18_500, currency="KRW", lead_time_days=21, safety_stock=200, techmentor_part_id="TM-PART-1003", rev_label="Rev.B"),
                ErpItem(item_code="RAW-HSG-04", name="아노다이징 알루미늄 하우징", item_type="RAW", spec="AL6061 CNC 가공", uom="EA", standard_cost=34_000, currency="KRW", lead_time_days=10, safety_stock=80, techmentor_part_id="TM-PART-1004", rev_label="Rev.A"),
                ErpItem(item_code="PKG-BOX-05", name="수출용 완충 포장 박스", item_type="CONSUMABLE", spec="이중골판지 + 대전방지폼", uom="EA", standard_cost=3_200, currency="KRW", lead_time_days=3, safety_stock=300, techmentor_part_id="", rev_label="Rev.A"),
                ErpItem(item_code="SVC-KIT-06", name="현장 AS 전원부 교체 키트", item_type="SERVICE", spec="SMPS+하네스+서멀패드", uom="SET", standard_cost=105_000, currency="KRW", lead_time_days=3, safety_stock=15, techmentor_part_id="TM-PART-2001", rev_label="Rev.A"),
            ]
        )

    if db.query(ErpPartner).count() == 0:
        db.add_all(
            [
                ErpPartner(partner_code="CUS-001", name="(주)한빛솔루션", biz_no="120-88-41209", partner_type="CUSTOMER", contact_name="정영업 팀장", contact_email="sales@hanbit.co.kr", contact_phone="02-555-1201", payment_terms="NET30", currency="KRW", credit_limit=100_000_000),
                ErpPartner(partner_code="CUS-002", name="K-Robotics GmbH", biz_no="EXPORT-EU-09", partner_type="CUSTOMER", contact_name="H. Weber", contact_email="procure@k-robotics.de", contact_phone="+49-89-2019", payment_terms="TT60", currency="EUR", credit_limit=250_000_000),
                ErpPartner(partner_code="SUP-001", name="(주)정밀반도체", biz_no="214-86-99104", partner_type="SUPPLIER", contact_name="오자재 과장", contact_email="order@jeongmil-semi.kr", contact_phone="031-701-8840", payment_terms="NET30", currency="KRW", credit_limit=0),
                ErpPartner(partner_code="SUP-002", name="서울정공 CNC", biz_no="134-81-55210", partner_type="BOTH", contact_name="박가공 대표", contact_email="cnc@seoulmech.kr", contact_phone="032-672-4410", payment_terms="NET45", currency="KRW", credit_limit=50_000_000),
            ]
        )

    if db.query(ErpCurrencyRate).count() == 0:
        db.add_all(
            [
                ErpCurrencyRate(currency="KRW", krw_rate=1.0, effective_date="2026-12-15"),
                ErpCurrencyRate(currency="USD", krw_rate=1380.0, effective_date="2026-12-15"),
                ErpCurrencyRate(currency="EUR", krw_rate=1495.0, effective_date="2026-12-15"),
                ErpCurrencyRate(currency="JPY", krw_rate=9.2, effective_date="2026-12-15"),
            ]
        )

    get_or_create_binding(db)
    db.flush()
    seed_workflow_blueprints_and_samples(db)
    seed_phase2_erp_data(db)
    seed_phase3_erp_data(db)
    seed_phase4_erp_data(db)
    seed_sprint34_erp_data(db)
    seed_sprint35_erp_data(db)
    apply_statutory_rate_corrections_2026(db)

    db.commit()


STATUTORY_RATES_2026 = [
    # (rule_id, rule_key, category, from, to, display, value, basis)
    ("NPS_2026_01", "NPS", "국민연금 (NPS)", "2026-01-01", "2026-06-30", "4.75% (상한 637만 / 하한 40만)", 0.0475,
     "국민연금법 제88조 (2026년 보험료율 9.5%) · 기준소득월액 2025.7~2026.6"),
    ("NPS_2026_07_STAT", "NPS", "국민연금 (NPS)", "2026-07-01", "9999-12-31", "4.75% (상한 659만 / 하한 41만)", 0.0475,
     "국민연금법 제88조 · 2026년 제1차 국민연금심의위원회 (기준소득월액 2026.7~2027.6)"),
    ("NHIS_2026_01", "NHIS", "건강보험 (NHIS)", "2026-01-01", "9999-12-31", "3.595% (사업주 3.595%)", 0.03595,
     "국민건강보험법 시행령 제44조 (2026년 보험료율 7.19%)"),
    ("LTC_2026_01", "LTC", "장기요양보험 (LTC)", "2026-01-01", "9999-12-31", "건강보험료의 13.14% (보수월액의 0.9448%)", 0.1314,
     "노인장기요양보험법 시행령 제4조 (2026년 0.9448%)"),
    ("CORP_2026_1", "CORP_1", "법인세", "2026-01-01", "9999-12-31", "2억 이하 10% (지방세 포함 11%)", 0.10,
     "법인세법 제55조 (2025.12 개정, 2026.1.1 이후 개시 사업연도)"),
    ("CORP_2026_2", "CORP_2", "법인세", "2026-01-01", "9999-12-31", "2억~200억 20% (지방세 포함 22%)", 0.20,
     "법인세법 제55조 (2025.12 개정, 2026.1.1 이후 개시 사업연도)"),
    ("CORP_2026_3", "CORP_3", "법인세", "2026-01-01", "9999-12-31", "200억~3,000억 22% (지방세 포함 24.2%)", 0.22,
     "법인세법 제55조 (2025.12 개정, 2026.1.1 이후 개시 사업연도)"),
    ("CORP_2026_4", "CORP_4", "법인세", "2026-01-01", "9999-12-31", "3,000억 초과 25% (지방세 포함 27.5%)", 0.25,
     "법인세법 제55조 (2025.12 개정, 2026.1.1 이후 개시 사업연도)"),
]


def apply_statutory_rate_corrections_2026(db: Session) -> None:
    """2026년 시행 법정 요율 보정. 이미 반영된 항목은 건너뛴다 (여러 번 실행해도 같은 결과)."""
    if db.query(ConfigTaxRate).filter(ConfigTaxRate.rule_id == "NPS_2026_01").first():
        return
    # 2025년까지의 요율 행은 2025-12-31에 시행을 마감한다 (이력은 남긴다)
    for rid, key in [("NPS_RATE_EMP", "NPS"), ("NHIS_RATE_EMP", "NHIS"), ("CORP_BRACKET_1", "CORP_1"), ("CORP_BRACKET_2", "CORP_2")]:
        old = db.query(ConfigTaxRate).filter(ConfigTaxRate.rule_id == rid, ConfigTaxRate.status == "ACTIVE").first()
        if old is None:
            continue
        if old.effective_from >= "2026-01-01":
            old.effective_from = "2025-01-01"
        if old.effective_to > "2025-12-31":
            old.effective_to = "2025-12-31"
    # 잘못된 값으로 올라가 있던 승인 대기안은 철회한다 (국민연금 4.5% 유지안, 2026년 건강보험 요율을 2027년으로 표기한 안)
    for rid in ("NPS_2026_07", "NHIS_2027_01"):
        d = db.query(ConfigTaxRate).filter(ConfigTaxRate.rule_id == rid, ConfigTaxRate.status == "DRAFT").first()
        if d is not None:
            d.status = "WITHDRAWN"
            d.check_status = "2026년 법정 요율 보정으로 대체되어 철회"
    now = datetime.now(timezone.utc).isoformat()
    for rid, key, cat, f, t, disp, val, basis in STATUTORY_RATES_2026:
        if db.query(ConfigTaxRate).filter(ConfigTaxRate.rule_id == rid).first():
            continue
        db.add(
            ConfigTaxRate(
                rule_id=rid,
                rule_key=key,
                category=cat,
                effective_from=f,
                effective_to=t,
                rate_display=disp,
                rate_value=val,
                legal_basis=basis,
                check_status="2026년 법정 요율 보정 (시스템)",
                status="ACTIVE",
                approved_by="system:statutory-2026",
                approved_at=now,
            )
        )
    db.flush()


def seed_phase2_erp_data(db: Session) -> None:
    """Seed warehouses, lots (with DDMRP alerts), Flexible BOM (EBOM/MBOM/SBOM), ECO, and PR/PO."""
    if db.query(ErpWarehouse).count() == 0:
        db.add_all(
            [
                ErpWarehouse(code="WH-RAW", name="원자재 창고", wh_type="RAW", location_code="1공장 A동"),
                ErpWarehouse(code="WH-SEMI", name="반제품 · 공정 창고", wh_type="SEMI", location_code="1공장 B동"),
                ErpWarehouse(code="WH-FG", name="완제품 창고", wh_type="FG", location_code="물류센터 1층"),
                ErpWarehouse(code="WH-QUAR", name="품질 격리 · 부적합 창고", wh_type="QUARANTINE", location_code="QC 검수실"),
                ErpWarehouse(code="WH-AS", name="AS 서비스 부품 창고", wh_type="AS", location_code="고객지원센터"),
            ]
        )
        db.flush()

    if db.query(ErpWarehouseBin).count() == 0:
        seed_bins = [
            ("WH-RAW", "A-01", "A", "01", "01"),
            ("WH-RAW", "A-02", "A", "01", "02"),
            ("WH-RAW", "R-03", "R", "03", "01"),
            ("WH-RAW", "R-04", "R", "04", "01"),
            ("WH-SEMI", "B-01", "B", "01", "01"),
            ("WH-SEMI", "SM-02", "S", "02", "01"),
            ("WH-FG", "F-01", "F", "01", "01"),
            ("WH-FG", "FG-01", "F", "01", "02"),
            ("WH-FG", "PK-01", "P", "01", "01"),
            ("WH-QUAR", "Q-01", "Q", "01", "01"),
            ("WH-AS", "AS-01", "S", "01", "01"),
        ]
        db.add_all(
            [
                ErpWarehouseBin(
                    id=str(uuid4()),
                    warehouse_code=wh,
                    bin_code=b,
                    zone=z,
                    aisle=a,
                    rack=r,
                    bin_barcode=f"BIN:{wh}:{b}",
                    capacity_qty=1000.0,
                    is_active=True,
                )
                for wh, b, z, a, r in seed_bins
            ]
        )
        db.flush()

    if db.query(ErpStockLot).count() == 0:
        lots = [
            ErpStockLot(id=str(uuid4()), item_code="PRD-CTRL-01", warehouse_code="WH-FG", location_bin="FG-01", lot_no="LOT-202612-FG01", qty_on_hand=32, qty_reserved=4, unit_cost=285_000, received_date="2026-12-05"),
            ErpStockLot(id=str(uuid4()), item_code="ASM-PWR-02", warehouse_code="WH-SEMI", location_bin="SM-02", lot_no="LOT-202612-SM02", qty_on_hand=48, qty_reserved=5, unit_cost=94_000, received_date="2026-12-04"),
            # Intentionally low (65 vs safety_stock 200) -> triggers DDMRP RED Alert
            ErpStockLot(id=str(uuid4()), item_code="RAW-MCU-03", warehouse_code="WH-RAW", location_bin="R-03", lot_no="LOT-202611-MCU1", qty_on_hand=65, qty_reserved=10, unit_cost=18_500, received_date="2026-11-28"),
            # Intentionally moderate (55 vs safety_stock 80) -> triggers DDMRP YELLOW Alert
            ErpStockLot(id=str(uuid4()), item_code="RAW-HSG-04", warehouse_code="WH-RAW", location_bin="R-04", lot_no="LOT-202612-HSG1", qty_on_hand=55, qty_reserved=0, unit_cost=34_000, received_date="2026-12-02"),
            ErpStockLot(id=str(uuid4()), item_code="PKG-BOX-05", warehouse_code="WH-FG", location_bin="PK-01", lot_no="LOT-202612-PKG1", qty_on_hand=420, qty_reserved=0, unit_cost=3_200, received_date="2026-12-01"),
            ErpStockLot(id=str(uuid4()), item_code="SVC-KIT-06", warehouse_code="WH-AS", location_bin="AS-01", lot_no="LOT-202612-SVC1", qty_on_hand=22, qty_reserved=0, unit_cost=105_000, received_date="2026-12-03"),
        ]
        db.add_all(lots)
        for idx, l in enumerate(lots, start=1):
            db.add(
                ErpInvTxn(
                    id=str(uuid4()),
                    txn_no=f"INV-SEED-{idx:03d}",
                    txn_date=l.received_date,
                    txn_type="RECEIPT",
                    item_code=l.item_code,
                    warehouse_code=l.warehouse_code,
                    lot_no=l.lot_no,
                    qty=l.qty_on_hand,
                    unit_cost=l.unit_cost,
                    total_cost=round(l.qty_on_hand * l.unit_cost, 2),
                    ref_doc_type="INITIAL",
                    ref_doc_id="SEED-2026",
                    note="초기 재고 이관",
                    created_by="system",
                )
            )
        db.flush()

    if db.query(ErpBomBaseline).count() == 0:
        b_a_id = str(uuid4())
        occ_a = [
            {"occurrenceKey": "A-PWR", "parentKey": None, "childItemCode": "ASM-PWR-02", "childItemName": "고신뢰성 SMPS 전원모듈", "positionNo": 10, "quantity": 1.0, "unit": "EA", "shareNumerator": 1, "shareDenominator": 1, "isViewOnly": False, "unitCostSnapshot": 94_000.0},
            {"occurrenceKey": "A-MCU", "parentKey": "A-PWR", "childItemCode": "RAW-MCU-03", "childItemName": "산업용 ARM Cortex-M7 MCU", "positionNo": 15, "quantity": 1.0, "unit": "EA", "shareNumerator": 1, "shareDenominator": 1, "isViewOnly": False, "unitCostSnapshot": 18_500.0},
            {"occurrenceKey": "A-HSG", "parentKey": None, "childItemCode": "RAW-HSG-04", "childItemName": "아노다이징 알루미늄 하우징", "positionNo": 20, "quantity": 1.0, "unit": "EA", "shareNumerator": 1, "shareDenominator": 1, "isViewOnly": False, "unitCostSnapshot": 34_000.0},
        ]
        b_a = ErpBomBaseline(
            id=b_a_id,
            product_item_code="PRD-CTRL-01",
            product_name="차세대 스마트 제어기 본체",
            view_kind="EBOM",
            variant_key="STANDARD",
            baseline_label="Rev.A",
            source_hash=compute_baseline_hash(occ_a),
            state="SUPERSEDED",
            effectivity_type="SERIAL",
            effective_from="2026-01-01",
            serial_from_no=1,
            serial_to_no=1000,
            effectivity_lots_json=["LOT-202601"],
            techmentor_baseline_id="TM-BL-PRD-CTRL-01-A",
            version=1,
        )
        db.add(b_a)
        for o in occ_a:
            db.add(ErpBomOccurrence(id=str(uuid4()), baseline_id=b_a_id, **{("child_item_code" if k == "childItemCode" else "child_item_name" if k == "childItemName" else "occurrence_key" if k == "occurrenceKey" else "parent_key" if k == "parentKey" else "position_no" if k == "positionNo" else "share_numerator" if k == "shareNumerator" else "share_denominator" if k == "shareDenominator" else "is_view_only" if k == "isViewOnly" else "unit_cost_snapshot" if k == "unitCostSnapshot" else k): v for k, v in o.items()}))

        b_b_id = str(uuid4())
        occ_b = [
            {"occurrenceKey": "B-PWR", "parentKey": None, "childItemCode": "ASM-PWR-02", "childItemName": "고신뢰성 SMPS 전원모듈", "positionNo": 10, "quantity": 1.0, "unit": "EA", "shareNumerator": 1, "shareDenominator": 1, "isViewOnly": False, "unitCostSnapshot": 94_000.0},
            {"occurrenceKey": "B-MCU", "parentKey": "B-PWR", "childItemCode": "RAW-MCU-03", "childItemName": "산업용 ARM Cortex-M7 MCU", "positionNo": 15, "quantity": 2.0, "unit": "EA", "shareNumerator": 1, "shareDenominator": 1, "isViewOnly": False, "unitCostSnapshot": 18_500.0},
            {"occurrenceKey": "B-HSG", "parentKey": None, "childItemCode": "RAW-HSG-04", "childItemName": "아노다이징 알루미늄 하우징", "positionNo": 20, "quantity": 1.0, "unit": "EA", "shareNumerator": 1, "shareDenominator": 1, "isViewOnly": False, "unitCostSnapshot": 34_000.0},
        ]
        b_b = ErpBomBaseline(
            id=b_b_id,
            product_item_code="PRD-CTRL-01",
            product_name="차세대 스마트 제어기 본체",
            view_kind="EBOM",
            variant_key="STANDARD",
            baseline_label="Rev.B",
            source_hash=compute_baseline_hash(occ_b),
            state="RELEASED",
            effectivity_type="SERIAL",
            effective_from="2026-12-01",
            serial_from_no=1001,
            serial_to_no=9999,
            effectivity_lots_json=["LOT-202612"],
            techmentor_baseline_id="TM-BL-PRD-CTRL-01-B",
            version=2,
        )
        db.add(b_b)
        for o in occ_b:
            db.add(ErpBomOccurrence(id=str(uuid4()), baseline_id=b_b_id, **{("child_item_code" if k == "childItemCode" else "child_item_name" if k == "childItemName" else "occurrence_key" if k == "occurrenceKey" else "parent_key" if k == "parentKey" else "position_no" if k == "positionNo" else "share_numerator" if k == "shareNumerator" else "share_denominator" if k == "shareDenominator" else "is_view_only" if k == "isViewOnly" else "unit_cost_snapshot" if k == "unitCostSnapshot" else k): v for k, v in o.items()}))
        db.flush()

        # Derive MBOM and SBOM views preserving E-BOM immutability
        derive_view_baseline(
            db,
            source_baseline_id=b_b_id,
            view_kind="MBOM",
            variant_key="LINE-A",
            baseline_label="Rev.B-MBOM",
            view_only_items=[{"childItemCode": "PKG-BOX-05", "quantity": 1.0, "viewOnlyReason": "수출용 완충 포장 박스(제조 전용)"}],
        )
        derive_view_baseline(
            db,
            source_baseline_id=b_b_id,
            view_kind="SBOM",
            variant_key="FIELD-SVC",
            baseline_label="Rev.B-SBOM",
            view_only_items=[{"childItemCode": "SVC-KIT-06", "quantity": 1.0, "viewOnlyReason": "현장 AS 전원부 교체 키트"}],
        )

        # Link ECO-2026-041 to Phase 1 TechMentor sample workflow case if present
        wf_case = db.query(ErpWorkflowCase).filter(ErpWorkflowCase.external_case_id == "TM-ECO-2026-041").first()
        impact = run_change_impact(db, target_item_code="RAW-MCU-03", from_baseline_id=b_a_id, to_baseline_id=b_b_id)
        db.add(
            ErpEcoChangeOrder(
                id=str(uuid4()),
                eco_no="ECO-2026-041",
                change_kind="ECO",
                title="차세대 제어기 듀얼 MCU 보드 변경 (Rev.A -> Rev.B)",
                reason="이중화 연산 안정성 확보를 위한 SMPS 보드 내 MCU 1->2EA 증설 및 TechMentor BOM 연계",
                target_item_code="RAW-MCU-03",
                from_baseline_id=b_a_id,
                to_baseline_id=b_b_id,
                disposition="USE_UP",
                effectivity_mode="SERIAL",
                effectivity_value="SN-1001~9999",
                est_cost_delta_krw=float(impact["estCostDeltaKrw"]),
                impact_rows_json=impact["rows"],
                workflow_case_id=wf_case.id if wf_case else "",
                techmentor_package_id="TM-ECO-2026-041",
                state="IN_REVIEW",
                created_by="admin@jeolsemiein.local",
            )
        )
        db.flush()

    if db.query(ErpPurchaseRequest).count() == 0:
        db.add(
            ErpPurchaseRequest(
                id=str(uuid4()),
                pr_no="PR-2026-001",
                item_code="RAW-MCU-03",
                item_name="산업용 ARM Cortex-M7 MCU",
                qty=250.0,
                required_date="2026-12-22",
                reason="DDMRP 안전재고(200EA) 미달 긴급 보충",
                source_ref="SAFETY_STOCK",
                state="OPEN",
                created_by="system",
            )
        )
        db.flush()

    if db.query(ErpPurchaseOrder).count() == 0:
        po1_id = str(uuid4())
        db.add(
            ErpPurchaseOrder(
                id=po1_id,
                po_no="PO-2026-001",
                partner_code="SUP-001",
                partner_name="(주)정밀반도체",
                order_date="2026-12-08",
                expected_date="2026-12-14",
                currency="KRW",
                exchange_rate=1.0,
                total_supply=2_775_000,
                total_vat=277_500,
                state="RECEIVED",
                note="12월 2차 MCU 발주 (입고 완료, 3-Way 매칭 대기)",
                created_by="admin@jeolsemiein.local",
            )
        )
        db.add(
            ErpPurchaseOrderLine(
                id=str(uuid4()),
                po_id=po1_id,
                item_code="RAW-MCU-03",
                item_name="산업용 ARM Cortex-M7 MCU",
                qty_ordered=150.0,
                qty_received=150.0,
                uom="EA",
                unit_price=18_500,
                supply_amt=2_775_000,
                vat_amt=277_500,
                match_state="PENDING",
            )
        )
        po2_id = str(uuid4())
        db.add(
            ErpPurchaseOrder(
                id=po2_id,
                po_no="PO-2026-002",
                partner_code="SUP-002",
                partner_name="서울정공 CNC",
                order_date="2026-12-10",
                expected_date="2026-12-20",
                currency="KRW",
                exchange_rate=1.0,
                total_supply=3_400_000,
                total_vat=340_000,
                state="ISSUED",
                note="알루미늄 하우징 외주 가공 발주 (입고 예정)",
                created_by="admin@jeolsemiein.local",
            )
        )
        db.add(
            ErpPurchaseOrderLine(
                id=str(uuid4()),
                po_id=po2_id,
                item_code="RAW-HSG-04",
                item_name="아노다이징 알루미늄 하우징",
                qty_ordered=100.0,
                qty_received=0.0,
                uom="EA",
                unit_price=34_000,
                supply_amt=3_400_000,
                vat_amt=340_000,
                match_state="PENDING",
            )
        )
        db.flush()


def seed_phase3_erp_data(db: Session) -> None:
    """Seed Work Centers, Routing Steps, Sales Quotes/Orders, and Sample Work Order (no TxLedger changes)."""
    if db.query(ErpWorkCenter).count() == 0:
        db.add_all(
            [
                ErpWorkCenter(code="WC-SMT", name="SMT 고속 실장 라인", dept="생산", hourly_rate_krw=55_000, daily_capacity_hrs=8.0),
                ErpWorkCenter(code="WC-ASM", name="최종 조립 라인", dept="생산", hourly_rate_krw=42_000, daily_capacity_hrs=8.0),
                ErpWorkCenter(code="WC-TST", name="에이징 · 기능검사 스테이션", dept="품질", hourly_rate_krw=48_000, daily_capacity_hrs=8.0),
                ErpWorkCenter(code="WC-PKG", name="완제품 포장 · 라벨링", dept="물류", hourly_rate_krw=35_000, daily_capacity_hrs=8.0),
            ]
        )
        db.flush()

    if db.query(ErpRoutingStep).count() == 0:
        db.add_all(
            [
                ErpRoutingStep(id=str(uuid4()), product_item_code="PRD-CTRL-01", step_no=10, op_name="PCB SMT 실장", work_center_code="WC-SMT", setup_mins=20, run_mins_per_unit=10),
                ErpRoutingStep(id=str(uuid4()), product_item_code="PRD-CTRL-01", step_no=20, op_name="하우징 · 전원모듈 조립", work_center_code="WC-ASM", setup_mins=15, run_mins_per_unit=15),
                ErpRoutingStep(id=str(uuid4()), product_item_code="PRD-CTRL-01", step_no=30, op_name="펌웨어 주입 · 기능검사", work_center_code="WC-TST", setup_mins=10, run_mins_per_unit=12),
                ErpRoutingStep(id=str(uuid4()), product_item_code="PRD-CTRL-01", step_no=40, op_name="수출 포장 · 시리얼 라벨", work_center_code="WC-PKG", setup_mins=5, run_mins_per_unit=5),
            ]
        )
        db.flush()

    if db.query(ErpSalesQuote).count() == 0:
        db.add(
            ErpSalesQuote(
                id=str(uuid4()),
                quote_no="QT-2026-001",
                partner_code="CUS-001",
                partner_name="(주)한빛솔루션",
                quote_date="2026-12-09",
                valid_until="2026-12-31",
                currency="KRW",
                exchange_rate=1.0,
                total_supply=19_200_000,
                total_vat=1_920_000,
                est_cost_krw=2_968_000,
                margin_pct=84.5,
                lines_json=[
                    {
                        "itemCode": "PRD-CTRL-01",
                        "itemName": "차세대 스마트 제어기 본체",
                        "qty": 40,
                        "uom": "EA",
                        "unitPrice": 480_000,
                        "supplyAmt": 19_200_000,
                        "vatAmt": 1_920_000,
                        "stdUnitCost": 74_200,
                    }
                ],
                state="OPEN",
                note="2027년 1분기 물량 선견적 (수주 전환 대기)",
                created_by="admin@jeolsemiein.local",
            )
        )
        db.flush()

    so2_id = ""
    if db.query(ErpSalesOrder).count() == 0:
        so1_id = str(uuid4())
        db.add(
            ErpSalesOrder(
                id=so1_id,
                so_no="SO-2026-001",
                partner_code="CUS-001",
                partner_name="(주)한빛솔루션",
                order_date="2026-12-05",
                due_date="2026-12-14",
                currency="KRW",
                exchange_rate=1.0,
                total_supply=9_600_000,
                total_vat=960_000,
                total_krw=10_560_000,
                paid_krw=0,
                state="SHIPPED",
                note="1차 납품 출하 완료 (세금계산서 매출확정 대기)",
                created_by="admin@jeolsemiein.local",
            )
        )
        db.add(
            ErpSalesOrderLine(
                id=str(uuid4()),
                so_id=so1_id,
                item_code="PRD-CTRL-01",
                item_name="차세대 스마트 제어기 본체",
                qty_ordered=20.0,
                qty_shipped=20.0,
                uom="EA",
                unit_price=480_000,
                supply_amt=9_600_000,
                vat_amt=960_000,
                std_unit_cost=74_200,
            )
        )

        so2_id = str(uuid4())
        db.add(
            ErpSalesOrder(
                id=so2_id,
                so_no="SO-2026-002",
                partner_code="CUS-002",
                partner_name="K-Robotics GmbH",
                order_date="2026-12-11",
                due_date="2026-12-28",
                currency="EUR",
                exchange_rate=1495.0,
                total_supply=18_000,
                total_vat=0,
                total_krw=26_910_000,
                paid_krw=0,
                state="CONFIRMED",
                note="독일 수출 물량 50대 (MRP 생산 연계 대상)",
                created_by="admin@jeolsemiein.local",
            )
        )
        db.add(
            ErpSalesOrderLine(
                id=str(uuid4()),
                so_id=so2_id,
                item_code="PRD-CTRL-01",
                item_name="차세대 스마트 제어기 본체",
                qty_ordered=50.0,
                qty_shipped=0.0,
                uom="EA",
                unit_price=360.0,
                supply_amt=18_000,
                vat_amt=0,
                std_unit_cost=74_200,
            )
        )
        db.flush()

    if db.query(ErpWorkOrder).count() == 0:
        mbom = (
            db.query(ErpBomBaseline)
            .filter(ErpBomBaseline.product_item_code == "PRD-CTRL-01", ErpBomBaseline.view_kind == "MBOM")
            .first()
        )
        wo_id = str(uuid4())
        db.add(
            ErpWorkOrder(
                id=wo_id,
                wo_no="WO-2026-001",
                so_id=so2_id,
                so_no="SO-2026-002" if so2_id else "",
                product_item_code="PRD-CTRL-01",
                product_name="차세대 스마트 제어기 본체",
                bom_baseline_id=mbom.id if mbom else "",
                qty_planned=25.0,
                qty_good=0.0,
                qty_scrap=0.0,
                start_date="2026-12-12",
                due_date="2026-12-24",
                state="RELEASED",
                materials_issued=False,
                std_material_cost=25 * 74_200,
                actual_material_cost=0.0,
                std_labor_cost=820_000,
                actual_labor_cost=137_500,
                actual_hours=2.5,
                lot_no="LOT-WO-2026-001",
                note="독일 수출 1차 생산분 (자재 불출 대기)",
                created_by="admin@jeolsemiein.local",
            )
        )
        db.add(
            ErpMesReport(
                id=str(uuid4()),
                wo_id=wo_id,
                wo_no="WO-2026-001",
                step_no=10,
                op_name="PCB SMT 실장",
                work_center_code="WC-SMT",
                report_date="2026-12-13",
                qty_good=10.0,
                qty_scrap=0.0,
                run_hours=2.5,
                operator_name="김생산",
            )
        )
        db.flush()


def seed_phase4_erp_data(db: Session) -> None:
    """Seed QM Calibration/Inspections/NCR/CAPA and AS Serial Assets/RMA Tickets (no TxLedger changes)."""
    if db.query(ErpCalibrationGauge).count() == 0:
        db.add_all(
            [
                ErpCalibrationGauge(id=str(uuid4()), gauge_code="CAL-OSC-01", name="디지털 오실로스코프 (500MHz)", location="QC 1검사실", cycle_months=12, last_calibrated_date="2026-06-30", next_due_date="2027-06-30", cert_no="KOLAS-2026-8812"),
                ErpCalibrationGauge(id=str(uuid4()), gauge_code="CAL-DMM-02", name="6.5-Digit 고정밀 멀티미터", location="SMT 검사대", cycle_months=12, last_calibrated_date="2025-12-25", next_due_date="2026-12-25", cert_no="KOLAS-2025-4410"),
                ErpCalibrationGauge(id=str(uuid4()), gauge_code="CAL-THM-03", name="항온항습 신뢰성 챔버", location="신뢰성 시험실", cycle_months=12, last_calibrated_date="2025-11-30", next_due_date="2026-11-30", cert_no="KOLAS-2025-3901"),
            ]
        )
        db.flush()

    ncr_id = ""
    if db.query(ErpNcrReport).count() == 0:
        ncr_id = str(uuid4())
        db.add(
            ErpNcrReport(
                id=ncr_id,
                ncr_no="NCR-2026-001",
                source_type="OQC",
                source_ref="OQC-2026-001",
                item_code="PRD-CTRL-01",
                item_name="차세대 스마트 제어기 본체",
                lot_no="LOT-202612-FG01",
                defect_qty=1.0,
                severity="MAJOR",
                defect_desc="출하 에이징 검사 중 SMPS 24V 리플 전압 허용치(120mV) 미세 초과",
                disposition="PENDING",
                state="OPEN",
                created_by="admin@jeolsemiein.local",
            )
        )
        db.flush()

    if db.query(ErpQcInspection).count() == 0:
        db.add_all(
            [
                ErpQcInspection(id=str(uuid4()), insp_no="IQC-2026-001", insp_type="IQC", insp_date="2026-12-10", item_code="RAW-MCU-03", item_name="산업용 ARM Cortex-M7 MCU", lot_no="LOT-202611-MCU1", ref_doc_type="PO", ref_doc_id="PO-2026-001", sample_qty=15, defect_qty=0, result="PASS", inspector_name="박품질", notes="외관·전기적 특성 적합"),
                ErpQcInspection(id=str(uuid4()), insp_no="IPQC-2026-001", insp_type="IPQC", insp_date="2026-12-13", item_code="PRD-CTRL-01", item_name="차세대 스마트 제어기 본체", lot_no="LOT-WO-2026-001", ref_doc_type="WO", ref_doc_id="WO-2026-001", sample_qty=5, defect_qty=0, result="PASS", inspector_name="박품질", notes="SMT 실장 솔더링 상태 양호"),
                ErpQcInspection(id=str(uuid4()), insp_no="OQC-2026-001", insp_type="OQC", insp_date="2026-12-14", item_code="PRD-CTRL-01", item_name="차세대 스마트 제어기 본체", lot_no="LOT-202612-FG01", ref_doc_type="SO", ref_doc_id="SO-2026-001", sample_qty=10, defect_qty=1, result="FAIL", inspector_name="박품질", notes="리플 노이즈 1대 검출 -> NCR-2026-001 발행", ncr_id=ncr_id),
            ]
        )
        db.flush()

    if db.query(ErpCapaAction).count() == 0:
        capa_id = str(uuid4())
        db.add(
            ErpCapaAction(
                id=capa_id,
                capa_no="CAPA-2026-001",
                ncr_id=ncr_id,
                ncr_no="NCR-2026-001",
                title="[NCR-2026-001] SMPS 출력 리플 저감 커패시터 스펙 개선",
                containment_d3="동일 로트 출하 대기품 10대 전수 리플 재측정 완료",
                root_cause_d4="저온 구간 ESR 상승으로 출력 커패시터 감쇠 특성 저하",
                corrective_d5="Low-ESR 폴리머 커패시터로 대체 및 ECO-2026-041 연계 검토",
                owner_name="박품질",
                due_date="2026-12-28",
                state="IN_PROGRESS",
            )
        )
        if ncr_id:
            ncr_row = db.query(ErpNcrReport).filter(ErpNcrReport.id == ncr_id).first()
            if ncr_row:
                ncr_row.capa_id = capa_id
        db.flush()

    if db.query(ErpAsAsset).count() == 0:
        db.add_all(
            [
                ErpAsAsset(id=str(uuid4()), serial_no="SN-1001", product_item_code="PRD-CTRL-01", product_name="차세대 스마트 제어기 본체", partner_code="CUS-001", partner_name="(주)한빛솔루션", so_no="SO-2026-001", sbom_label="Rev.B-SBOM", shipped_date="2026-12-06", warranty_until="2027-12-06", install_site="수원 스마트팩토리 A라인"),
                ErpAsAsset(id=str(uuid4()), serial_no="SN-1002", product_item_code="PRD-CTRL-01", product_name="차세대 스마트 제어기 본체", partner_code="CUS-002", partner_name="K-Robotics GmbH", so_no="SO-2026-002", sbom_label="Rev.B-SBOM", shipped_date="2026-12-10", warranty_until="2027-12-10", install_site="Munich Test Cell #2"),
                ErpAsAsset(id=str(uuid4()), serial_no="SN-0850", product_item_code="PRD-CTRL-01", product_name="차세대 스마트 제어기 본체", partner_code="CUS-001", partner_name="(주)한빛솔루션", so_no="SO-2025-019", sbom_label="Rev.B-SBOM", shipped_date="2025-05-10", warranty_until="2026-05-10", install_site="안산 물류센터"),
            ]
        )
        db.flush()

    if db.query(ErpAsTicket).count() == 0:
        db.add_all(
            [
                ErpAsTicket(
                    id=str(uuid4()),
                    ticket_no="RMA-2026-001",
                    serial_no="SN-1001",
                    product_item_code="PRD-CTRL-01",
                    product_name="차세대 스마트 제어기 본체",
                    partner_code="CUS-001",
                    partner_name="(주)한빛솔루션",
                    received_date="2026-12-13",
                    symptom="고부하 운전 중 전원부 간헐 재부팅 발생",
                    diagnosis="S-BOM 현장 교체 키트(SVC-KIT-06) 교체 예정",
                    warranty_type="WARRANTY",
                    state="DIAGNOSING",
                    technician="이서비스",
                ),
                ErpAsTicket(
                    id=str(uuid4()),
                    ticket_no="RMA-2026-002",
                    serial_no="SN-0850",
                    product_item_code="PRD-CTRL-01",
                    product_name="차세대 스마트 제어기 본체",
                    partner_code="CUS-001",
                    partner_name="(주)한빛솔루션",
                    received_date="2026-12-11",
                    symptom="보증기간 만료 장비 커넥터 파손 및 전원부 수리",
                    diagnosis="현장 교체 키트(SVC-KIT-06) 1세트 교체 및 절연 검사 완료",
                    warranty_type="PAID",
                    parts_used_json=[{"itemCode": "SVC-KIT-06", "qty": 1, "costKrw": 105_000, "issueDate": "2026-12-12"}],
                    parts_cost_krw=105_000,
                    labor_fee_krw=150_000,
                    total_charge_krw=255_000,
                    state="REPAIRED",
                    technician="이서비스",
                ),
            ]
        )
        db.flush()


def seed_sprint34_erp_data(db: Session) -> None:
    """Seed Fixed Assets and Vendor Price Lists (no TxLedger modifications)."""
    if db.query(ErpFixedAsset).count() == 0:
        db.add_all(
            [
                ErpFixedAsset(
                    id=str(uuid4()),
                    asset_code="FA-2026-001",
                    name="고속 SMT 실장 설비 라인 #1",
                    category="기계장치",
                    acquired_date="2026-01-15",
                    acquisition_cost_krw=120_000_000,
                    salvage_value_krw=1000,
                    useful_life_years=5,
                    method="STRAIGHT_LINE",
                    accumulated_depr_krw=22_000_000,
                    last_posted_ym="2026-11",
                    location="1공장 SMT실",
                    status="ACTIVE",
                ),
                ErpFixedAsset(
                    id=str(uuid4()),
                    asset_code="FA-2026-002",
                    name="법인 임원 업무용 승용차 (제네시스 G80)",
                    category="차량운반구",
                    acquired_date="2026-02-01",
                    acquisition_cost_krw=62_000_000,
                    salvage_value_krw=1000,
                    useful_life_years=5,
                    method="STRAIGHT_LINE",
                    accumulated_depr_krw=10_333_330,
                    last_posted_ym="2026-11",
                    location="본사 주차장",
                    status="ACTIVE",
                ),
                ErpFixedAsset(
                    id=str(uuid4()),
                    asset_code="FA-2026-003",
                    name="R&D 설계 · 시뮬레이션 워크스테이션 4식",
                    category="비품·전산장비",
                    acquired_date="2026-03-10",
                    acquisition_cost_krw=18_000_000,
                    salvage_value_krw=1000,
                    useful_life_years=4,
                    method="DECLINING_BALANCE",
                    accumulated_depr_krw=6_075_000,
                    last_posted_ym="2026-11",
                    location="기업부설연구소",
                    status="ACTIVE",
                ),
            ]
        )
        db.flush()

    if db.query(ErpVendorPriceList).count() == 0:
        db.add_all(
            [
                ErpVendorPriceList(
                    id=str(uuid4()),
                    partner_code="SUP-001",
                    partner_name="(주)정밀반도체",
                    item_code="RAW-MCU-03",
                    item_name="산업용 ARM Cortex-M7 MCU",
                    unit_price=18_200,
                    currency="KRW",
                    moq=100,
                    lead_time_days=14,
                    valid_until="2027-06-30",
                    note="100개 이상 연간 계약 단가",
                ),
                ErpVendorPriceList(
                    id=str(uuid4()),
                    partner_code="SUP-002",
                    partner_name="서울정공 CNC",
                    item_code="RAW-HSG-04",
                    item_name="아노다이징 알루미늄 하우징",
                    unit_price=33_500,
                    currency="KRW",
                    moq=50,
                    lead_time_days=10,
                    valid_until="2027-06-30",
                    note="지그 포함 가공 단가",
                ),
                ErpVendorPriceList(
                    id=str(uuid4()),
                    partner_code="SUP-001",
                    partner_name="(주)정밀반도체",
                    item_code="SVC-KIT-06",
                    item_name="현장 전원부 교체 서비스 키트",
                    unit_price=102_000,
                    currency="KRW",
                    moq=10,
                    lead_time_days=7,
                    valid_until="2027-12-31",
                    note="AS 전용 부품 장기 공급가",
                ),
            ]
        )
        db.flush()


def seed_sprint35_erp_data(db: Session) -> None:
    """Seed Subcontracting, QC Specs (LSL/USL + measurements), and AS Preventive Maintenance schedules."""
    from datetime import date, timedelta

    if db.query(ErpSubcontractOrder).count() == 0:
        db.add(
            ErpSubcontractOrder(
                id=str(uuid4()),
                sub_no="SUB-2026-001",
                partner_code="SUP-002",
                partner_name="서울정공 CNC",
                product_item_code="ASM-PWR-02",
                product_name="고신뢰성 SMPS 전원모듈",
                qty_ordered=10.0,
                qty_received=0.0,
                unit_fee_krw=18_000.0,
                total_fee_krw=180_000.0,
                materials_json=[{"itemCode": "RAW-MCU-03", "qtyPerUnit": 1.0, "issuedQty": 0.0}],
                order_date="2026-12-10",
                due_date="2026-12-24",
                state="OPEN",
                note="정밀 CNC 외주 조립·도장 임가공",
                created_by="admin@jeolsemiein.local",
            )
        )
        db.flush()

    if db.query(ErpQcSpec).count() == 0:
        db.add_all(
            [
                ErpQcSpec(
                    id=str(uuid4()),
                    spec_code="SPEC-001",
                    item_code="PRD-CTRL-01",
                    item_name="차세대 스마트 제어기 본체",
                    check_item="MCU 공급전압",
                    nominal_value=3.30,
                    lsl=3.15,
                    usl=3.45,
                    unit="V",
                    sample_size=12,
                    method="디지털 오실로스코프 실측",
                    measurements_json=[3.29, 3.31, 3.30, 3.32, 3.28, 3.30, 3.31, 3.29, 3.30, 3.31, 3.30, 3.29],
                ),
                ErpQcSpec(
                    id=str(uuid4()),
                    spec_code="SPEC-002",
                    item_code="PRD-CTRL-01",
                    item_name="차세대 스마트 제어기 본체",
                    check_item="하우징 평탄도",
                    nominal_value=0.00,
                    lsl=-0.15,
                    usl=0.15,
                    unit="mm",
                    sample_size=10,
                    method="3차원 측정기(CMM)",
                    measurements_json=[0.01, -0.02, 0.03, 0.00, -0.04, 0.02, 0.05, -0.03, 0.04, 0.01],
                ),
                ErpQcSpec(
                    id=str(uuid4()),
                    spec_code="SPEC-003",
                    item_code="RAW-MCU-03",
                    item_name="산업용 ARM Cortex-M7 MCU",
                    check_item="출력 리플전압",
                    nominal_value=20.0,
                    lsl=0.0,
                    usl=40.0,
                    unit="mV",
                    sample_size=10,
                    method="부하 리플 스펙트럼 측정",
                    measurements_json=[18.0, 29.0, 34.0, 22.0, 41.0, 26.0, 31.0, 17.0, 36.0, 28.0],
                ),
            ]
        )
        db.flush()

    if db.query(ErpAsPmSchedule).count() == 0:
        today = date.today()
        db.add_all(
            [
                ErpAsPmSchedule(
                    id=str(uuid4()),
                    pm_no="PM-2026-001",
                    serial_no="SN-1001",
                    product_item_code="PRD-CTRL-01",
                    product_name="차세대 스마트 제어기 본체",
                    partner_code="CUS-001",
                    partner_name="(주)한빛솔루션",
                    title="반년 정기 절연저항 · 펌웨어 안전점검",
                    cycle_days=180,
                    last_done_date=(today - timedelta(days=173)).isoformat(),
                    next_due_date=(today + timedelta(days=7)).isoformat(),
                    technician="이서비스",
                    checklist_note="전원부 커넥터 토크, 방열팬 먼지 제거, 로그 백업",
                    completed_count=1,
                    is_active=True,
                ),
                ErpAsPmSchedule(
                    id=str(uuid4()),
                    pm_no="PM-2026-002",
                    serial_no="SN-1002",
                    product_item_code="PRD-CTRL-01",
                    product_name="차세대 스마트 제어기 본체",
                    partner_code="CUS-002",
                    partner_name="K-Robotics GmbH",
                    title="분기별 고부하 냉각 · 출력전압 예방보전",
                    cycle_days=90,
                    last_done_date=(today - timedelta(days=95)).isoformat(),
                    next_due_date=(today - timedelta(days=5)).isoformat(),
                    technician="김현장",
                    checklist_note="SMPS 리플 측정, 팬 베어링 소음 점검",
                    completed_count=2,
                    is_active=True,
                ),
            ]
        )
        db.flush()

    if db.query(ErpCustomerPriceList).count() == 0:
        db.add_all(
            [
                ErpCustomerPriceList(
                    id=str(uuid4()),
                    partner_code="CUS-001",
                    partner_name="(주)한빛솔루션",
                    item_code="PRD-CTRL-01",
                    item_name="차세대 스마트 제어기 본체",
                    unit_price=475000.0,
                    currency="KRW",
                    min_qty=5.0,
                    discount_pct=5.0,
                    valid_from="2026-01-01",
                    valid_until="2027-12-31",
                    note="연간 기본 납품 계약 단가",
                ),
                ErpCustomerPriceList(
                    id=str(uuid4()),
                    partner_code="CUS-002",
                    partner_name="K-Robotics GmbH",
                    item_code="PRD-CTRL-01",
                    item_name="차세대 스마트 제어기 본체",
                    unit_price=340.0,
                    currency="EUR",
                    min_qty=10.0,
                    discount_pct=3.0,
                    valid_from="2026-01-01",
                    valid_until="2027-12-31",
                    note="EU 수출 FOB 계약 단가",
                ),
            ]
        )
        db.flush()

    if db.query(ErpAuditLog).count() == 0:
        db.add_all(
            [
                ErpAuditLog(
                    id=str(uuid4()),
                    actor_email="system@jeolsemiein.local",
                    actor_name="시스템 초기화",
                    module="MDM",
                    action="SEED_BASELINE",
                    entity_type="ERP_MASTER",
                    entity_id="PRD-CTRL-01",
                    summary="표준 ERP 기준정보 · 워크플로우 · 고객 계약단가 초기 시드 완료",
                    diff_json={"itemsSeeded": True, "customerPricesSeeded": 2},
                ),
                ErpAuditLog(
                    id=str(uuid4()),
                    actor_email="admin@jeolsemiein.local",
                    actor_name="관리자",
                    module="SECURITY",
                    action="AUDIT_ENABLED",
                    entity_type="SYSTEM",
                    entity_id="AUDIT_LOG",
                    summary="전사 주요 전표·기준정보·마감 변경 감사 추적 활성화",
                    diff_json={"retention": "PERMANENT"},
                ),
            ]
        )
        db.flush()

    if db.query(ErpDocTemplate).count() == 0:
        db.add_all(
            [
                ErpDocTemplate(
                    id=str(uuid4()),
                    template_kind="LEDGER",
                    name="월 사무실 임차료 (고정비)",
                    description="매월 반복 발생하는 사무실 월세 세금계산서 전표",
                    payload_json={
                        "type": "비용",
                        "evidence": "전자세금계산서",
                        "vendor": "(주)강남오피스빌딩",
                        "desc": "월 사무실 임차료",
                        "supply": 2_500_000,
                        "vat": 250_000,
                        "acct": "임차료(사무실·매장)",
                        "deduct": "Y",
                    },
                    use_count=0,
                    created_by="system",
                ),
                ErpDocTemplate(
                    id=str(uuid4()),
                    template_kind="SALES_ORDER",
                    name="(주)한빛솔루션 정기 제어기 수주 (10EA)",
                    description="주력 제품 PRD-CTRL-01 10대 정기 납품 수주 템플릿",
                    payload_json={
                        "partnerCode": "CUS-001",
                        "currency": "KRW",
                        "note": "정기 수주 템플릿 생성",
                        "lines": [{"itemCode": "PRD-CTRL-01", "qtyOrdered": 10, "unitPrice": 480_000}],
                    },
                    use_count=0,
                    created_by="system",
                ),
                ErpDocTemplate(
                    id=str(uuid4()),
                    template_kind="PURCHASE_ORDER",
                    name="(주)정밀반도체 MCU 정기 보충 발주 (100EA)",
                    description="원자재 RAW-MCU-03 100개 안전재고 보충 발주 템플릿",
                    payload_json={
                        "partnerCode": "SUP-001",
                        "currency": "KRW",
                        "note": "정기 발주 템플릿 생성",
                        "lines": [{"itemCode": "RAW-MCU-03", "qtyOrdered": 100, "unitPrice": 18_500}],
                    },
                    use_count=0,
                    created_by="system",
                ),
            ]
        )
        db.flush()

    if db.query(ErpBudget).count() == 0:
        db.add_all(
            [
                ErpBudget(id=str(uuid4()), budget_year=2026, dept="경영지원", account_code="인건비", annual_budget_krw=540_000_000, warn_threshold_pct=90.0, block_over_budget=False, note="임직원 연간 급여·상여 예산", created_by="system"),
                ErpBudget(id=str(uuid4()), budget_year=2026, dept="경영지원", account_code="관리비", annual_budget_krw=160_000_000, warn_threshold_pct=85.0, block_over_budget=False, note="일반 관리비·운영경비 한도", created_by="system"),
                ErpBudget(id=str(uuid4()), budget_year=2026, dept="영업팀", account_code="접대비", annual_budget_krw=24_000_000, warn_threshold_pct=80.0, block_over_budget=False, note="법인세 한도 연동 접대비 내부 예산", created_by="system"),
                ErpBudget(id=str(uuid4()), budget_year=2026, dept="마케팅팀", account_code="판촉비(광고선전비)", annual_budget_krw=36_000_000, warn_threshold_pct=85.0, block_over_budget=False, note="전시회 및 디지털 마케팅 예산", created_by="system"),
                ErpBudget(id=str(uuid4()), budget_year=2026, dept="영업·기술", account_code="출장비(여비교통비)", annual_budget_krw=18_000_000, warn_threshold_pct=85.0, block_over_budget=False, note="국내외 고객사 방문 여비", created_by="system"),
            ]
        )
        db.flush()

    if db.query(ErpProject).count() == 0:
        db.add_all(
            [
                ErpProject(
                    id=str(uuid4()),
                    project_code="PRJ-2026-01",
                    name="독일 K-Robotics 스마트 제어기 50대 수출 프로젝트",
                    project_type="CUSTOMER_ORDER",
                    partner_code="CUS-002",
                    linked_so_no="SO-2026-002",
                    contract_amt_krw=26_910_000,
                    budget_cost_krw=12_500_000,
                    start_date="2026-12-01",
                    end_date="2026-12-31",
                    progress_pct=65.0,
                    state="ACTIVE",
                    manager_name="이강민",
                    note="수주 SO-2026-002 · 작업지시 WO-2026-001 연계 원가 집계",
                ),
                ErpProject(
                    id=str(uuid4()),
                    project_code="PRJ-2026-02",
                    name="AI 기반 정밀 제어보드 차세대 R&D 과제",
                    project_type="RND_GRANT",
                    partner_code="CUS-001",
                    linked_so_no="",
                    contract_amt_krw=120_000_000,
                    budget_cost_krw=85_000_000,
                    start_date="2026-03-01",
                    end_date="2026-12-31",
                    progress_pct=80.0,
                    state="ACTIVE",
                    manager_name="김경숙",
                    note="정부 R&D 협약 과제 예산·직접비 추적",
                ),
            ]
        )
        db.flush()

    if db.query(ErpAttendanceLog).count() == 0:
        db.add(
            ErpAttendanceLog(
                id=str(uuid4()),
                emp_id="EMP002",
                emp_name="김경숙",
                work_ym="2026-12",
                work_days=22.0,
                overtime_hours=8.0,
                night_hours=0.0,
                holiday_hours=0.0,
                late_count=0,
                overtime_pay_krw=241_148,
                note="연말 결산 및 BOM 검수 연장근무",
            )
        )
        db.flush()

    if db.query(ErpLeaveRequest).count() == 0:
        db.add(
            ErpLeaveRequest(
                id=str(uuid4()),
                request_no="LVE-2026-001",
                emp_id="EMP002",
                emp_name="김경숙",
                leave_type="ANNUAL",
                start_date="2026-12-24",
                end_date="2026-12-24",
                days=1.0,
                reason="연말 개인 연차 사용",
                state="APPROVED",
                approved_by="admin@jeolsemiein.local",
            )
        )
        db.flush()

    if db.query(ErpExpenseClaim).count() == 0:
        db.add(
            ErpExpenseClaim(
                id=str(uuid4()),
                claim_no="EXP-2026-001",
                claim_date="2026-12-15",
                emp_id="EMP002",
                emp_name="김경숙",
                dept="영업·기술",
                project_code="PRJ-2026-01",
                vendor="코레일 KTX",
                description="수출 제어기 시제품 검수 부산 출장비",
                account_code="출장비(여비교통비)",
                evidence_type="법인카드",
                supply_amt=119_800,
                vat_amt=0,
                deduct="N",
                state="SUBMITTED",
                linked_tx_id="",
            )
        )
        db.flush()
