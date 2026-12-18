"""Weekly automatic & on-demand government / local-gov grant matching + JeolseAI verification engine."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import CompanyConfig, GrantMatched, MasterEmployee, TxLedger
from app.services.llm_router import answer_jeolse_ai

logger = logging.getLogger(__name__)

BIZINFO_API_URL = "https://www.bizinfo.go.kr/uss/rss/bizinfoApi.do"
BIZINFO_RSS_URL = "https://www.bizinfo.go.kr/web/lay1/bbs/S1T122C128/AS/74/rss.do"
DEFAULT_SYNC_INTERVAL_DAYS = 7

GRANT_CATEGORIES = [
    "창업",
    "초기창업",
    "재창업",
    "기술창업",
    "국가R&D",
    "지자체R&D",
    "세제혜택",
    "근로자혜택",
    "복지혜택",
    "정부 지원",
    "지자체 지원",
]

COMPANY_STAGE_LABELS = {
    "GENERAL_SME": "일반 중소기업",
    "PRE_STARTUP": "예비·신규 창업",
    "EARLY_STARTUP": "초기창업 (업력 3년 이내)",
    "GROWTH_STARTUP": "창업도약기 (업력 3~7년)",
    "TECH_STARTUP": "기술창업 (벤처·TIPS)",
    "RESTARTUP": "재창업 기업",
    "SMALL_BIZ": "소상공인·자영업",
}

REGION_ALIAS_MAP = {
    "서울": ["서울", "서울특별시"],
    "경기": ["경기", "경기도"],
    "인천": ["인천", "인천광역시"],
    "부산": ["부산", "부산광역시"],
    "대구": ["대구", "대구광역시"],
    "대전": ["대전", "대전광역시"],
    "광주": ["광주", "광주광역시"],
    "울산": ["울산", "울산광역시"],
    "세종": ["세종", "세종특별자치시"],
    "강원": ["강원", "강원특별자치도", "강원도"],
    "충북": ["충북", "충청북도"],
    "충남": ["충남", "충청남도"],
    "전북": ["전북", "전북특별자치도", "전라북도"],
    "전남": ["전남", "전라남도"],
    "경북": ["경북", "경상북도"],
    "경남": ["경남", "경상남도"],
    "제주": ["제주", "제주특별자치도"],
    "전국": ["전국"],
}


def normalize_region(raw: str | None) -> str:
    txt = (raw or "").strip()
    if not txt:
        return "서울"
    for key, aliases in REGION_ALIAS_MAP.items():
        if any(a in txt for a in aliases):
            return key
    return txt[:16]


def normalize_optional_region(raw: str | None) -> str:
    txt = (raw or "").strip()
    if not txt or txt in {"없음", "미지정", "해당없음", "-", "NONE", "none"}:
        return ""
    for key, aliases in REGION_ALIAS_MAP.items():
        if any(a in txt for a in aliases):
            return key
    return txt[:16]


def _extract_industry_tags(business_code: str, main_products: str, business_field: str, certs: str) -> set[str]:
    text = f"{business_code} {main_products} {business_field} {certs}".lower()
    tags: set[str] = set()
    keyword_map = {
        "sw": ["소프트웨어", "sw", "saas", "플랫폼", "앱", "웹", "개발", "erp", "세무", "정보통신", "722000", "5822"],
        "ai": ["ai", "인공지능", "데이터", "클라우드", "빅데이터", "딥러닝", "머신러닝", "llm", "자동화", "5822"],
        "it": ["it", "정보통신", "디지털", "ict", "시스템", "보안", "네트워크", "소프트웨어", "5822"],
        "mfg": ["제조", "공장", "기계", "부품", "반도체", "소재", "장비", "금속", "가공", "스마트공장", "생산"],
        "hardware": ["하드웨어", "디바이스", "센서", "로봇", "iot", "드론", "모빌리티", "전자제품"],
        "bio": ["바이오", "헬스케어", "의료", "제약", "화장품", "식품", "그린바이오"],
        "green": ["친환경", "탄소", "esg", "에너지", "신재생", "태양광", "배터리", "모빌리티"],
        "content": ["콘텐츠", "미디어", "영상", "게임", "디자인", "출판", "교육", "에듀테크"],
        "commerce": ["도매", "소매", "유통", "이커머스", "전자상거래", "상점", "음식", "외식", "카페", "쇼핑몰"],
        "service": ["서비스", "컨설팅", "마케팅", "전문", "솔루션", "구독"],
        "export": ["수출", "무역", "글로벌", "해외", "외국어"],
        "rnd": ["연구", "r&d", "기업부설연구소", "연구개발전담부서", "기술개발", "특허", "기술창업"],
    }
    for tag, words in keyword_map.items():
        if any(w in text for w in words):
            tags.add(tag)
    if not tags:
        tags.add("service")
    return tags


def _extract_cert_tags(certs: str, is_sme: bool, biz_type: str) -> set[str]:
    text = (certs or "").lower()
    tags: set[str] = set()
    if is_sme:
        tags.add("중소기업")
    if "벤처" in text:
        tags.add("벤처")
    if "연구소" in text or "연구개발전담" in text:
        tags.add("연구소")
    if "이노비즈" in text or "innobiz" in text:
        tags.add("이노비즈")
    if "메인비즈" in text or "mainbiz" in text:
        tags.add("메인비즈")
    if "소상공인" in text or biz_type == "INDIVIDUAL":
        tags.add("소상공인")
    if "여성" in text:
        tags.add("여성기업")
    return tags


def _extract_stage_tags(company_stage: str, business_field: str, certs: str, biz_type: str) -> set[str]:
    stage = (company_stage or "GENERAL_SME").strip().upper()
    text = f"{business_field} {certs}".lower()
    tags: set[str] = {"중소기업"}
    if stage in {"PRE_STARTUP", "EARLY_STARTUP", "GROWTH_STARTUP", "TECH_STARTUP", "RESTARTUP"} or "스타트업" in text or "창업" in text:
        tags.add("창업")
    if stage in {"PRE_STARTUP", "EARLY_STARTUP"} or "초기창업" in text:
        tags.update({"창업", "초기창업"})
    if stage == "RESTARTUP" or "재창업" in text or "재도전" in text:
        tags.update({"창업", "재창업"})
    if stage in {"TECH_STARTUP", "EARLY_STARTUP"} or any(k in text for k in ["기술창업", "tips", "딥테크", "스타트업", "벤처"]):
        tags.add("기술창업")
    if stage == "SMALL_BIZ" or biz_type == "INDIVIDUAL" or "소상공인" in text:
        tags.add("소상공인")
    return tags


def build_company_grant_profile(db: Session) -> dict[str, Any]:
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    biz_type = str(cfg.get("biz_type") or "CORP").upper()
    is_sme = str(cfg.get("is_sme") or "true").lower() == "true"
    business_code = str(cfg.get("business_code") or "722000 (소프트웨어 개발)")
    main_products = str(cfg.get("company_main_products") or "").strip()
    business_field = str(cfg.get("company_business_field") or "").strip()
    company_stage = str(cfg.get("company_stage") or "GENERAL_SME").strip().upper()
    if company_stage not in COMPANY_STAGE_LABELS:
        company_stage = "GENERAL_SME"
    certifications = str(cfg.get("certifications") or "중소기업, 벤처기업, 기업부설연구소")

    hq_raw = cfg["company_region_hq"] if "company_region_hq" in cfg else cfg.get("company_region", "서울")
    hq_region = normalize_optional_region(hq_raw)
    lab_region = normalize_optional_region(cfg.get("company_region_lab", ""))
    factory_region = normalize_optional_region(cfg.get("company_region_factory", ""))

    sites = [
        (label, reg)
        for label, reg in [("본사", hq_region), ("연구소", lab_region), ("공장", factory_region)]
        if reg
    ]
    regions = {reg for _, reg in sites}

    active_emps = [
        e
        for e in db.query(MasterEmployee).all()
        if str(e.status or "ACTIVE").upper() != "RESIGNED" and not (e.resign_date or "").strip()
    ]
    headcount = len(active_emps)
    youth_count = sum(1 for e in active_emps if str(e.is_youth or "N").upper() == "Y")
    youth_ratio = round((youth_count / headcount * 100.0), 1) if headcount > 0 else 0.0

    annual_revenue = sum(
        int(tx.supply_amt or 0)
        for tx in db.query(TxLedger).filter(TxLedger.tx_type == "매출", TxLedger.confirmed != "N").all()
    )

    api_key = str(cfg.get("bizinfo_api_key") or os.environ.get("BIZINFO_API_KEY", "") or "").strip()
    product_keywords = [
        w.strip().lower()
        for w in re.split(r"[,;/·\s]+", f"{main_products} {business_field}")
        if len(w.strip()) >= 2
    ]

    return {
        "company_name": cfg.get("company_name", "(주)퍼펙트텍"),
        "biz_type": biz_type,
        "is_sme": is_sme,
        "business_code": business_code,
        "main_products": main_products,
        "business_field": business_field,
        "company_stage": company_stage,
        "company_stage_label": COMPANY_STAGE_LABELS.get(company_stage, "일반 중소기업"),
        "certifications": certifications,
        "region": hq_region or next((r for _, r in sites), ""),
        "hq_region": hq_region,
        "lab_region": lab_region,
        "factory_region": factory_region,
        "sites": sites,
        "regions": regions,
        "headcount": headcount,
        "youth_count": youth_count,
        "youth_ratio": youth_ratio,
        "annual_revenue": annual_revenue,
        "industry_tags": _extract_industry_tags(business_code, main_products, business_field, certifications),
        "cert_tags": _extract_cert_tags(certifications, is_sme, biz_type),
        "stage_tags": _extract_stage_tags(company_stage, business_field, certifications, biz_type),
        "product_keywords": product_keywords,
        "bizinfo_api_key": api_key,
    }


def _strip_html(text: str) -> str:
    cleaned = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def _parse_deadline_str(raw: str, today: date) -> str:
    txt = (raw or "").strip()
    matches = re.findall(r"(20\d{2})[-./]?(\d{2})[-./]?(\d{2})", txt)
    if matches:
        y, m, d = matches[-1]
        try:
            return date(int(y), int(m), int(d)).isoformat()
        except ValueError:
            pass
    return (today + timedelta(days=45)).isoformat()


def _infer_region_from_text(text: str) -> str:
    for region_key, aliases in REGION_ALIAS_MAP.items():
        if region_key == "전국":
            continue
        if any(a in (text or "") for a in aliases):
            return region_key
    return "전국"


def _infer_tags_from_text(text: str) -> set[str]:
    low = (text or "").lower()
    tags: set[str] = set()
    if any(k in low for k in ["ai", "인공지능", "sw", "소프트웨어", "클라우드", "디지털", "데이터", "ict"]):
        tags.update({"sw", "ai", "it"})
    if any(k in low for k in ["제조", "스마트공장", "공장", "기계", "소재"]):
        tags.add("mfg")
    if any(k in low for k in ["바이오", "의료", "헬스", "식품"]):
        tags.add("bio")
    if any(k in low for k in ["친환경", "탄소", "esg", "에너지"]):
        tags.add("green")
    if any(k in low for k in ["콘텐츠", "디자인", "미디어", "교육"]):
        tags.add("content")
    if any(k in low for k in ["수출", "해외", "바우처", "글로벌"]):
        tags.add("export")
    if any(k in low for k in ["연구", "r&d", "기술개발", "특허"]):
        tags.add("rnd")
    if any(k in low for k in ["소상공인", "상점", "자영업", "유통", "서비스"]):
        tags.update({"commerce", "service"})
    if not tags:
        tags.update({"service", "it"})
    return tags


def _infer_category_from_text(text: str, region: str = "전국", treatment: str = "") -> str:
    low = (text or "").lower()
    if "재창업" in low or "재도전" in low:
        return "재창업"
    if "초기창업" in low:
        return "초기창업"
    if any(k in low for k in ["tips", "팁스", "기술창업", "초격차"]):
        return "기술창업"
    if "창업" in low and "세액감면" not in low:
        return "창업"
    if "r&d" in low or "연구개발" in low or "기술개발" in low or "신제품개발" in low:
        return "지자체R&D" if region != "전국" else "국가R&D"
    if "세액공제" in treatment or "세액감면" in low or "세액공제" in low:
        return "세제혜택"
    if any(k in low for k in ["휴가", "복지", "성과공유", "근로복지"]):
        return "복지혜택"
    if any(k in low for k in ["청년일자리", "고용장려금", "고용안정", "직업능력", "훈련", "채용"]):
        return "근로자혜택"
    if region != "전국":
        return "지자체 지원"
    return "정부 지원" if any(k in low for k in ["바우처", "육성자금", "소상공인", "수출", "중소기업"]) else "국가R&D"


async def fetch_live_bizinfo_grants(api_key: str = "") -> tuple[list[dict[str, Any]], bool]:
    """Fetch recent government/local-gov announcements from Bizinfo OpenAPI or public RSS."""
    today = date.today()
    timeout = httpx.Timeout(connect=6.0, read=12.0, write=8.0, pool=6.0)
    items: list[dict[str, Any]] = []
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            if api_key:
                resp = await client.get(
                    BIZINFO_API_URL,
                    params={"crtfcKey": api_key, "dataType": "json", "searchCnt": "30"},
                )
                resp.raise_for_status()
                payload = resp.json()
                raw_rows = payload.get("jsonArray") or payload.get("items") or []
                for row in raw_rows:
                    if not isinstance(row, dict):
                        continue
                    title = _strip_html(str(row.get("pblancNm") or row.get("title") or ""))
                    if not title:
                        continue
                    agency = _strip_html(str(row.get("excInsttNm") or row.get("jrsdInsttNm") or "중소벤처기업부"))
                    summary = _strip_html(str(row.get("bsnsSumryCn") or row.get("description") or title))[:260]
                    url = str(row.get("pblancUrl") or "https://www.bizinfo.go.kr").strip()
                    if url.startswith("/"):
                        url = f"https://www.bizinfo.go.kr{url}"
                    dl = _parse_deadline_str(str(row.get("reqstBeginEndDe") or row.get("reqstDt") or ""), today)
                    gid = str(row.get("pblancId") or "").strip() or (
                        "BIZ-" + hashlib.sha1(title.encode("utf-8")).hexdigest()[:10].upper()
                    )
                    region = _infer_region_from_text(f"{title} {agency} {summary}")
                    cat = _infer_category_from_text(f"{title} {summary}", region=region)
                    items.append(
                        {
                            "id": gid[:64],
                            "source": "기업마당" if region == "전국" else region,
                            "category": cat,
                            "title": title[:250],
                            "agency": agency[:115],
                            "deadline": dl,
                            "url": url[:490],
                            "region": region,
                            "tags": _infer_tags_from_text(f"{title} {summary}"),
                            "required_certs": [],
                            "biz_types": ["CORP", "INDIVIDUAL"],
                            "sme_only": True,
                            "base_benefit": 12_000_000,
                            "treatment": "익금산입 지원금",
                            "min_tax_exempt": "N",
                            "reason_hint": summary,
                            "docs": ["사업자등록증 사본", "중소기업 확인서", "사업계획서 및 최근 결산 재무제표"],
                            "is_live": True,
                        }
                    )
                if items:
                    return items, True

            rss_resp = await client.get(BIZINFO_RSS_URL)
            rss_resp.raise_for_status()
            root = ET.fromstring(rss_resp.text)
            for node in root.findall(".//item")[:25]:
                title = _strip_html(node.findtext("title") or "")
                if not title:
                    continue
                link = (node.findtext("link") or "https://www.bizinfo.go.kr").strip()
                desc = _strip_html(node.findtext("description") or title)[:260]
                author = _strip_html(node.findtext("author") or "기업마당") or "기업마당"
                region = _infer_region_from_text(f"{title} {author} {desc}")
                dl = _parse_deadline_str(desc, today)
                gid = "RSS-" + hashlib.sha1(title.encode("utf-8")).hexdigest()[:10].upper()
                cat = _infer_category_from_text(f"{title} {desc}", region=region)
                items.append(
                    {
                        "id": gid,
                        "source": "기업마당" if region == "전국" else region,
                        "category": cat,
                        "title": title[:250],
                        "agency": author[:115],
                        "deadline": dl,
                        "url": link[:490],
                        "region": region,
                        "tags": _infer_tags_from_text(f"{title} {desc}"),
                        "required_certs": [],
                        "biz_types": ["CORP", "INDIVIDUAL"],
                        "sme_only": True,
                        "base_benefit": 10_000_000,
                        "treatment": "익금산입 지원금",
                        "min_tax_exempt": "N",
                        "reason_hint": desc,
                        "docs": ["사업자등록증 사본", "중소기업 확인서", "공고별 신청서"],
                        "is_live": True,
                    }
                )
            if items:
                return items, True
    except Exception as exc:
        logger.info("Bizinfo live feed unavailable: %s", type(exc).__name__)

    return [], False


def _rolling_deadline(month: int, day: int, today: date) -> str:
    candidate = date(today.year, month, day)
    if candidate < today:
        candidate = date(today.year + 1, month, day)
    return candidate.isoformat()


def _build_standard_catalog(profile: dict[str, Any], today: date) -> list[dict[str, Any]]:
    youth_cnt = int(profile.get("youth_count") or 0)
    headcount = max(1, int(profile.get("headcount") or 0))
    catalog: list[dict[str, Any]] = [
        # 1. 창업
        {
            "id": "KST-STARTUP-101",
            "source": "K-Startup",
            "category": "창업",
            "title": "예비·청년 창업사관학교 사업화 패키지",
            "agency": "중소벤처기업부·중진공",
            "deadline": _rolling_deadline(12, 15, today),
            "url": "https://www.k-startup.go.kr",
            "region": "전국",
            "tags": {"sw", "ai", "it", "mfg", "bio", "content", "service"},
            "required_certs": [],
            "required_stages": ["창업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 50_000_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "혁신 기술·아이템 창업기업 대상 시제품 제작·마케팅·사업화 자금 최대 5천만~1억 원 지원",
            "docs": ["창업사업화 사업계획서", "사업자등록증·법인등기부등본", "대표자 경력·기술 증빙"],
        },
        # 2. 초기창업
        {
            "id": "KST-EARLY-201",
            "source": "K-Startup",
            "category": "초기창업",
            "title": "초기창업패키지 (업력 3년 이내 사업화 자금)",
            "agency": "창업진흥원(KISED)",
            "deadline": _rolling_deadline(12, 20, today),
            "url": "https://www.k-startup.go.kr",
            "region": "전국",
            "tags": {"sw", "ai", "it", "mfg", "bio", "green", "hardware", "content"},
            "required_certs": [],
            "required_stages": ["초기창업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 70_000_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "창업 3년 이내 초기기업에 시제품 고도화, 특허, 판로개척 등 사업화 자금 평균 7천만 원 지원",
            "docs": ["초기창업패키지 사업계획서", "창업기업 확인서(업력 3년 이내)", "표준재무제표"],
        },
        {
            "id": "TIPA-STEP-202",
            "source": "중기부·TIPA",
            "category": "초기창업",
            "title": "창업성장기술개발(디딤돌 R&D) 첫걸음 과제",
            "agency": "중소기업기술정보진흥원",
            "deadline": _rolling_deadline(11, 25, today),
            "url": "https://www.smtech.go.kr",
            "region": "전국",
            "tags": {"rnd", "sw", "ai", "it", "mfg", "bio", "hardware"},
            "required_certs": ["중소기업"],
            "required_stages": ["초기창업", "기술창업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 120_000_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "R&D 첫 수행 초기·창업기업 대상 1년간 최대 1.2억 원 기술개발 출연금 지원",
            "docs": ["연구개발계획서", "중소기업·창업기업 확인서", "참여연구원 재직 증빙"],
        },
        # 3. 재창업
        {
            "id": "KST-RESTART-301",
            "source": "K-Startup",
            "category": "재창업",
            "title": "재도전성공패키지 (성실 실패 재창업 사업화)",
            "agency": "중소벤처기업부·창업진흥원",
            "deadline": _rolling_deadline(12, 10, today),
            "url": "https://www.k-startup.go.kr",
            "region": "전국",
            "tags": {"sw", "ai", "it", "mfg", "commerce", "service", "content"},
            "required_certs": [],
            "required_stages": ["재창업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 60_000_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "폐업 이력이 있는 재창업자·재도전 기업에 사업화 자금, 멘토링 및 재창업 특례자금 연계 지원",
            "docs": ["폐업사실증명원(성실경영평가 확인)", "재창업 사업계획서", "신규 사업자등록증"],
        },
        # 4. 기술창업
        {
            "id": "TIPS-TECH-401",
            "source": "TIPS·중기부",
            "category": "기술창업",
            "title": "TIPS 민간투자주도형 기술창업·스케일업",
            "agency": "중소벤처기업부·엔젤투자협회",
            "deadline": _rolling_deadline(12, 31, today),
            "url": "https://www.jointips.or.kr",
            "region": "전국",
            "tags": {"rnd", "ai", "sw", "bio", "green", "hardware"},
            "required_certs": ["벤처", "연구소"],
            "required_stages": ["기술창업"],
            "biz_types": ["CORP"],
            "sme_only": True,
            "base_benefit": 150_000_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "운영사 선투자 연계 시 R&D 최대 5억 원·사업화·해외마케팅 자금 매칭 지원(연간 환산 기준)",
            "docs": ["운영사 투자확약서(또는 추천서)", "TIPS 기술개발계획서", "법인등기부·주주명부"],
        },
        {
            "id": "MSS-DIPS-402",
            "source": "중기부",
            "category": "기술창업",
            "title": "초격차 스타트업 1000+ (AI·딥테크·소부장)",
            "agency": "창업진흥원(KISED)",
            "deadline": _rolling_deadline(11, 30, today),
            "url": "https://www.k-startup.go.kr",
            "region": "전국",
            "tags": {"ai", "sw", "hardware", "bio", "green", "rnd"},
            "required_certs": ["벤처"],
            "required_stages": ["기술창업", "초기창업"],
            "biz_types": ["CORP"],
            "sme_only": True,
            "base_benefit": 100_000_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "AI·빅데이터·반도체·친환경·바이오 등 신산업 기술창업 기업에 최대 3년간 6억 원 사업화·R&D 연계",
            "docs": ["기술성·사업성 평가계획서", "지식재산권·특허 등록증", "벤처·연구소 인증서"],
        },
        # 5. 국가R&D
        {
            "id": "TIPA-NAT-501",
            "source": "중기부·TIPA",
            "category": "국가R&D",
            "title": "중소기업 기술혁신개발사업 (국가 R&D)",
            "agency": "중소기업기술정보진흥원",
            "deadline": _rolling_deadline(12, 20, today),
            "url": "https://www.smtech.go.kr",
            "region": "전국",
            "tags": {"rnd", "sw", "ai", "it", "mfg", "bio", "green", "hardware"},
            "required_certs": ["중소기업", "연구소", "벤처", "이노비즈"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 120_000_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "주력 생산제품·핵심 기술 고도화를 위한 국가 R&D 출연금(연간 1억~2억 원 규모, 정부 75~80% 지원)",
            "docs": ["국가 R&D 연구개발계획서", "기업부설연구소 인정서", "최근 2년 재무제표"],
        },
        {
            "id": "NIPA-2026-041",
            "source": "과기정통부",
            "category": "국가R&D",
            "title": "AI 바우처·클라우드 고성능 컴퓨팅 지원",
            "agency": "정보통신산업진흥원(NIPA)",
            "deadline": _rolling_deadline(11, 30, today),
            "url": "https://www.nipa.kr",
            "region": "전국",
            "tags": {"ai", "sw", "it"},
            "required_certs": ["중소기업", "벤처"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 25_000_000,
            "treatment": "비용절감 바우처",
            "min_tax_exempt": "N",
            "reason_hint": "AI 솔루션 도입·개발 및 클라우드·GPU 인프라 비용 바우처 지원(자부담 20%)",
            "docs": ["수요기업 신청서·AI 활용계획서", "국세·지방세 완납증명서", "중소·벤처기업 확인서"],
        },
        {
            "id": "MSS-BUY-503",
            "source": "중기부",
            "category": "국가R&D",
            "title": "구매조건부 신제품개발사업 (민관공동 R&D)",
            "agency": "대·중소기업·농어업협력재단",
            "deadline": _rolling_deadline(10, 30, today),
            "url": "https://www.smtech.go.kr",
            "region": "전국",
            "tags": {"mfg", "hardware", "sw", "it", "rnd"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 80_000_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "수요처 구매 의향 기반 신제품·소프트웨어 상용화 R&D 개발비 지원",
            "docs": ["수요처 구매동의서", "신제품 R&D 과제계획서", "중소기업 확인서"],
        },
        # 6. 지자체R&D
        {
            "id": "SBA-RND-601",
            "source": "서울시",
            "category": "지자체R&D",
            "title": "서울형 R&D 지원사업 (AI·바이오·창조산업)",
            "agency": "서울경제진흥원(SBA)",
            "deadline": _rolling_deadline(12, 15, today),
            "url": "https://www.sba.seoul.kr",
            "region": "서울",
            "tags": {"rnd", "ai", "sw", "bio", "content", "it"},
            "required_certs": ["중소기업", "연구소", "벤처"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 45_000_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "서울 소재 본사·연구소 보유 중소기업의 AI·핀테크·바이오 실증 R&D 자금 지원",
            "docs": ["서울 소재 등기·연구소 인정서", "서울형 R&D 연구계획서", "재무제표"],
        },
        {
            "id": "GBSA-2026-415",
            "source": "경기도",
            "category": "지자체R&D",
            "title": "경기도 중소기업 기술개발·사업화(R&D) 지원",
            "agency": "경기도경제과학진흥원",
            "deadline": _rolling_deadline(11, 25, today),
            "url": "https://www.egbiz.or.kr",
            "region": "경기",
            "tags": {"rnd", "sw", "ai", "mfg", "it", "hardware"},
            "required_certs": ["중소기업", "연구소", "벤처"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 30_000_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "경기도 소재(본사·연구소·공장) 기술집약 중소기업의 시제품 제작·지식재산권 R&D 사업화 지원",
            "docs": ["경기도 소재지 증빙(법인등기·공장등록증)", "R&D 과제계획서", "기업부설연구소 인정서"],
        },
        # 7. 세제혜택
        {
            "id": "KST-2026-0881",
            "source": "중기부·국세청",
            "category": "세제혜택",
            "title": "연구·인력개발비 세액공제 특례",
            "agency": "중소벤처기업부·국세청",
            "deadline": _rolling_deadline(12, 31, today),
            "url": "https://www.k-startup.go.kr",
            "region": "전국",
            "tags": {"rnd", "sw", "ai", "it", "mfg", "bio", "hardware"},
            "required_certs": ["연구소", "벤처", "이노비즈"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 18_500_000,
            "treatment": "세액공제",
            "min_tax_exempt": "Y",
            "reason_hint": "기업부설연구소·전담부서 인건비·재료비의 25%를 법인세·소득세에서 직접 세액공제(최저한세 예외)",
            "docs": ["기업부설연구소·연구개발전담부서 인정서", "연구개발비 명세서 및 연구노트", "전담연구원 인건비 집행내역"],
        },
        {
            "id": "NTS-2026-501",
            "source": "국세청·고용부",
            "category": "세제혜택",
            "title": "통합고용세액공제 (청년·상시근로자 증가)",
            "agency": "기획재정부·국세청",
            "deadline": _rolling_deadline(12, 31, today),
            "url": "https://www.hometax.go.kr",
            "region": "전국",
            "tags": {"sw", "it", "mfg", "service", "commerce", "content"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 14_500_000,
            "treatment": "세액공제",
            "min_tax_exempt": "N",
            "reason_hint": "상시근로자 증가 인원 1인당 최대 1,450만 원(청년·수도권 기준) 세액공제 및 2년 추가 공제",
            "docs": ["상시근로자 수 계산명세서", "원천징수이행상황신고서(연간)", "청년 등 우대근로자 증빙"],
            "requires_youth": True,
        },
        {
            "id": "NTS-SME-703",
            "source": "국세청",
            "category": "세제혜택",
            "title": "중소기업 특별세액감면·창업중소기업 세액감면",
            "agency": "국세청 (조세특례제한법)",
            "deadline": _rolling_deadline(12, 31, today),
            "url": "https://www.hometax.go.kr",
            "region": "전국",
            "tags": {"sw", "ai", "it", "mfg", "bio", "commerce", "service"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 12_000_000,
            "treatment": "세액공제",
            "min_tax_exempt": "N",
            "reason_hint": "지식기반·SW·제조 등 적격 업종 중소기업 산출법인세·소득세의 10~30%(창업·비수도권 최대 50~100%) 감면",
            "docs": ["세액감면신청서", "업종·소재지 확인 증빙", "표준재무제표"],
        },
        # 8. 근로자혜택
        {
            "id": "BIZ-2026-1042",
            "source": "기업마당",
            "category": "근로자혜택",
            "title": "청년일자리 도약장려금 (정규직 채용·유지)",
            "agency": "고용노동부",
            "deadline": _rolling_deadline(12, 31, today),
            "url": "https://www.bizinfo.go.kr",
            "region": "전국",
            "tags": {"sw", "ai", "it", "mfg", "service", "commerce"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": max(7_200_000, min(youth_cnt or 2, 5) * 7_200_000),
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "만 15~34세 청년 정규직 채용·6개월 이상 고용 유지 시 인당 연간 최대 720만 원 인건비 지원",
            "docs": ["참여신청서 및 사업자등록증", "4대보험 사업장 가입자 명부", "청년 근로자 근로계약서·급여대장"],
            "requires_youth": True,
        },
        {
            "id": "MOEL-WORK-802",
            "source": "고용노동부",
            "category": "근로자혜택",
            "title": "출산육아기·유연근무 고용안정장려금",
            "agency": "고용노동부·고용24",
            "deadline": _rolling_deadline(12, 31, today),
            "url": "https://www.work24.go.kr",
            "region": "전국",
            "tags": {"sw", "ai", "it", "mfg", "service", "commerce", "content"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 6_400_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "육아휴직·단축근무·재택/시차출퇴근 등 유연근무 도입 중소기업에 근로자 1인당 월 30~120만 원 장려금",
            "docs": ["고용안정장려금 지급신청서", "취업규칙·근태기록", "급여대장 및 4대보험 가입내역"],
        },
        {
            "id": "HRD-TRAIN-803",
            "source": "고용부·산업인력",
            "category": "근로자혜택",
            "title": "사업주 직업능력개발훈련·일학습병행 지원금",
            "agency": "한국산업인력공단",
            "deadline": _rolling_deadline(12, 15, today),
            "url": "https://www.hrd.go.kr",
            "region": "전국",
            "tags": {"sw", "ai", "it", "mfg", "service"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": max(3_000_000, headcount * 900_000),
            "treatment": "비용절감 바우처",
            "min_tax_exempt": "N",
            "reason_hint": "재직 임직원 직무·AI 역량 교육비 최대 90~100% 환급 및 훈련기간 인건비 일부 지원",
            "docs": ["훈련위탁계약서·수료증", "교육비 납입영수증", "고용보험 가입 확인"],
        },
        # 9. 복지혜택
        {
            "id": "KTO-WELF-901",
            "source": "문체부·중기부",
            "category": "복지혜택",
            "title": "근로자 휴가지원사업·중소기업 복지플랫폼 지원",
            "agency": "한국관광공사·중기부",
            "deadline": _rolling_deadline(11, 30, today),
            "url": "https://vacation.visitkorea.or.kr",
            "region": "전국",
            "tags": {"sw", "ai", "it", "mfg", "service", "commerce", "content"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": max(1_000_000, headcount * 200_000),
            "treatment": "비용절감 바우처",
            "min_tax_exempt": "N",
            "reason_hint": "근로자(20만)·기업(10만) 적립 시 정부 10만 원 추가 매칭 지원 및 임직원 복지몰 최저가 이용",
            "docs": ["중소기업 확인서", "참여 근로자 명단", "4대보험 사업장 가입자 명부"],
        },
        {
            "id": "COMWEL-902",
            "source": "근로복지공단",
            "category": "복지혜택",
            "title": "사내근로복지기금·공동근로복지기금 출연 지원",
            "agency": "근로복지공단",
            "deadline": _rolling_deadline(12, 20, today),
            "url": "https://www.comwel.or.kr",
            "region": "전국",
            "tags": {"sw", "ai", "it", "mfg", "service"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP"],
            "sme_only": True,
            "base_benefit": 8_000_000,
            "treatment": "세액공제",
            "min_tax_exempt": "N",
            "reason_hint": "중소기업 근로복지기금 출연금 전액 손금인정·매칭 지원(학자금·의료비·경조사비 비과세 복지 활용)",
            "docs": ["근로복지기금 정관·설립인가서", "출연금 납입증명서", "중소기업 확인서"],
        },
        # 10. 지자체 지원 & 공통 바우처
        {
            "id": "SBA-2026-312",
            "source": "서울시",
            "category": "지자체 지원",
            "title": "서울시 AI·디지털 바우처 수요기업 지원",
            "agency": "서울경제진흥원(SBA)",
            "deadline": _rolling_deadline(12, 20, today),
            "url": "https://www.sba.seoul.kr",
            "region": "서울",
            "tags": {"ai", "sw", "it", "service"},
            "required_certs": ["중소기업", "벤처"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 20_000_000,
            "treatment": "비용절감 바우처",
            "min_tax_exempt": "N",
            "reason_hint": "서울 본사·연구소·사업장 소재 중소·벤처기업의 AI·클라우드 도입 비용 지원(자부담 20%)",
            "docs": ["서울 소재 사업자등록증(또는 연구소 인정서)", "사업계획서", "국세·지방세 완납증명"],
        },
        {
            "id": "BSN-2026-224",
            "source": "부산시",
            "category": "지자체 지원",
            "title": "부산시 디지털전환·스마트비즈니스 육성 지원",
            "agency": "부산경제진흥원",
            "deadline": _rolling_deadline(11, 30, today),
            "url": "https://www.bepa.kr",
            "region": "부산",
            "tags": {"sw", "it", "mfg", "commerce", "service"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 16_000_000,
            "treatment": "비용절감 바우처",
            "min_tax_exempt": "N",
            "reason_hint": "부산 소재 중소·제조·소상공인의 디지털 전환 및 판로 개척 비용 지원",
            "docs": ["부산 소재 사업자등록증·공장등록증", "참여신청서", "재무제표"],
        },
        {
            "id": "ICN-2026-188",
            "source": "인천시",
            "category": "지자체 지원",
            "title": "인천시 중소기업 SW·제조 혁신 바우처",
            "agency": "인천테크노파크",
            "deadline": _rolling_deadline(11, 20, today),
            "url": "https://bizok.incheon.go.kr",
            "region": "인천",
            "tags": {"sw", "it", "mfg", "export"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 15_000_000,
            "treatment": "비용절감 바우처",
            "min_tax_exempt": "N",
            "reason_hint": "인천 소재 기업의 공정 개선·SW 도입 및 수출 경쟁력 강화 지원",
            "docs": ["인천 소재 사업자등록증·공장등록증", "중소기업 확인서", "과제수행계획서"],
        },
        {
            "id": "MSS-2026-210",
            "source": "중기부",
            "category": "정부 지원",
            "title": "중소기업 혁신바우처 (컨설팅·기술·마케팅)",
            "agency": "중소벤처기업진흥공단",
            "deadline": _rolling_deadline(10, 31, today),
            "url": "https://www.mssmiv.com",
            "region": "전국",
            "tags": {"mfg", "sw", "it", "service", "commerce"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 15_000_000,
            "treatment": "비용절감 바우처",
            "min_tax_exempt": "N",
            "reason_hint": "최근 3개년 평균 매출 규모에 따라 최대 50~85% 보조율로 인증·특허·홍보 비용 지원",
            "docs": ["최근 3개년 표준재무제표증명원", "중소기업 확인서", "바우처 활용계획서"],
        },
        {
            "id": "KOTRA-2026-119",
            "source": "산업부",
            "category": "정부 지원",
            "title": "수출바우처 해외진출·현지화 지원사업",
            "agency": "대한무역투자진흥공사(KOTRA)",
            "deadline": _rolling_deadline(9, 30, today),
            "url": "https://www.exportvoucher.com",
            "region": "전국",
            "tags": {"export", "sw", "mfg", "ai", "hardware"},
            "required_certs": ["중소기업", "벤처"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 20_000_000,
            "treatment": "비용절감 바우처",
            "min_tax_exempt": "N",
            "reason_hint": "해외 마케팅·국제운송·해외규격인증 비용 바우처 지원(내수·수출 초보 기업 포함)",
            "docs": ["수출실적증명서(또는 내수기업 해외진출계획서)", "표준재무제표", "중소기업 확인서"],
        },
        {
            "id": "SEMAS-2026-308",
            "source": "소진공",
            "category": "정부 지원",
            "title": "소상공인 스마트상점 기술보급·경영안정 지원",
            "agency": "소상공인시장진흥공단",
            "deadline": _rolling_deadline(11, 15, today),
            "url": "https://www.sbiz.or.kr",
            "region": "전국",
            "tags": {"commerce", "service"},
            "required_certs": ["소상공인"],
            "biz_types": ["INDIVIDUAL", "CORP"],
            "sme_only": True,
            "base_benefit": 5_000_000,
            "treatment": "비용절감 바우처",
            "min_tax_exempt": "N",
            "reason_hint": "키오스크·SaaS ERP 도입비 최대 70% 보조(개인·상시근로자 5인 미만 소상공인 우대)",
            "docs": ["소상공인 확인서", "건강보험자격득실확인서·상시근로자 명부", "매출 증빙(부가세과세표준증명)"],
        },
    ]

    added_loc_regions: set[str] = set()
    for _, reg in profile.get("sites") or []:
        if not reg or reg == "전국" or reg in added_loc_regions:
            continue
        added_loc_regions.add(reg)
        src_label = f"{reg}시" if reg in {"서울", "부산", "인천", "대구", "대전", "광주", "울산", "세종"} else f"{reg} 지자체"
        catalog.append(
            {
                "id": f"LOC-{reg}-2026-09",
                "source": src_label,
                "category": "지자체 지원",
                "title": f"{reg} 중소기업 육성자금 이차보전",
                "agency": f"{reg}경제진흥원·신용보증재단",
                "deadline": _rolling_deadline(12, 15, today),
                "url": "https://www.bizinfo.go.kr",
                "region": reg,
                "tags": {"sw", "ai", "it", "mfg", "commerce", "service"},
                "required_certs": ["중소기업"],
                "biz_types": ["CORP", "INDIVIDUAL"],
                "sme_only": True,
                "base_benefit": 9_000_000,
                "treatment": "비용절감(이자보전)",
                "min_tax_exempt": "N",
                "reason_hint": f"{reg} 관내 중소기업·소상공인 운전자금 대출 이자 2.0~3.0%p 지자체 보전",
                "docs": [f"{reg} 소재 사업장 증빙(등기부·임대차계약서·공장등록증)", "최근 부가세과세표준증명", "중소기업 확인서"],
            }
        )
        if reg not in {"서울", "경기"}:
            catalog.append(
                {
                    "id": f"LOC-RND-{reg}-2026",
                    "source": src_label,
                    "category": "지자체R&D",
                    "title": f"{reg} 지자체 특화 기술개발·시제품 R&D 지원",
                    "agency": f"{reg}테크노파크·경제진흥원",
                    "deadline": _rolling_deadline(11, 28, today),
                    "url": "https://www.bizinfo.go.kr",
                    "region": reg,
                    "tags": {"rnd", "sw", "ai", "it", "mfg", "hardware", "bio"},
                    "required_certs": ["중소기업", "연구소", "벤처"],
                    "biz_types": ["CORP", "INDIVIDUAL"],
                    "sme_only": True,
                    "base_benefit": 35_000_000,
                    "treatment": "익금산입 지원금",
                    "min_tax_exempt": "N",
                    "reason_hint": f"{reg} 소재(본사·연구소·공장) 기업의 지역 주력산업 연계 R&D 및 시제품 고도화 자금 지원",
                    "docs": [f"{reg} 소재 사업장·공장·연구소 증빙", "지역특화 R&D 과제계획서", "재무제표"],
                }
            )
    return catalog


def _tax_impact_description(treatment: str, min_tax_exempt: str) -> str:
    if "세액공제" in treatment:
        if min_tax_exempt == "Y":
            return "법인세·종합소득세 산출세액에서 직접 차감되며, 중소기업 최저한세(7%) 적용 제외(전액 공제 가능) 대상입니다."
        return "법인세·종합소득세 산출세액에서 직접 차감됩니다(중소기업 최저한세 7% 하한 범위 내 공제, 초과분 이월공제)."
    if "익금산입" in treatment:
        return "현금 수령 시 영업외수익(익금산입)에 반영되어 세전이익과 세후 순이익을 직접 증가시킵니다."
    return "관련 비용(클라우드·마케팅·이자·교육·복지 등)을 절감해 세후 순이익과 영업외수지를 개선합니다."


def score_and_explain_grant(item: dict[str, Any], profile: dict[str, Any], today: date | None = None) -> dict[str, Any] | None:
    now_d = today or date.today()
    deadline_str = str(item.get("deadline") or "")
    try:
        dl_date = date.fromisoformat(deadline_str[:10])
        if dl_date < now_d:
            return None
    except ValueError:
        deadline_str = (now_d + timedelta(days=45)).isoformat()

    item_region = str(item.get("region") or "전국")
    company_regions: set[str] = profile.get("regions") or set()
    if item_region != "전국":
        if "전국" not in company_regions and item_region not in company_regions:
            return None

    if item.get("sme_only") and not profile["is_sme"]:
        return None

    allowed_biz = item.get("biz_types") or ["CORP", "INDIVIDUAL"]
    if profile["biz_type"] not in allowed_biz:
        return None

    req_stages = list(item.get("required_stages") or [])
    if req_stages and not any(st in profile.get("stage_tags", set()) for st in req_stages):
        return None

    matched_sites = [
        f"{lbl}({reg})"
        for lbl, reg in (profile.get("sites") or [])
        if reg == item_region or reg == "전국"
    ]

    score = 56
    basis_parts: list[str] = []
    checks: list[dict[str, Any]] = []
    category = str(item.get("category") or _infer_category_from_text(str(item.get("title") or ""), item_region, str(item.get("treatment") or "")))

    if item_region == "전국":
        score += 4
        basis_parts.append("전국 대상(+4)")
        checks.append({"label": "소재지 요건", "ok": True, "note": "전국 공통 중앙부처/공공 공고"})
    else:
        score += 14
        site_txt = ", ".join(matched_sites) if matched_sites else item_region
        basis_parts.append(f"소재지 일치 {site_txt}(+14)")
        checks.append({"label": "소재지 일치", "ok": True, "note": f"{site_txt} 소재 사업장 확인"})

    biz_ok = profile["biz_type"] in allowed_biz and (not item.get("sme_only") or profile["is_sme"])
    checks.append(
        {
            "label": "기업 형태·성장 단계",
            "ok": biz_ok,
            "note": f"{'법인' if profile['biz_type'] == 'CORP' else '개인'} · {profile.get('company_stage_label', '중소기업')}",
        }
    )

    if req_stages:
        matched_st = [st for st in req_stages if st in profile.get("stage_tags", set())]
        score += 8
        basis_parts.append(f"성장단계({', '.join(matched_st)})(+8)")

    tag_overlap = sorted(set(item.get("tags") or set()) & profile["industry_tags"])
    if tag_overlap:
        pts = min(14, len(tag_overlap) * 5)
        score += pts
        basis_parts.append(f"업종·분야 적합(+{pts})")
        field_desc = " / ".join(x for x in [profile["business_code"], profile.get("main_products"), profile.get("business_field")] if x)
        checks.append({"label": "업종·제품·분야 적합", "ok": True, "note": field_desc})
    else:
        checks.append({"label": "업종·분야 참고", "ok": True, "note": f"{profile['business_code']} (공고 일반 대상)"})

    prod_kws = profile.get("product_keywords") or []
    item_text = f"{item.get('title', '')} {item.get('reason_hint', '')}".lower()
    prod_hits = [kw for kw in prod_kws if kw in item_text]
    if prod_hits:
        pts = min(8, len(prod_hits) * 4)
        score += pts
        basis_parts.append(f"생산제품·키워드({', '.join(prod_hits[:2])})(+{pts})")

    req_certs = list(item.get("required_certs") or [])
    cert_overlap = [c for c in req_certs if c in profile["cert_tags"]]
    if cert_overlap:
        pts = min(12, len(cert_overlap) * 5)
        score += pts
        basis_parts.append(f"보유 인증 {', '.join(cert_overlap[:2])}(+{pts})")
        checks.append({"label": "인증·특례 가점", "ok": True, "note": ", ".join(cert_overlap)})
    elif req_certs:
        checks.append({"label": "권장 인증", "ok": False, "note": f"{', '.join(req_certs)} 확인 필요"})

    if item.get("requires_youth"):
        youth_ratio = float(profile.get("youth_ratio") or 0.0)
        youth_cnt = int(profile.get("youth_count") or 0)
        if youth_cnt > 0:
            pts = 8 if youth_ratio >= 30 else 4
            score += pts
            basis_parts.append(f"청년 {youth_cnt}명(+{pts})")
            checks.append({"label": "청년 인력 요건", "ok": True, "note": f"재직 청년 {youth_cnt}명 ({youth_ratio:.0f}%)"})
        else:
            score -= 10
            basis_parts.append("청년 인력 미충족(-10)")
            checks.append({"label": "청년 인력 요건", "ok": False, "note": "재직 청년 근로자 등록 인원 없음"})

    fit_score = max(55, min(98, score))
    score_basis = " · ".join(basis_parts) if basis_parts else "기업 기본 요건 충족"
    site_label = ", ".join(matched_sites) if matched_sites else (item_region if item_region != "전국" else "전국")
    summary_text = f"[{category} · {site_label}] {item.get('reason_hint', '')}".strip()

    prod_note = f", 주요제품({profile['main_products']})" if profile.get("main_products") else ""
    field_note = f", 사업분야({profile['business_field']})" if profile.get("business_field") else ""
    detail = {
        "aiVerified": False,
        "aiEligible": True,
        "aiModel": "",
        "category": category,
        "region": item_region,
        "matchedSites": matched_sites,
        "scoreBasis": score_basis,
        "opinion": (
            f"{profile['company_name']}({profile.get('company_stage_label', '중소기업')}{prod_note}{field_note}, "
            f"업종 {profile['business_code']}, 소재지 {site_label}) 기준으로 1차 매칭 요건을 충족합니다. "
            f"{item.get('reason_hint', '')}"
        ),
        "eligibilityChecks": checks,
        "requiredDocs": list(item.get("docs") or ["사업자등록증 사본", "중소기업 확인서", "최근 재무제표"]),
        "taxImpactDetail": _tax_impact_description(str(item.get("treatment") or ""), str(item.get("min_tax_exempt") or "N")),
    }

    return {
        "grant_id": str(item["id"]),
        "source": str(item["source"]),
        "category": category,
        "title": str(item["title"]),
        "agency": str(item["agency"]),
        "deadline": deadline_str[:10],
        "url": str(item.get("url") or "https://www.bizinfo.go.kr"),
        "fit_score": fit_score,
        "est_cash_benefit": int(item.get("base_benefit") or 0),
        "tax_treatment": str(item.get("treatment") or "익금산입 지원금"),
        "min_tax_exempt": "Y" if item.get("min_tax_exempt") == "Y" else "N",
        "summary": summary_text,
        "region": item_region,
        "detail": detail,
    }


def _load_runtime_ai_from_db(db: Session) -> dict[str, Any]:
    settings = get_settings()
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    return {
        "provider": str(cfg.get("ai_provider") or settings.ai_default_provider or "gemini").strip().lower(),
        "fallback": str(cfg.get("ai_fallback") or settings.ai_fallback_provider or "openai").strip().lower(),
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


def _has_configured_ai_key(rt: dict[str, Any]) -> bool:
    keys = rt.get("keys") or {}
    prov = str(rt.get("provider") or "gemini").lower()
    fb = str(rt.get("fallback") or "").lower()
    return bool(str(keys.get(prov) or "").strip() or (fb and str(keys.get(fb) or "").strip()))


def _extract_json_array(raw: str) -> list[dict[str, Any]]:
    txt = (raw or "").strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", txt)
    if fence:
        txt = fence.group(1).strip()
    start = txt.find("[")
    end = txt.rfind("]")
    if start != -1 and end != -1 and end > start:
        txt = txt[start : end + 1]
    parsed = json.loads(txt)
    if isinstance(parsed, list):
        return [x for x in parsed if isinstance(x, dict)]
    return []


async def verify_grants_with_jeolse_ai(
    candidates: list[dict[str, Any]],
    profile: dict[str, Any],
    runtime_ai: dict[str, Any],
) -> tuple[list[dict[str, Any]], bool]:
    """Run JeolseAI 2nd-stage eligibility review & fit scoring over candidate grants."""
    if not candidates or not _has_configured_ai_key(runtime_ai):
        return candidates, False

    compact_profile = {
        "company": profile["company_name"],
        "bizType": "법인사업자" if profile["biz_type"] == "CORP" else "개인사업자",
        "isSme": profile["is_sme"],
        "companyStage": profile.get("company_stage_label", "일반 중소기업"),
        "businessCode": profile["business_code"],
        "mainProducts": profile.get("main_products") or "",
        "businessField": profile.get("business_field") or "",
        "certifications": profile["certifications"],
        "hqRegion": profile.get("hq_region") or "미지정",
        "labRegion": profile.get("lab_region") or "없음",
        "factoryRegion": profile.get("factory_region") or "없음",
        "headcount": profile["headcount"],
        "youthCount": profile["youth_count"],
        "annualRevenue": profile["annual_revenue"],
    }
    compact_grants = [
        {
            "id": c["grant_id"],
            "category": c.get("category") or "",
            "source": c["source"],
            "region": c["region"],
            "title": c["title"],
            "agency": c["agency"],
            "treatment": c["tax_treatment"],
            "benefit": c["est_cash_benefit"],
            "summary": c["summary"],
        }
        for c in candidates
    ]

    prompt = (
        "아래 기업 정보(주요 생산제품·사업분야·창업/성장단계·본사/연구소/공장 소재지)와 후보 정부·지자체 지원사업 목록을 정밀 대조하여 2차 검증 및 적합도 점수를 산정하세요.\n"
        "규칙:\n"
        "1) 본사(hqRegion), 연구소(labRegion), 공장(factoryRegion) 소재지와 주요 제품·분야·창업구분·인증·규모·인력이 공고 대상(창업/초기창업/재창업/기술창업/국가R&D/지자체R&D/세제혜택/근로자혜택/복지혜택/지자체 지원)과 맞는지 판별해 `eligible` (true/false)로 판단하세요.\n"
        "2) `score`는 기업 맞춤형 적합도 점수(0~99 정수)로 산출하고, `scoreBasis`에 점수 산정 근거를 1줄로 적으세요.\n"
        "3) `opinion`에는 왜 신청 가능/유리한지 2~3문장으로 한국어 검토 의견을 적고, `checks`(핵심 체크 3개), `requiredDocs`(필요서류 3개)를 배열로 반환하세요.\n"
        "4) 반드시 JSON 배열만 출력하세요.\n"
        '출력 형식: [{"id":"...","eligible":true,"score":92,"scoreBasis":"...","opinion":"...","checks":["..."],"requiredDocs":["..."]}]\n\n'
        f"[기업 정보]\n{json.dumps(compact_profile, ensure_ascii=False)}\n\n"
        f"[후보 공고]\n{json.dumps(compact_grants, ensure_ascii=False)}"
    )

    try:
        res = await answer_jeolse_ai(prompt, context=compact_profile, runtime_ai=runtime_ai)
        source = str(res.get("source") or "")
        if source.startswith("절세AI 내장 엔진"):
            return candidates, False
        verdicts = _extract_json_array(str(res.get("answer") or ""))
        if not verdicts:
            return candidates, False

        by_id = {str(v.get("id") or "").strip(): v for v in verdicts if v.get("id")}
        verified: list[dict[str, Any]] = []
        for c in candidates:
            v = by_id.get(c["grant_id"])
            if not v:
                verified.append(c)
                continue
            if v.get("eligible") is False:
                continue

            try:
                ai_score = max(1, min(99, int(round(float(v.get("score", c["fit_score"]))))))
            except (TypeError, ValueError):
                ai_score = c["fit_score"]

            c["fit_score"] = ai_score
            det = dict(c.get("detail") or {})
            det["aiVerified"] = True
            det["aiEligible"] = True
            det["aiModel"] = source
            if v.get("scoreBasis"):
                det["scoreBasis"] = str(v["scoreBasis"]).strip()
            if v.get("opinion"):
                det["opinion"] = str(v["opinion"]).strip()
                c["summary"] = str(v["opinion"]).strip()[:175]
            raw_checks = v.get("checks")
            if isinstance(raw_checks, list) and raw_checks:
                det["eligibilityChecks"] = [
                    {"label": "절세AI 검증", "ok": True, "note": str(chk).strip()}
                    for chk in raw_checks[:5]
                    if str(chk).strip()
                ]
            raw_docs = v.get("requiredDocs")
            if isinstance(raw_docs, list) and raw_docs:
                det["requiredDocs"] = [str(d).strip() for d in raw_docs[:5] if str(d).strip()]
            c["detail"] = det
            verified.append(c)
        return verified, True
    except Exception as exc:
        logger.warning("JeolseAI 2nd-stage grant verification failed: %s", exc)
        return candidates, False


def load_grant_detail_map(db: Session) -> dict[str, Any]:
    row = db.query(CompanyConfig).filter(CompanyConfig.key == "grants_detail_json").first()
    if not row or not (row.value or "").strip():
        return {}
    try:
        parsed = json.loads(row.value)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def serialize_grant(g: GrantMatched, detail_map: dict[str, Any] | None = None) -> dict[str, Any]:
    raw_detail = (detail_map or {}).get(g.grant_id)
    inferred_cat = _infer_category_from_text(f"{g.title} {g.summary}", g.source, g.tax_treatment)
    if isinstance(raw_detail, dict):
        detail = dict(raw_detail)
        category = str(detail.get("category") or inferred_cat)
        detail["category"] = category
    else:
        category = inferred_cat
        detail = {
            "aiVerified": False,
            "aiEligible": True,
            "category": category,
            "scoreBasis": "기업 조건 자동 매칭",
            "opinion": g.summary,
            "eligibilityChecks": [{"label": "기본 요건", "ok": True, "note": g.summary}],
            "requiredDocs": ["사업자등록증 사본", "중소기업 확인서", "최근 결산 재무제표"],
            "taxImpactDetail": _tax_impact_description(g.tax_treatment, g.min_tax_exempt),
            "matchedSites": [],
        }
    return {
        "id": g.grant_id,
        "source": g.source,
        "category": category,
        "title": g.title,
        "agency": g.agency,
        "deadline": g.deadline,
        "url": g.url,
        "score": g.fit_score,
        "benefit": int(g.est_cash_benefit),
        "treatment": g.tax_treatment,
        "minTaxExempt": g.min_tax_exempt == "Y",
        "apply": bool(g.apply_to_sim),
        "summary": g.summary,
        "detail": detail,
    }


def get_grant_sync_meta(db: Session) -> dict[str, Any]:
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    last_sync_at = str(cfg.get("grants_last_sync_at") or "").strip()
    last_status = str(cfg.get("grants_last_sync_status") or "").strip()
    ai_verified = str(cfg.get("grants_last_sync_ai_verified") or "false").lower() == "true"
    auto_enabled = str(cfg.get("grants_auto_sync_enabled") or "true").lower() != "false"
    try:
        interval_days = max(1, min(30, int(cfg.get("grants_sync_interval_days") or DEFAULT_SYNC_INTERVAL_DAYS)))
    except ValueError:
        interval_days = DEFAULT_SYNC_INTERVAL_DAYS

    next_sync_at = ""
    if last_sync_at:
        try:
            last_dt = datetime.fromisoformat(last_sync_at.replace("Z", "+00:00"))
            next_sync_at = (last_dt + timedelta(days=interval_days)).astimezone(timezone.utc).isoformat()
        except ValueError:
            next_sync_at = ""

    return {
        "lastSyncAt": last_sync_at,
        "lastSyncStatus": last_status,
        "aiVerified": ai_verified,
        "intervalDays": interval_days,
        "nextSyncAt": next_sync_at,
        "autoSyncEnabled": auto_enabled,
        "bizinfoKeySet": bool(str(cfg.get("bizinfo_api_key") or os.environ.get("BIZINFO_API_KEY", "") or "").strip()),
    }


def is_weekly_sync_due(db: Session, now: datetime | None = None) -> bool:
    meta = get_grant_sync_meta(db)
    if not meta["autoSyncEnabled"]:
        return False
    if not meta["lastSyncAt"]:
        return True
    try:
        last_dt = datetime.fromisoformat(meta["lastSyncAt"].replace("Z", "+00:00"))
    except ValueError:
        return True
    current = now or datetime.now(timezone.utc)
    if last_dt.tzinfo is None:
        last_dt = last_dt.replace(tzinfo=timezone.utc)
    return (current - last_dt) >= timedelta(days=meta["intervalDays"])


def _upsert_cfg(db: Session, key: str, value: str) -> None:
    row = db.query(CompanyConfig).filter(CompanyConfig.key == key).first()
    if row:
        row.value = value
    else:
        db.add(CompanyConfig(key=key, value=value, description=key))


async def sync_grants_for_company(
    db: Session,
    fetch_external: bool = True,
    runtime_ai: dict[str, Any] | None = None,
) -> dict[str, Any]:
    today = date.today()
    profile = build_company_grant_profile(db)

    live_items: list[dict[str, Any]] = []
    if fetch_external:
        live_items, _ = await fetch_live_bizinfo_grants(profile.get("bizinfo_api_key", ""))

    standard_items = _build_standard_catalog(profile, today)
    scored_by_id: dict[str, dict[str, Any]] = {}
    for candidate in [*standard_items, *live_items]:
        scored = score_and_explain_grant(candidate, profile, today=today)
        if not scored:
            continue
        gid = scored["grant_id"]
        if gid not in scored_by_id or scored["fit_score"] > scored_by_id[gid]["fit_score"]:
            scored_by_id[gid] = scored

    pre_ranked = sorted(scored_by_id.values(), key=lambda x: (-x["fit_score"], -x["est_cash_benefit"]))[:24]

    rt_ai = runtime_ai if runtime_ai is not None else _load_runtime_ai_from_db(db)
    verified_ranked, ai_verified = await verify_grants_with_jeolse_ai(pre_ranked, profile, rt_ai)
    ranked = sorted(verified_ranked, key=lambda x: (-x["fit_score"], -x["est_cash_benefit"]))[:24]

    top_ids = {item["grant_id"] for item in ranked}
    existing_rows = {row.grant_id: row for row in db.query(GrantMatched).all()}
    preserved_apply = {gid: bool(row.apply_to_sim) for gid, row in existing_rows.items()}

    company_regions = profile.get("regions") or set()
    for gid, row in list(existing_rows.items()):
        if gid in top_ids:
            continue
        is_other_region = False
        for reg_key, aliases in REGION_ALIAS_MAP.items():
            if reg_key == "전국" or reg_key in company_regions:
                continue
            if reg_key in row.source or any(a in row.title for a in aliases):
                is_other_region = True
                break
        if is_other_region or not row.apply_to_sim:
            db.delete(row)

    detail_map: dict[str, Any] = {}
    for idx, item in enumerate(ranked):
        gid = item["grant_id"]
        default_apply = idx < 2 and item["fit_score"] >= 80
        apply_flag = preserved_apply[gid] if gid in preserved_apply else default_apply
        detail_map[gid] = item.get("detail") or {}
        row = existing_rows.get(gid)
        if row:
            row.source = item["source"]
            row.title = item["title"]
            row.agency = item["agency"]
            row.deadline = item["deadline"]
            row.url = item["url"]
            row.fit_score = item["fit_score"]
            row.est_cash_benefit = item["est_cash_benefit"]
            row.tax_treatment = item["tax_treatment"]
            row.min_tax_exempt = item["min_tax_exempt"]
            row.summary = item["summary"]
            row.apply_to_sim = apply_flag
        else:
            db.add(
                GrantMatched(
                    grant_id=gid,
                    source=item["source"],
                    title=item["title"],
                    agency=item["agency"],
                    deadline=item["deadline"],
                    url=item["url"],
                    fit_score=item["fit_score"],
                    est_cash_benefit=item["est_cash_benefit"],
                    tax_treatment=item["tax_treatment"],
                    min_tax_exempt=item["min_tax_exempt"],
                    summary=item["summary"],
                    apply_to_sim=apply_flag,
                )
            )

    now_iso = datetime.now(timezone.utc).isoformat()
    status_line = f"맞춤 공고 {len(ranked)}건" + (" · 절세AI 검증 완료" if ai_verified else "")
    _upsert_cfg(db, "grants_last_sync_at", now_iso)
    _upsert_cfg(db, "grants_last_sync_status", status_line)
    _upsert_cfg(db, "grants_last_sync_ai_verified", "true" if ai_verified else "false")
    _upsert_cfg(db, "grants_detail_json", json.dumps(detail_map, ensure_ascii=False))
    db.commit()

    updated = [
        serialize_grant(g, detail_map)
        for g in db.query(GrantMatched).order_by(GrantMatched.fit_score.desc()).all()
    ]
    return {
        "grants": updated,
        "grantSyncMeta": get_grant_sync_meta(db),
        "syncedCount": len(updated),
        "liveCount": len(live_items),
        "aiVerified": ai_verified,
    }
