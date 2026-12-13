"""Multi-provider JeolseAI router (Gemini / OpenAI / Claude / Custom) with built-in deterministic fallback."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import get_settings


def _builtin_jeolse_answer(question: str, context: dict[str, Any] | None = None) -> str:
    q = (question or "").lower()
    ctx = context or {}
    company = ctx.get("company", "(주)퍼펙트텍")
    rev = int(ctx.get("revenue", 0) or 0)
    op_profit = int(ctx.get("opProfit", 0) or 0)
    vat = int(ctx.get("estVat", 0) or 0)
    net = int(ctx.get("netProfit", 0) or 0)

    if any(k in q for k in ["매출", "이익", "손익", "부가세", "재무", "현재", "조회"]):
        return (
            f"**{company} 현재 집계 요약**\n"
            f"• 매출액: {rev:,}원\n"
            f"• 영업이익: {op_profit:,}원\n"
            f"• 예상 부가가치세: {vat:,}원\n"
            f"• 예상 세후 순이익: {net:,}원\n\n"
            "세부 전표 목록은 대시보드 KPI 카드를 클릭해 우측 상세 창에서 바로 확인하실 수 있습니다."
        )
    if any(k in q for k in ["접대비", "차량", "승용차", "한도", "조정"]):
        return (
            "**주요 세무조정 한도 산식**\n"
            "• **접대비**: 중소기업 연 3,600만(일반 1,200만) + 매출 구간별 추가한도(100억↓ 0.3%, ~500억 0.2%, 500억↑ 0.03%)\n"
            "• **업무용 승용차**: 운행기록부 미작성 시 대당 연 1,500만 원 / 작성 시 감가상각 대당 연 800만 원 + 업무사용비율"
        )
    if any(k in q for k in ["보너스", "상여", "급여", "4대보험", "국민연금"]):
        return (
            "**급여·보너스 절세 계산 기준**\n"
            "• **국민연금**: 비과세 식대(월 20만) 제외 과세급여 기준 상·하한 내 4.5% (연말 상여는 12개월 분할 환산)\n"
            "• **법인 대표이사**: 고용·산재보험 제외 / **개인사업자 대표**: 본인 급여·상여 필요경비 불산입"
        )
    return (
        "**절세AI 안내**\n"
        "• **메뉴**: 경영 대시보드 · 매입·매출·비용 · 급여·보너스 · 지원사업 매칭 · 세율·4대보험 · 환경설정\n"
        "• 질문 예시: `현재 손익 요약 알려줘`, `접대비와 차량 한도 계산식은?`, `연말 보너스 절세 원리`\n"
        "• 환경설정에서 Gemini/OpenAI/Claude API 키를 등록하면 외부 AI 모델과 연동됩니다."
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
        model = model_override or "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        resp = await client.post(
            url,
            json={
                "systemInstruction": {"parts": [{"text": sys_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": 0.2},
            },
        )
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        return f"Gemini ({model})", text

    if provider == "claude":
        model = model_override or "claude-sonnet-4-20250514"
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
        text = resp.json()["content"][0]["text"]
        return f"Claude ({model})", text

    endpoint = _validate_custom_endpoint(endpoint_override or "https://api.openai.com/v1/chat/completions")
    model = model_override or "gpt-4.1-mini"
    resp = await client.post(
        endpoint,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
        },
    )
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"]["content"]
    return f"{provider.upper()} ({model})", text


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

    candidates: list[tuple[str, str, bool]] = [
        (primary_provider, str(rt.get("model") or settings.ai_model or "").strip(), False)
    ]
    if fallback_provider and fallback_provider != primary_provider:
        candidates.append((fallback_provider, str(rt.get("fallbackModel") or "").strip(), True))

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
    user_prompt = f"[현재 시스템 컨텍스트]\n{context or {}}\n\n[사용자 질문]\n{question}"
    endpoint_override = str(rt.get("endpoint") or settings.ai_endpoint or "").strip()

    last_exc: Exception | None = None
    async with httpx.AsyncClient(timeout=20.0) as client:
        for prov, mod, is_fb, api_key in active_candidates:
            try:
                source, text = await _call_single_provider(
                    client, prov, api_key, mod, endpoint_override, sys_prompt, user_prompt
                )
                if is_fb:
                    source = f"{source} [폴백]"
                return {"source": source, "answer": text}
            except Exception as exc:
                last_exc = exc

    fallback = _builtin_jeolse_answer(question, context)
    err_name = type(last_exc).__name__ if last_exc else "Error"
    return {"source": "절세AI 내장 엔진 (API 폴백)", "answer": f"[외부 API 연결 fallback: {err_name}]\n\n{fallback}"}
