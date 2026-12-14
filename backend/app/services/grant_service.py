"""Weekly automatic & on-demand government / local-gov grant matching engine."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.models import CompanyConfig, GrantMatched, MasterEmployee, TxLedger

logger = logging.getLogger(__name__)

BIZINFO_API_URL = "https://www.bizinfo.go.kr/uss/rss/bizinfoApi.do"
BIZINFO_RSS_URL = "https://www.bizinfo.go.kr/web/lay1/bbs/S1T122C128/AS/74/rss.do"
DEFAULT_SYNC_INTERVAL_DAYS = 7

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


def _extract_industry_tags(business_code: str, certs: str) -> set[str]:
    text = f"{business_code} {certs}".lower()
    tags: set[str] = set()
    keyword_map = {
        "sw": ["소프트웨어", "sw", "saas", "플랫폼", "앱", "웹", "개발", "정보통신", "722000"],
        "ai": ["ai", "인공지능", "데이터", "클라우드", "빅데이터", "딥러닝", "머신러닝", "소프트웨어"],
        "it": ["it", "정보통신", "디지털", "ict", "시스템", "보안", "네트워크", "소프트웨어"],
        "mfg": ["제조", "공장", "기계", "부품", "반도체", "소재", "장비", "금속", "가공"],
        "commerce": ["도매", "소매", "유통", "이커머스", "전자상거래", "상점", "음식", "외식", "카페", "서비스"],
        "service": ["서비스", "컨설팅", "디자인", "마케팅", "교육", "콘텐츠", "전문"],
        "export": ["수출", "무역", "글로벌", "해외"],
        "rnd": ["연구", "r&d", "기업부설연구소", "연구개발전담부서", "기술개발", "특허"],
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


def build_company_grant_profile(db: Session) -> dict[str, Any]:
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    biz_type = str(cfg.get("biz_type") or "CORP").upper()
    is_sme = str(cfg.get("is_sme") or "true").lower() == "true"
    business_code = str(cfg.get("business_code") or "722000 (소프트웨어 개발)")
    certifications = str(cfg.get("certifications") or "중소기업, 벤처기업, 기업부설연구소")
    region = normalize_region(cfg.get("company_region") or "서울")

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
        for tx in db.query(TxLedger).filter(TxLedger.tx_type == "매출").all()
    )

    api_key = str(cfg.get("bizinfo_api_key") or os.environ.get("BIZINFO_API_KEY", "") or "").strip()
    return {
        "company_name": cfg.get("company_name", "(주)퍼펙트텍"),
        "biz_type": biz_type,
        "is_sme": is_sme,
        "business_code": business_code,
        "certifications": certifications,
        "region": region,
        "headcount": headcount,
        "youth_count": youth_count,
        "youth_ratio": youth_ratio,
        "annual_revenue": annual_revenue,
        "industry_tags": _extract_industry_tags(business_code, certifications),
        "cert_tags": _extract_cert_tags(certifications, is_sme, biz_type),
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
    if any(k in low for k in ["수출", "해외", "바우처", "글로벌"]):
        tags.add("export")
    if any(k in low for k in ["연구", "r&d", "기술개발", "특허"]):
        tags.add("rnd")
    if any(k in low for k in ["소상공인", "상점", "자영업", "유통", "서비스"]):
        tags.update({"commerce", "service"})
    if not tags:
        tags.update({"service", "it"})
    return tags


async def fetch_live_bizinfo_grants(api_key: str = "") -> tuple[list[dict[str, Any]], str]:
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
                    summary = _strip_html(str(row.get("bsnsSumryCn") or row.get("description") or title))[:220]
                    url = str(row.get("pblancUrl") or "https://www.bizinfo.go.kr").strip()
                    if url.startswith("/"):
                        url = f"https://www.bizinfo.go.kr{url}"
                    dl = _parse_deadline_str(str(row.get("reqstBeginEndDe") or row.get("reqstDt") or ""), today)
                    gid = str(row.get("pblancId") or "").strip() or (
                        "BIZ-" + hashlib.sha1(title.encode("utf-8")).hexdigest()[:10].upper()
                    )
                    region = _infer_region_from_text(f"{title} {agency} {summary}")
                    items.append(
                        {
                            "id": gid[:64],
                            "source": "기업마당(실시간)" if region == "전국" else region,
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
                            "is_live": True,
                        }
                    )
                if items:
                    return items, f"기업마당 OpenAPI 실시간 {len(items)}건 수집"

            rss_resp = await client.get(BIZINFO_RSS_URL)
            rss_resp.raise_for_status()
            root = ET.fromstring(rss_resp.text)
            for node in root.findall(".//item")[:25]:
                title = _strip_html(node.findtext("title") or "")
                if not title:
                    continue
                link = (node.findtext("link") or "https://www.bizinfo.go.kr").strip()
                desc = _strip_html(node.findtext("description") or title)[:220]
                author = _strip_html(node.findtext("author") or "기업마당") or "기업마당"
                region = _infer_region_from_text(f"{title} {author} {desc}")
                dl = _parse_deadline_str(desc, today)
                gid = "RSS-" + hashlib.sha1(title.encode("utf-8")).hexdigest()[:10].upper()
                items.append(
                    {
                        "id": gid,
                        "source": "기업마당(실시간)" if region == "전국" else region,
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
                        "is_live": True,
                    }
                )
            if items:
                return items, f"기업마당 공개 RSS 실시간 {len(items)}건 수집"
    except Exception as exc:
        logger.info("Bizinfo live feed unavailable, falling back to standard catalog: %s", type(exc).__name__)

    return [], "외부 피드 미응답 → 정부·지자체 표준 공고 풀 자동 매칭"


def _rolling_deadline(month: int, day: int, today: date) -> str:
    candidate = date(today.year, month, day)
    if candidate < today:
        candidate = date(today.year + 1, month, day)
    return candidate.isoformat()


def _build_standard_catalog(profile: dict[str, Any], today: date) -> list[dict[str, Any]]:
    region = profile["region"]
    youth_cnt = int(profile.get("youth_count") or 0)
    return [
        {
            "id": "BIZ-2026-1042",
            "source": "기업마당",
            "title": "청년일자리 도약장려금 (정규직 채용·유지)",
            "agency": "고용노동부",
            "deadline": _rolling_deadline(12, 31, today),
            "url": "https://www.bizinfo.go.kr",
            "region": "전국",
            "tags": {"sw", "ai", "it", "mfg", "service"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": max(7_200_000, min(youth_cnt or 2, 5) * 7_200_000),
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "만 15~34세 청년 정규직 채용·6개월 이상 고용 유지 시 인당 연간 최대 720만 원 인건비 지원",
            "requires_youth": True,
        },
        {
            "id": "KST-2026-0881",
            "source": "중기부·국세청",
            "title": "연구·인력개발비 세액공제 특례",
            "agency": "중소벤처기업부",
            "deadline": _rolling_deadline(12, 31, today),
            "url": "https://www.k-startup.go.kr",
            "region": "전국",
            "tags": {"rnd", "sw", "ai", "it", "mfg"},
            "required_certs": ["연구소", "벤처", "이노비즈"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 18_500_000,
            "treatment": "세액공제",
            "min_tax_exempt": "Y",
            "reason_hint": "기업부설연구소·전담부서 인건비·재료비의 25%를 법인세·소득세에서 직접 세액공제(최저한세 예외)",
        },
        {
            "id": "NIPA-2026-041",
            "source": "과기정통부",
            "title": "AI 바우처·클라우드 고성능 컴퓨팅 지원",
            "agency": "정보통신산업진흥원(NIPA)",
            "deadline": _rolling_deadline(11, 30, today),
            "url": "https://www.nipa.kr",
            "region": "전국",
            "tags": {"ai", "sw", "it"},
            "required_certs": ["중소기업", "벤처"],
            "biz_types": ["CORP"],
            "sme_only": True,
            "base_benefit": 25_000_000,
            "treatment": "비용절감 바우처",
            "min_tax_exempt": "N",
            "reason_hint": "AI 솔루션 도입 및 클라우드·GPU 인프라 비용 바우처 지원(자부담 20%)",
        },
        {
            "id": "MSS-2026-210",
            "source": "중기부",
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
        },
        {
            "id": "KOTRA-2026-119",
            "source": "산업부",
            "title": "수출바우처 해외진출·현지화 지원사업",
            "agency": "대한무역투자진흥공사(KOTRA)",
            "deadline": _rolling_deadline(9, 30, today),
            "url": "https://www.exportvoucher.com",
            "region": "전국",
            "tags": {"export", "sw", "mfg", "ai"},
            "required_certs": ["중소기업", "벤처"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 20_000_000,
            "treatment": "비용절감 바우처",
            "min_tax_exempt": "N",
            "reason_hint": "해외 마케팅·국제운송·해외규격인증 비용 바우처 지원(내수·수출 초보 기업 포함)",
        },
        {
            "id": "NTS-2026-501",
            "source": "국세청·고용부",
            "title": "통합고용세액공제 (청년·상시근로자 증가)",
            "agency": "기획재정부·국세청",
            "deadline": _rolling_deadline(12, 31, today),
            "url": "https://www.hometax.go.kr",
            "region": "전국",
            "tags": {"sw", "it", "mfg", "service", "commerce"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 14_500_000,
            "treatment": "세액공제",
            "min_tax_exempt": "N",
            "reason_hint": "상시근로자 증가 인원 1인당 최대 1,450만 원(청년·수도권 기준) 세액공제 및 2년 추가 공제",
            "requires_youth": True,
        },
        {
            "id": "SEMAS-2026-308",
            "source": "소진공",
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
            "reason_hint": "키오스크·배리어프리POS·SaaS ERP 도입비 최대 70% 보조(개인·소상공인 우대)",
        },
        {
            "id": "SBA-2026-312",
            "source": "서울시",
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
            "reason_hint": "서울 본점·사업장 소재 중소·벤처기업의 AI·클라우드 도입 비용 지원(자부담 20%)",
        },
        {
            "id": "GBSA-2026-415",
            "source": "경기도",
            "title": "경기도 중소기업 기술개발·사업화(R&D) 지원",
            "agency": "경기도경제과학진흥원",
            "deadline": _rolling_deadline(11, 25, today),
            "url": "https://www.egbiz.or.kr",
            "region": "경기",
            "tags": {"rnd", "sw", "ai", "mfg", "it"},
            "required_certs": ["중소기업", "연구소", "벤처"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 30_000_000,
            "treatment": "익금산입 지원금",
            "min_tax_exempt": "N",
            "reason_hint": "경기도 소재 기술집약 중소기업의 시제품 제작·지식재산권·성능인증 사업화 지원",
        },
        {
            "id": "BSN-2026-224",
            "source": "부산시",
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
            "reason_hint": "부산 소재 중소·소상공인의 디지털 전환, 마케팅 및 해외 판로 개척 비용 지원",
        },
        {
            "id": "ICN-2026-188",
            "source": "인천시",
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
        },
        {
            "id": f"LOC-{region}-2026-09",
            "source": region if region != "전국" else "지자체",
            "title": f"{region} 지자체 중소기업 육성자금 이차보전",
            "agency": f"{region}경제진흥원·신용보증재단",
            "deadline": _rolling_deadline(12, 15, today),
            "url": "https://www.bizinfo.go.kr",
            "region": region,
            "tags": {"sw", "ai", "it", "mfg", "commerce", "service"},
            "required_certs": ["중소기업"],
            "biz_types": ["CORP", "INDIVIDUAL"],
            "sme_only": True,
            "base_benefit": 9_000_000,
            "treatment": "비용절감(이자보전)",
            "min_tax_exempt": "N",
            "reason_hint": f"{region} 관내 중소기업·소상공인 운전자금 대출 이자 2.0~3.0%p 지자체 보전",
        },
    ]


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
    company_region = profile["region"]
    if item_region != "전국" and company_region != "전국" and item_region != company_region:
        return None

    if item.get("sme_only") and not profile["is_sme"]:
        return None

    allowed_biz = item.get("biz_types") or ["CORP", "INDIVIDUAL"]
    if profile["biz_type"] not in allowed_biz:
        return None

    score = 60
    reasons: list[str] = []

    if item_region == company_region and item_region != "전국":
        score += 12
        reasons.append(f"소재지({company_region}) 일치")
    elif item_region == "전국":
        score += 4

    tag_overlap = sorted(set(item.get("tags") or set()) & profile["industry_tags"])
    if tag_overlap:
        score += min(16, len(tag_overlap) * 6)
        reasons.append(f"업종 적합({profile['business_code'].split('(')[0].strip()})")

    req_certs = list(item.get("required_certs") or [])
    cert_overlap = [c for c in req_certs if c in profile["cert_tags"]]
    if cert_overlap:
        score += min(14, len(cert_overlap) * 6)
        reasons.append(f"보유 인증({', '.join(cert_overlap[:2])})")

    if item.get("requires_youth"):
        youth_ratio = float(profile.get("youth_ratio") or 0.0)
        youth_cnt = int(profile.get("youth_count") or 0)
        if youth_cnt > 0:
            score += 8 if youth_ratio >= 30 else 4
            reasons.append(f"청년 {youth_cnt}명({youth_ratio:.0f}%)")
        else:
            score -= 10

    if item.get("is_live"):
        score += 3

    fit_score = max(55, min(98, score))
    reason_prefix = " · ".join(reasons) if reasons else f"{profile['company_name']} 기본 요건 충족"
    summary_text = f"[{reason_prefix}] {item.get('reason_hint', '')}".strip()

    return {
        "grant_id": str(item["id"]),
        "source": str(item["source"]),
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
    }


def serialize_grant(g: GrantMatched) -> dict[str, Any]:
    return {
        "id": g.grant_id,
        "source": g.source,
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
    }


def get_grant_sync_meta(db: Session) -> dict[str, Any]:
    cfg = {c.key: c.value for c in db.query(CompanyConfig).all()}
    last_sync_at = str(cfg.get("grants_last_sync_at") or "").strip()
    last_status = str(cfg.get("grants_last_sync_status") or "초기 매칭 데이터 대기").strip()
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


async def sync_grants_for_company(db: Session, fetch_external: bool = True) -> dict[str, Any]:
    today = date.today()
    profile = build_company_grant_profile(db)

    live_items: list[dict[str, Any]] = []
    live_status = "정부·지자체 표준 공고 풀 자동 매칭"
    if fetch_external:
        live_items, live_status = await fetch_live_bizinfo_grants(profile.get("bizinfo_api_key", ""))

    standard_items = _build_standard_catalog(profile, today)
    scored_by_id: dict[str, dict[str, Any]] = {}
    for candidate in [*standard_items, *live_items]:
        scored = score_and_explain_grant(candidate, profile, today=today)
        if not scored:
            continue
        gid = scored["grant_id"]
        if gid not in scored_by_id or scored["fit_score"] > scored_by_id[gid]["fit_score"]:
            scored_by_id[gid] = scored

    ranked = sorted(scored_by_id.values(), key=lambda x: (-x["fit_score"], -x["est_cash_benefit"]))[:12]
    top_ids = {item["grant_id"] for item in ranked}

    existing_rows = {row.grant_id: row for row in db.query(GrantMatched).all()}
    preserved_apply = {gid: bool(row.apply_to_sim) for gid, row in existing_rows.items()}

    # Remove stale or out-of-region grants
    company_region = profile["region"]
    for gid, row in list(existing_rows.items()):
        if gid in top_ids:
            continue
        is_other_region = False
        for reg_key, aliases in REGION_ALIAS_MAP.items():
            if reg_key in {"전국", company_region}:
                continue
            if reg_key in row.source or any(a in row.title for a in aliases):
                is_other_region = True
                break
        if is_other_region or not row.apply_to_sim:
            db.delete(row)

    for idx, item in enumerate(ranked):
        gid = item["grant_id"]
        default_apply = idx < 2 and item["fit_score"] >= 80
        apply_flag = preserved_apply[gid] if gid in preserved_apply else default_apply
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
    status_line = f"{live_status} · {profile['region']}·{profile['business_code'].split('(')[0].strip()} 기준 {len(ranked)}건 매칭"
    _upsert_cfg(db, "grants_last_sync_at", now_iso)
    _upsert_cfg(db, "grants_last_sync_status", status_line)
    db.commit()

    updated = [
        serialize_grant(g)
        for g in db.query(GrantMatched).order_by(GrantMatched.fit_score.desc()).all()
    ]
    return {
        "grants": updated,
        "grantSyncMeta": get_grant_sync_meta(db),
        "syncedCount": len(updated),
        "liveCount": len(live_items),
    }
