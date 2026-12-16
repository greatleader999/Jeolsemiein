"""Sprint 4-4 tests: JeolseAI 360° Engine (Enterprise Pulse, Partner/Item/Employee 360°, 7 Missing Domains, RBAC & 6-Turn Memory)."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


def _login_admin(client: TestClient) -> None:
    res = client.post(
        "/api/auth/login",
        json={"email": "admin@jeolsemiein.local", "password": "jeolsemiein2026!"},
    )
    assert res.status_code == 200


def test_sprint44_jeolse_ai_360_pulse_entities_7domains_rbac_and_multiturn(monkeypatch):
    """Verify Enterprise Pulse, Partner/Item/Employee 360°, 7 missing ERP domains, RBAC isolation, and 6-turn native LLM memory."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine
    from app.services import llm_router

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1) Always-on Enterprise Pulse & Executive Briefing
            r_brief = client.post(
                "/api/ai/chat",
                json={"question": "오늘 전사 현황 브리핑과 가장 시급한 리스크 정리해줘", "context": {}},
            )
            assert r_brief.status_code == 200
            ans_b = r_brief.json()["answer"]
            assert "전사 통합 현황 브리핑" in ans_b
            assert "영업·채권" in ans_b
            assert "재고·DDMRP" in ans_b
            assert "데이터 입력점검" in ans_b

            # 2) Partner 360°
            r_ptn = client.post(
                "/api/ai/chat",
                json={"question": "(주)한빛솔루션 거래처 현황과 여신한도 알려줘", "context": {}},
            )
            assert r_ptn.status_code == 200
            ans_p = r_ptn.json()["answer"]
            assert "거래처 360° 통합 현황" in ans_p
            assert "한빛솔루션" in ans_p
            assert "영업·수주" in ans_p

            # 3) Item 360°
            r_itm = client.post(
                "/api/ai/chat",
                json={"question": "PRD-CTRL-01 품목 재고와 수주·원가 현황 알려줘", "context": {}},
            )
            assert r_itm.status_code == 200
            ans_i = r_itm.json()["answer"]
            assert "품목 360° 통합 현황" in ans_i
            assert "PRD-CTRL-01" in ans_i
            assert "현재고" in ans_i

            # 4) Employee 360° (Admin has access)
            r_emp = client.post(
                "/api/ai/chat",
                json={"question": "임직원 급여 인원 현황 알려줘", "context": {}},
            )
            assert r_emp.status_code == 200
            assert "임직원 · 급여 360° 현황" in r_emp.json()["answer"]

            # Create a period lock record so period-lock search & AI check both have a real DB row
            lock_res = client.post(
                "/api/mdm/period-locks",
                json={"periodYm": "2026-11", "locked": True, "note": "11월 결산 마감"},
            )
            assert lock_res.status_code == 200

            # 5) 7 Missing Domains AI queries + Global Search RBAC coverage
            domain_prompts = [
                ("반품 현황 알려줘", "반품"),
                ("재고실사 차이 현황 알려줘", "재고실사"),
                ("외주 임가공 발주 현황 알려줘", "외주"),
                ("월마감 기간잠금 현황 알려줘", "월마감"),
                ("적용 중인 기준환율 알려줘", "기준환율"),
                ("공급사 계약단가표 현황 알려줘", "계약단가표"),
                ("계측기 검교정 현황 알려줘", "계측기"),
                ("PLM 동기화 outbox 현황 알려줘", "PLM"),
                ("현재 누락되거나 오류가 있는 입력점검 항목 알려줘", "입력점검"),
            ]
            for q_txt, expected_word in domain_prompts:
                res = client.post("/api/ai/chat", json={"question": q_txt, "context": {}})
                assert res.status_code == 200, q_txt
                assert expected_word in res.json()["answer"], (q_txt, res.json()["answer"])

            # Verify /api/search indexes gauges, fx rates, period locks cleanly for admin
            assert any(r["domain"] == "quality" for r in client.get("/api/search?q=계측기").json()["results"])
            assert any(r["domain"] == "mdm" for r in client.get("/api/search?q=환율").json()["results"])
            assert any(r["domain"] == "mdm" for r in client.get("/api/search?q=월마감").json()["results"])

            # 6) Follow-up anaphora carryover across 6-turn history (without repeating company name)
            history_5turns = [
                {"role": "user", "text": "(주)한빛솔루션 거래처 정보 봐줘"},
                {"role": "assistant", "text": "CUS-001 (주)한빛솔루션 현황입니다."},
                {"role": "user", "text": "여신한도는 얼마야?"},
                {"role": "assistant", "text": "여신한도 50,000,000원입니다."},
                {"role": "user", "text": "고마워"},
                {"role": "assistant", "text": "추가 질문 있으시면 말씀해 주세요."},
            ]
            r_follow = client.post(
                "/api/ai/chat",
                json={
                    "question": "그 거래처 미수금하고 AS 이력 다시 알려줘",
                    "history": history_5turns,
                    "context": {},
                },
            )
            assert r_follow.status_code == 200
            ans_f = r_follow.json()["answer"]
            assert "한빛솔루션" in ans_f
            assert "CUS-001" in ans_f
            assert "대화 맥락 자동 연결" in ans_f

            # 7) Native 6-turn array transmission to external LLM providers (OpenAI & Gemini)
            captured_bodies: list[tuple[str, dict]] = []

            class _FakeClient:
                async def __aenter__(self):
                    return self

                async def __aexit__(self, exc_type, exc, tb):
                    return False

                async def post(self, url, **kwargs):
                    body = kwargs.get("json") or {}
                    captured_bodies.append((url, body))
                    req = httpx.Request("POST", url)
                    if "openai.com" in url:
                        assert "temperature" not in body
                        return httpx.Response(
                            200,
                            request=req,
                            json={"choices": [{"message": {"content": "OpenAI 6-turn OK"}}]},
                        )
                    assert "generationConfig" not in body
                    return httpx.Response(
                        200,
                        request=req,
                        json={"candidates": [{"content": {"parts": [{"text": "Gemini 6-turn OK"}]}}]},
                    )

            monkeypatch.setattr(llm_router.httpx, "AsyncClient", lambda *a, **kw: _FakeClient())
            six_turn_hist = [
                {"role": "user" if i % 2 == 0 else "assistant", "text": f"턴 {i // 2 + 1} 내용"}
                for i in range(12)
            ]
            r_oai = client.post(
                "/api/ai/chat",
                json={
                    "question": "이어서 요약해줘",
                    "history": six_turn_hist,
                    "aiConfig": {"provider": "openai", "model": "gpt-6-luna", "keys": {"openai": "sk-test-key"}},
                },
            )
            assert r_oai.status_code == 200
            assert r_oai.json()["answer"] == "OpenAI 6-turn OK"
            _, oai_body = captured_bodies[-1]
            # 1 system + 12 history turns + 1 current user = 14 messages
            assert len(oai_body["messages"]) == 14
            assert oai_body["messages"][1]["content"] == "턴 1 내용"

            r_gem = client.post(
                "/api/ai/chat",
                json={
                    "question": "이어서 요약해줘",
                    "history": six_turn_hist,
                    "aiConfig": {"provider": "gemini", "model": "gemini-4-hydrogen", "keys": {"gemini": "AIza-test-key"}},
                },
            )
            assert r_gem.status_code == 200
            _, gem_body = captured_bodies[-1]
            # 12 history turns + 1 current user = 13 contents, model role mapped cleanly
            assert len(gem_body["contents"]) == 13
            assert gem_body["contents"][1]["role"] == "model"

            # 8) RBAC Isolation: non-admin user WITHOUT payroll permission cannot extract Employee 360° data
            mk_u = client.post(
                "/api/auth/users",
                json={
                    "email": "sales_only_44@jeolsemiein.local",
                    "name": "영업전용",
                    "role": "영업 사원",
                    "kind": "사내",
                    "password": "user1234!",
                    "accessLevel": "USER",
                    "permissions": ["sales_view", "ai_chat"],
                },
            )
            assert mk_u.status_code == 200
            assert (
                client.post(
                    "/api/auth/login",
                    json={"email": "sales_only_44@jeolsemiein.local", "password": "user1234!"},
                ).status_code
                == 200
            )
            r_denied_hr = client.post(
                "/api/ai/chat",
                json={"question": "임직원 급여 인원 현황 알려줘", "context": {}},
            )
            assert r_denied_hr.status_code == 200
            assert "임직원 · 급여 360° 현황" not in r_denied_hr.json()["answer"]
            assert "월 기본급 합계" not in r_denied_hr.json()["answer"]
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
