"""Multi-provider JeolseAI router (Gemini / OpenAI / Claude / Custom) with built-in deterministic fallback."""

from __future__ import annotations

import json
import logging
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "claude": "claude-sonnet-4-20250514",
    "openai": "gpt-4.1-mini",
    "custom": "gpt-4.1-mini",
}


def _extract_http_error_detail(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        status_code = exc.response.status_code
        msg = ""
        try:
            payload = exc.response.json()
            if isinstance(payload, dict):
                err_obj = payload.get("error")
                if isinstance(err_obj, dict):
                    msg = str(err_obj.get("message") or err_obj.get("status") or "").strip()
                elif err_obj:
                    msg = str(err_obj).strip()
                if not msg:
                    msg = str(payload.get("detail") or payload.get("message") or "").strip()
        except Exception:
            msg = ""
        if not msg:
            msg = (exc.response.text or "").strip().replace("\n", " ")[:140]
        return f"HTTP {status_code} ({msg})" if msg else f"HTTP {status_code}"
    if isinstance(exc, httpx.ReadTimeout):
        return "ReadTimeout (60초 초과 — 모델명 또는 네트워크 응답 지연 확인 필요)"
    if isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
        return f"{type(exc).__name__} (외부 AI API 서버 연결 불가)"
    return f"{type(exc).__name__}: {str(exc)[:120]}"


def _builtin_jeolse_answer(question: str, context: dict[str, Any] | None = None) -> str:
    q = (question or "").lower()
    ctx = context or {}
    company = ctx.get("company", "(주)퍼펙트텍")
    rev = int(ctx.get("revenue", 0) or 0)
    op_profit = int(ctx.get("opProfit", 0) or 0)
    vat = int(ctx.get("estVat", 0) or 0)
    net = int(ctx.get("netProfit", 0) or 0)
    biz_type = str(ctx.get("bizType") or "CORP").upper()
    is_sme = bool(ctx.get("isSme", True))
    active_rates = ctx.get("activeRates") or []
    draft_rates = ctx.get("draftRates") or []
    grants = ctx.get("grants") or []
    report = ctx.get("report") or {}

    if any(k in q for k in ["접대비", "차량", "승용차", "한도", "조정"]):
        return (
            "**주요 세무조정 한도 산식**\n"
            "• **접대비(기업업무추진비)**: 중소기업 연 3,600만(일반 1,200만) + 매출 구간별 추가한도(100억↓ 0.3%, ~500억 0.2%, 500억↑ 0.03%)\n"
            "• **업무용 승용차**: 운행기록부 미작성 시 대당 연 1,500만 원 / 작성 시 감가상각 대당 연 800만 원 + 업무사용비율"
        )
    if any(k in q for k in ["보너스", "상여", "급여", "국민연금"]) or (
        "4대보험" in q and not any(k in q for k in ["세율", "개정", "초안"])
    ):
        return (
            "**급여·보너스 절세 계산 기준**\n"
            "• **국민연금**: 비과세 식대(월 20만) 제외 과세급여 기준 상·하한 내 4.5% (연말 상여는 12개월 분할 환산)\n"
            "• **법인 대표이사**: 고용·산재보험 제외 / **개인사업자 대표**: 본인 급여·상여 필요경비 불산입"
        )
    if any(k in q for k in ["법인세", "법인률", "세율", "소득세", "부가세율", "과세표준", "중소기업", "개정", "초안"]):
        lines = [
            "**2026년 한국 중소기업 법인세·세율 분석**",
            f"• **현재 사업자 설정**: {company} ({'법인사업자' if biz_type == 'CORP' else '개인사업자'} · {'중소기업 해당' if is_sme else '일반기업'}, 조회기간 영업이익 {op_profit:,}원)",
            "• **법인세 과세표준 구간별 세율**: 2억 원 이하 **9%** / 2억 초과~200억 이하 **19%** / 200억 초과~3,000억 이하 **21%** / 3,000억 초과 **24%**",
            "• **부가·최저한세**: 법인지방소득세는 산출법인세의 **10%** 별도 과세, 중소기업 최저한세율은 과세표준의 **7%** 적용",
        ]
        if active_rates:
            rate_preview = ", ".join(
                f"{r.get('cat', '')}({r.get('val', '')})" for r in active_rates[:4] if isinstance(r, dict)
            )
            lines.append(f"• **시스템 적용 세율·4대보험 ({len(active_rates)}건)**: {rate_preview}")
        if draft_rates:
            draft_preview = ", ".join(
                f"{r.get('cat', '')}({r.get('val', '')})" for r in draft_rates[:3] if isinstance(r, dict)
            )
            lines.append(f"• **승인 대기 개정 초안 ({len(draft_rates)}건)**: {draft_preview}")
        lines.append("• **절세 포인트**: 과세표준 2억 원 초과 직전 구간은 임직원 성과급·손금 인정 비용 집행으로 **19% → 9%** 구간 완화 효과를 기대할 수 있습니다.")
        return "\n".join(lines)
    if any(k in q for k in ["지원사업", "보조금", "지원금", "r&d", "매칭"]):
        if grants:
            top_lines = "\n".join(
                f"• **{g.get('title', '')}** ({g.get('agency', '')}, 마감 {g.get('deadline', '-')}, 예상혜택 {int(g.get('benefit', 0) or 0):,}원, {'시뮬 반영중' if g.get('apply') else '미반영'})"
                for g in grants[:5]
                if isinstance(g, dict)
            )
            return f"**매칭된 지원사업 요약 ({len(grants)}건)**\n{top_lines}\n\n`지원사업` 메뉴에서 시뮬레이션 반영 여부를 토글할 수 있습니다."
        return "**지원사업 안내**\n• `지원사업` 메뉴에서 R&D·고용·정책자금 매칭 목록과 세액감면 반영 여부를 확인할 수 있습니다."
    if any(k in q for k in ["용어", "손금", "익금", "부채비율", "자산총계", "계산식"]):
        assets = int(report.get("assets", 0) or 0)
        liabilities = int(report.get("liabilities", 0) or 0)
        equity = int(report.get("equity", 0) or 0)
        debt_ratio = (liabilities / equity * 100.0) if equity > 0 else 0.0
        extra = (
            f"\n• **현재 재무제표 수치**: 자산총계 {assets:,}원 · 부채총계 {liabilities:,}원 · 자본총계 {equity:,}원 (부채비율 {debt_ratio:.1f}%)"
            if assets or liabilities or equity
            else ""
        )
        return (
            "**핵심 세무·재무 용어 및 계산식**\n"
            "• **손금불산입**: 회계상 비용이지만 세법상 한도 초과(접대비·업무용차 등)로 과세소득에 가산하는 조정\n"
            "• **익금산입**: 회계상 수익이 아니나 세법상 과세소득에 포함하는 조정\n"
            "• **자산총계 / 부채비율**: `자산총계 = 부채총계 + 자본총계`, `부채비율 = (부채총계 ÷ 자본총계) × 100`\n"
            "• **법인세**: 과세표준 구간별 누진세율(9%~24%) 적용 후 공제·감면 반영 (중소기업 최저한세 7% 하한)"
            f"{extra}"
        )
    if any(k in q for k in ["메뉴", "사용법", "사용방법", "영수증", "csv", "엑셀"]):
        return (
            "**절세미인 메뉴·사용방법 안내**\n"
            "• **경영 대시보드**: 기간(월/분기/반기/연간)별 KPI 카드 클릭 시 우측 슬라이드에서 상세 전표 및 재무보고서 조회\n"
            "• **매입·매출·비용**: `+ 전표 입력` 또는 `CSV·엑셀 자료 입력`(국세청·법인카드·은행 내역 일괄 업로드)\n"
            "• **급여·보너스**: 임직원 클릭으로 비과세·개인별 보너스·입/퇴사월 관리 및 월별 전표·연간 결산 반영\n"
            "• **환경설정**: 회사 프로필, AI API 키/모델 연결 테스트, 계정 관리 및 DB 백업"
        )
    if any(k in q for k in ["매출", "이익", "손익", "부가세", "재무", "현재", "조회"]):
        return (
            f"**{company} 현재 집계 요약**\n"
            f"• 매출액: {rev:,}원\n"
            f"• 영업이익: {op_profit:,}원\n"
            f"• 예상 부가가치세: {vat:,}원\n"
            f"• 예상 세후 순이익: {net:,}원\n\n"
            "세부 전표 목록은 대시보드 KPI 카드를 클릭해 우측 상세 창에서 바로 확인하실 수 있습니다."
        )
    return (
        "**절세AI 안내**\n"
        "• **메뉴**: 경영 대시보드 · 매입·매출·비용 · 급여·보너스 · 지원사업 매칭 · 세율·4대보험 · 환경설정\n"
        "• 질문 예시: `현재 손익 요약 알려줘`, `올해 중소기업 법인률 분석해줘`, `접대비와 차량 한도 계산식은?`, `연말 보너스 절세 원리`\n"
        "• 환경설정에서 Gemini/OpenAI/Claude API 키를 저장하면 외부 AI 모델과 연동됩니다."
    )


def _validate_custom_endpoint(endpoint: str) -> str:
    parsed = urlparse(endpoint.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host:
        raise ValueError("Unsupported AI endpoint URL")
    if host.startswith("169.254.") or host in {"metadata.google.internal", "metadata"}:
        raise ValueError("Blocked cloud metadata endpoint")
    return endpoint.strip()


def _resolve_api_key(provider: str, keys: dict[str, Any], settings: Any) -> str:
    return str(
        keys.get(provider)
        or {
            "gemini": settings.gemini_api_key,
            "openai": settings.openai_api_key,
            "claude": settings.claude_api_key,
            "custom": settings.custom_api_key,
        }.get(provider, "")
        or ""
    ).strip()


def _extract_gemini_text(payload: dict[str, Any]) -> str:
    candidates = payload.get("candidates") or []
    if not candidates:
        raise ValueError("Empty Gemini candidates")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    non_thought = [
        str(p.get("text") or "").strip()
        for p in parts
        if isinstance(p, dict) and p.get("thought") is not True and p.get("text")
    ]
    if non_thought:
        return "\n".join(non_thought)
    fallback_parts = [
        str(p.get("text") or "").strip()
        for p in parts
        if isinstance(p, dict) and p.get("text")
    ]
    if fallback_parts:
        return "\n".join(fallback_parts)
    raise ValueError("Empty Gemini response text")


async def _call_single_provider(
    client: httpx.AsyncClient,
    provider: str,
    api_key: str,
    model_override: str,
    endpoint_override: str,
    sys_prompt: str,
    user_prompt: str,
) -> tuple[str, str]:
    if provider == "gemini":
        model = model_override or DEFAULT_MODELS["gemini"]
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        resp = await client.post(
            url,
            json={
                "systemInstruction": {"parts": [{"text": sys_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            },
        )
        resp.raise_for_status()
        text = _extract_gemini_text(resp.json())
        return f"Gemini ({model})", text

    if provider == "claude":
        model = model_override or DEFAULT_MODELS["claude"]
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": 900,
                "system": sys_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            },
        )
        resp.raise_for_status()
        blocks = resp.json().get("content") or []
        texts = [str(b.get("text") or "").strip() for b in blocks if isinstance(b, dict) and b.get("text")]
        if not texts:
            raise ValueError("Empty Claude response text")
        return f"Claude ({model})", "\n".join(texts)

    endpoint = _validate_custom_endpoint(endpoint_override or "https://api.openai.com/v1/chat/completions")
    model = model_override or DEFAULT_MODELS["openai"]
    resp = await client.post(
        endpoint,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
        },
    )
    resp.raise_for_status()
    choices = resp.json().get("choices") or []
    raw_content = ((choices[0].get("message") or {}).get("content") if choices else "") or ""
    if isinstance(raw_content, list):
        parts = [
            str(b.get("text") or "").strip()
            for b in raw_content
            if isinstance(b, dict) and b.get("text")
        ]
        text = "\n".join(p for p in parts if p).strip()
    else:
        text = str(raw_content).strip()
    if not text:
        raise ValueError("Empty OpenAI response text")
    return f"{provider.upper()} ({model})", text


async def test_jeolse_ai_connection(runtime_ai: dict[str, Any] | None = None) -> dict[str, Any]:
    settings = get_settings()
    rt = runtime_ai or {}
    keys = rt.get("keys") or {}
    provider = str(rt.get("provider") or settings.ai_default_provider or "gemini").lower()
    model_override = str(rt.get("model") or settings.ai_model or "").strip()
    effective_model = model_override or DEFAULT_MODELS.get(provider, "gpt-4.1-mini")
    endpoint_override = str(rt.get("endpoint") or settings.ai_endpoint or "").strip()
    api_key = _resolve_api_key(provider, keys, settings)

    if not api_key:
        return {
            "ok": False,
            "provider": provider,
            "model": effective_model,
            "latencyMs": 0,
            "message": f"{provider.upper()} API 키가 등록되어 있지 않습니다.",
        }

    started = time.perf_counter()
    timeout = httpx.Timeout(connect=10.0, read=25.0, write=10.0, pool=10.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            source, _ = await _call_single_provider(
                client,
                provider,
                api_key,
                model_override,
                endpoint_override,
                "You are a connectivity checker.",
                "Reply OK.",
            )
        ms = int((time.perf_counter() - started) * 1000)
        return {
            "ok": True,
            "provider": provider,
            "model": effective_model,
            "source": source,
            "latencyMs": ms,
            "message": f"{source} 연결 정상 ({ms}ms)",
        }
    except Exception as exc:
        ms = int((time.perf_counter() - started) * 1000)
        detail = _extract_http_error_detail(exc)
        return {
            "ok": False,
            "provider": provider,
            "model": effective_model,
            "latencyMs": ms,
            "message": f"{provider.upper()} ({effective_model}) 연결 실패: {detail}",
        }


async def answer_jeolse_ai(
    question: str,
    context: dict[str, Any] | None = None,
    runtime_ai: dict[str, Any] | None = None,
) -> dict[str, str]:
    settings = get_settings()
    rt = runtime_ai or {}
    keys = rt.get("keys") or {}
    primary_provider = str(rt.get("provider") or settings.ai_default_provider or "gemini").lower()
    fallback_provider = str(rt.get("fallback") or settings.ai_fallback_provider or "").lower()

    primary_model = str(rt.get("model") or settings.ai_model or "").strip()
    fallback_model = str(rt.get("fallbackModel") or "").strip()
    candidates: list[tuple[str, str, bool]] = [(primary_provider, primary_model, False)]
    if fallback_provider and (
        fallback_provider != primary_provider or (fallback_model and fallback_model != primary_model)
    ):
        candidates.append((fallback_provider, fallback_model, True))

    active_candidates = [
        (prov, mod, is_fb, _resolve_api_key(prov, keys, settings))
        for prov, mod, is_fb in candidates
    ]
    active_candidates = [c for c in active_candidates if c[3]]

    if not active_candidates:
        return {"source": "절세AI 내장 엔진", "answer": _builtin_jeolse_answer(question, context)}

    sys_prompt = (
        "당신은 한국 중소기업·자영업자 관리회계 솔루션 '절세미인'의 세무·회계 AI 어시스턴트 '절세AI'입니다. "
        "제공된 실시간 재무/세무 컨텍스트를 근거로 한국어로 간결하고 정확하게 답변하세요."
    )
    compact_ctx = json.dumps(context or {}, ensure_ascii=False)[:8000]
    user_prompt = f"[현재 시스템 컨텍스트]\n{compact_ctx}\n\n[사용자 질문]\n{question}"
    endpoint_override = str(rt.get("endpoint") or settings.ai_endpoint or "").strip()

    last_exc: Exception | None = None
    timeout = httpx.Timeout(connect=10.0, read=60.0, write=15.0, pool=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        for prov, mod, is_fb, api_key in active_candidates:
            try:
                source, text = await _call_single_provider(
                    client, prov, api_key, mod, endpoint_override, sys_prompt, user_prompt
                )
                if is_fb:
                    source = f"{source} [폴백]"
                logger.info("JeolseAI answered via %s", source)
                return {"source": source, "answer": text}
            except Exception as exc:
                last_exc = exc
                logger.warning("JeolseAI candidate %s (%s) failed: %s", prov, mod or "default", _extract_http_error_detail(exc))

    fallback = _builtin_jeolse_answer(question, context)
    detail = _extract_http_error_detail(last_exc) if last_exc else "Unknown error"
    return {"source": "절세AI 내장 엔진 (API 폴백)", "answer": f"[외부 API 연결 실패: {detail}]\n\n{fallback}"}
