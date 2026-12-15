"""Idempotent initial database seeding for Jeolsemiein PostgreSQL DB."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import (
    CompanyConfig,
    ConfigTaxRate,
    ErpCurrencyRate,
    ErpItem,
    ErpPartner,
    GrantMatched,
    MasterEmployee,
    TxLedger,
    User,
)
from app.services.auth_service import hash_password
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

    db.commit()
