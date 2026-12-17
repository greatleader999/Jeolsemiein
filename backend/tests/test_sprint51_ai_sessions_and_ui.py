"""Sprint 5-1 Tests: User-scoped persistent AI chat sessions, search, pin/rename/delete & isolation."""

from __future__ import annotations

import sys
from pathlib import Path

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


def test_sprint51_ai_chat_sessions_crud_search_pin_and_user_isolation(monkeypatch):
    """Verify persistent user-scoped JeolseAI chat sessions, full-text search, pin/rename/delete, and user isolation."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            # 1. Create two saved chat sessions
            s1 = client.post(
                "/api/ai/sessions",
                json={
                    "messages": [
                        {"role": "user", "text": "2026년 4분기 영업이익률 요약해줘"},
                        {"role": "assistant", "text": "매출총이익과 판관비를 반영한 4분기 원가 분석 결과입니다."},
                    ]
                },
            )
            assert s1.status_code == 200
            d1 = s1.json()["session"]
            assert d1["title"].startswith("2026년 4분기 영업이익률")
            assert d1["messageCount"] == 2

            s2 = client.post(
                "/api/ai/sessions",
                json={
                    "title": "PLM ECO 영향 점검",
                    "messages": [
                        {"role": "user", "text": "ECO-2026-041 자재 영향은?"},
                        {"role": "assistant", "text": "RAW-MCU-03 단가 변동 반영이 필요합니다."},
                    ],
                },
            )
            assert s2.status_code == 200
            d2 = s2.json()["session"]

            # 2. Search across both title and message text
            by_title = client.get("/api/ai/sessions", params={"q": "ECO"}).json()["sessions"]
            assert [x["id"] for x in by_title] == [d2["id"]]

            by_body = client.get("/api/ai/sessions", params={"q": "원가 분석"}).json()["sessions"]
            assert [x["id"] for x in by_body] == [d1["id"]]

            # 3. Pin s1 and rename it -> verify pinned sorts before unpinned s2
            upd = client.put(
                f"/api/ai/sessions/{d1['id']}",
                json={
                    "isPinned": True,
                    "title": "연말 결산 핵심 분석",
                    "messages": d1["messages"] + [{"role": "user", "text": "법인세도 확인해줘"}],
                },
            )
            assert upd.status_code == 200
            assert upd.json()["session"]["isPinned"] is True
            assert upd.json()["session"]["title"] == "연말 결산 핵심 분석"
            assert upd.json()["session"]["messageCount"] == 3

            ordered = client.get("/api/ai/sessions").json()["sessions"]
            assert ordered[0]["id"] == d1["id"]

            # 4. User isolation: another user cannot read, rename, or delete admin's sessions
            u2 = client.post(
                "/api/auth/users",
                json={
                    "email": "chat_user2@jeolsemiein.local",
                    "name": "대화사용자2",
                    "password": "Password123!",
                    "role": "회계담당",
                    "kind": "사내",
                    "accessLevel": "USER",
                    "permissions": ["dashboard", "ai_chat"],
                },
            )
            assert u2.status_code == 200
            client.post("/api/auth/logout")
            assert client.post("/api/auth/login", json={"email": "chat_user2@jeolsemiein.local", "password": "Password123!"}).status_code == 200

            assert client.get("/api/ai/sessions").json()["sessions"] == []
            assert client.get(f"/api/ai/sessions/{d1['id']}").status_code == 404
            assert client.put(f"/api/ai/sessions/{d1['id']}", json={"title": "탈취"}).status_code == 404
            assert client.delete(f"/api/ai/sessions/{d1['id']}").status_code == 404

            # 5. Re-login as admin -> persistence intact -> delete s2
            client.post("/api/auth/logout")
            _login_admin(client)
            got1 = client.get(f"/api/ai/sessions/{d1['id']}")
            assert got1.status_code == 200
            assert len(got1.json()["session"]["messages"]) == 3

            del2 = client.delete(f"/api/ai/sessions/{d2['id']}")
            assert del2.status_code == 200
            assert client.get(f"/api/ai/sessions/{d2['id']}").status_code == 404
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
