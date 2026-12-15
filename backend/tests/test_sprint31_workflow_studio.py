"""Sprint 3-1 tests: Visual Workflow Studio Blueprint CRUD + Live Case Process Mutations."""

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


def test_sprint31_blueprint_studio_lifecycle_and_validation(monkeypatch):
    """Verify directory, draft/cycle/409 checks, publish + assignee_ids, retire, and delete guards."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)

            dir_res = client.get("/api/workflow/directory")
            assert dir_res.status_code == 200
            users = dir_res.json()["users"]
            assert len(users) >= 1
            target_uid = users[-1]["id"]
            target_uname = users[-1]["name"]

            # 1) Create draft blueprint (not published yet)
            create_res = client.post(
                "/api/workflow/blueprints",
                json={
                    "code": "ST-01",
                    "category": "ERP",
                    "name": "스튜디오 테스트 결재선",
                    "description": "드래그앤드롭 스튜디오 테스트",
                    "publishNow": False,
                    "nodes": [
                        {
                            "key": "step_1",
                            "title": "1차 기술검토",
                            "role": "검토자",
                            "dept": "설계",
                            "type": "REVIEW",
                            "after": [],
                            "sla_hours": 16,
                            "system": "JEOLSEMIEIN",
                        },
                        {
                            "key": "step_2",
                            "title": "최종 승인",
                            "role": "대표자",
                            "dept": "경영",
                            "type": "APPROVE",
                            "after": ["step_1"],
                            "sla_hours": 12,
                            "system": "JEOLSEMIEIN",
                        },
                    ],
                    "requiredDocuments": ["검토 체크리스트"],
                },
            )
            assert create_res.status_code == 200
            bp = create_res.json()["blueprint"]
            wf_id = bp["id"]
            assert bp["state"] == "DRAFT"
            assert bp["version"] == 1

            # 2) Cycle check must reject with 400
            cyc_res = client.patch(
                f"/api/workflow/blueprints/{wf_id}/draft",
                json={
                    "expectedVersion": 1,
                    "nodes": [
                        {"key": "step_1", "title": "1차", "type": "REVIEW", "after": ["step_2"]},
                        {"key": "step_2", "title": "2차", "type": "APPROVE", "after": ["step_1"]},
                    ],
                },
            )
            assert cyc_res.status_code == 400
            assert "순환" in cyc_res.json()["detail"]

            # 3) Stale expectedVersion must return 409 Conflict
            stale_res = client.patch(
                f"/api/workflow/blueprints/{wf_id}/draft",
                json={
                    "expectedVersion": 99,
                    "nodes": [
                        {"key": "step_1", "title": "1차", "type": "REVIEW", "after": []},
                    ],
                },
            )
            assert stale_res.status_code == 409

            # 4) Valid draft update with explicit assignee_ids, layout, quorum, when, and rework
            upd_res = client.patch(
                f"/api/workflow/blueprints/{wf_id}/draft",
                json={
                    "expectedVersion": 1,
                    "name": "스튜디오 테스트 결재선 v2",
                    "nodes": [
                        {
                            "key": "step_1",
                            "title": "1차 담당자 지정 검토",
                            "role": "특정지정",
                            "dept": "설계",
                            "type": "CONSENSUS",
                            "after": [],
                            "sla_hours": 8,
                            "system": "TECHMENTOR",
                            "completion": "QUORUM",
                            "quorum": 1,
                            "assignee_ids": [target_uid],
                            "when": "amountKrw >= 1000000",
                        },
                        {
                            "key": "step_2",
                            "title": "임원 최종 승인",
                            "role": "대표자",
                            "dept": "경영",
                            "type": "APPROVE",
                            "after": ["step_1"],
                            "sla_hours": 12,
                            "rework": [{"after_node_key": "step_1", "label": "설계 보완 회송"}],
                        },
                    ],
                    "requiredDocuments": ["검토서", "도면"],
                    "layout": {"step_1": {"x": 120, "y": 80}, "step_2": {"x": 380, "y": 80}},
                },
            )
            assert upd_res.status_code == 200
            bp2 = upd_res.json()["blueprint"]
            assert bp2["version"] == 2
            assert bp2["definition"]["nodes"][0]["assignee_ids"] == [target_uid]
            assert bp2["definition"]["layout"]["step_1"] == {"x": 120.0, "y": 80.0}

            # 5) Publish blueprint and launch a case -> verifies assignee_ids honored!
            pub_res = client.post(
                f"/api/workflow/blueprints/{wf_id}/publish",
                json={"expectedVersion": 2},
            )
            assert pub_res.status_code == 200
            assert pub_res.json()["version"] == 3

            case_res = client.post(
                "/api/workflow/cases",
                json={
                    "blueprintCode": "ST-01",
                    "title": "지정 담당자 기안 검증",
                    "body": "담당자 배정 테스트",
                },
            )
            assert case_res.status_code == 200
            case = case_res.json()["case"]
            n1 = next(n for n in case["nodes"] if n["key"] == "step_1")
            assert n1["assigneeId"] == target_uid
            assert n1["assigneeName"] == target_uname
            assert n1["state"] == "PENDING"

            # 6) Deleting a blueprint that already has cases must fail with 409; retiring succeeds
            del_blocked = client.delete(f"/api/workflow/blueprints/{wf_id}")
            assert del_blocked.status_code == 409

            retire_res = client.post(f"/api/workflow/blueprints/{wf_id}/retire")
            assert retire_res.status_code == 200
            assert retire_res.json()["blueprint"]["state"] == "RETIRED"

            blocked_case = client.post(
                "/api/workflow/cases",
                json={"blueprintCode": "ST-01", "title": "종료된 블루프린트 기안"},
            )
            assert blocked_case.status_code == 400

            # 7) Creating an unused blueprint and deleting it succeeds
            tmp_res = client.post(
                "/api/workflow/blueprints",
                json={
                    "code": "TEMP-99",
                    "name": "삭제 가능 임시",
                    "publishNow": False,
                    "nodes": [{"key": "n1", "title": "단독", "type": "APPROVE", "after": []}],
                },
            )
            assert tmp_res.status_code == 200
            tmp_id = tmp_res.json()["blueprint"]["id"]
            assert client.delete(f"/api/workflow/blueprints/{tmp_id}").status_code == 200
    finally:
        get_engine().dispose()
        get_settings.cache_clear()


def test_sprint31_live_case_mutations_return_insert_skip_reassign(monkeypatch):
    """Verify REASSIGN, INSERT_NODE (AFTER & BEFORE), RETURN_TO_NODE, and SKIP_NODE edge stitching."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login_admin(client)
            users = client.get("/api/workflow/directory").json()["users"]
            reassign_uid = users[-1]["id"]
            reassign_uname = users[-1]["name"]

            # Start sequential INV-01 (review_1 -> review_2 -> approval)
            c_res = client.post(
                "/api/workflow/cases",
                json={
                    "blueprintCode": "INV-01",
                    "title": "동적 프로세스 변경 검증 케이스",
                    "body": "회송 및 중간 노드 삽입 검증",
                },
            )
            assert c_res.status_code == 200
            cid = c_res.json()["case"]["id"]
            nodes = c_res.json()["case"]["nodes"]
            r1 = next(n for n in nodes if n["key"] == "review_1")
            assert r1["state"] == "PENDING"

            # Approve review_1 -> review_2 unlocks as PENDING
            app1 = client.post(
                f"/api/workflow/cases/{cid}/tasks/{r1['taskId']}/action",
                json={"action": "APPROVE", "comment": "실사 차이 확인 완료"},
            )
            assert app1.status_code == 200
            nodes2 = app1.json()["case"]["nodes"]
            r2 = next(n for n in nodes2 if n["key"] == "review_2")
            assert r2["state"] == "PENDING"

            # 1) REASSIGN review_2
            re_res = client.post(
                f"/api/workflow/cases/{cid}/tasks/{r2['taskId']}/action",
                json={"action": "REASSIGN", "reassignUserId": reassign_uid, "comment": "담당자 재배정"},
            )
            assert re_res.status_code == 200
            r2_after = next(n for n in re_res.json()["case"]["nodes"] if n["key"] == "review_2")
            assert r2_after["assigneeId"] == reassign_uid
            assert r2_after["assigneeName"] == reassign_uname

            # 2) INSERT_NODE AFTER review_2 -> splices between review_2 and approval
            ins_after = client.post(
                f"/api/workflow/cases/{cid}/nodes",
                json={
                    "anchorNodeKey": "review_2",
                    "placement": "AFTER",
                    "title": "세무법인 확인",
                    "nodeType": "REVIEW",
                    "dept": "경영",
                    "assigneeId": reassign_uid,
                },
            )
            assert ins_after.status_code == 200
            after_nodes = ins_after.json()["case"]["nodes"]
            adhoc_after = next(n for n in after_nodes if n["title"] == "세무법인 확인")
            approval_node = next(n for n in after_nodes if n["key"] == "approval")
            assert adhoc_after["after"] == ["review_2"]
            assert adhoc_after["key"] in approval_node["after"]
            assert adhoc_after["state"] == "WAITING"

            # 3) INSERT_NODE BEFORE review_2 -> demotes PENDING review_2 back to WAITING, pre_node becomes PENDING
            ins_before = client.post(
                f"/api/workflow/cases/{cid}/nodes",
                json={
                    "anchorNodeKey": "review_2",
                    "placement": "BEFORE",
                    "title": "증빙 사진 검증",
                    "nodeType": "REVIEW",
                    "dept": "자재",
                },
            )
            assert ins_before.status_code == 200
            before_nodes = ins_before.json()["case"]["nodes"]
            pre_node = next(n for n in before_nodes if n["title"] == "증빙 사진 검증")
            r2_wait = next(n for n in before_nodes if n["key"] == "review_2")
            assert pre_node["state"] == "PENDING"
            assert r2_wait["state"] == "WAITING"
            assert r2_wait["after"] == [pre_node["key"]]

            # 4) RETURN_TO_NODE back to review_1 -> review_1 is PENDING, downstream reset to WAITING
            ret_res = client.post(
                f"/api/workflow/cases/{cid}/return",
                json={"targetNodeKey": "review_1", "reason": "수량 재실사 필요"},
            )
            assert ret_res.status_code == 200
            ret_nodes = ret_res.json()["case"]["nodes"]
            assert next(n for n in ret_nodes if n["key"] == "review_1")["state"] == "PENDING"
            assert next(n for n in ret_nodes if n["key"] == pre_node["key"])["state"] == "WAITING"
            assert next(n for n in ret_nodes if n["key"] == "review_2")["state"] == "WAITING"

            # 5) SKIP_NODE deletes adhoc_after ('세무법인 확인') and stitches approval.after -> ['review_2']
            del_node_res = client.delete(
                f"/api/workflow/cases/{cid}/tasks/{adhoc_after['taskId']}?reason=간소화"
            )
            assert del_node_res.status_code == 200
            stitched_nodes = del_node_res.json()["case"]["nodes"]
            assert not any(n["key"] == adhoc_after["key"] for n in stitched_nodes)
            stitched_approval = next(n for n in stitched_nodes if n["key"] == "approval")
            assert stitched_approval["after"] == ["review_2"]

            # 6) Walk remaining path cleanly to SUCCEEDED: review_1 -> pre_node -> review_2 -> approval
            for k in ("review_1", pre_node["key"], "review_2", "approval"):
                cur_case = client.get(f"/api/workflow/cases/{cid}").json()["case"]
                t = next(n for n in cur_case["nodes"] if n["key"] == k)
                assert t["state"] == "PENDING"
                ok = client.post(
                    f"/api/workflow/cases/{cid}/tasks/{t['taskId']}/action",
                    json={"action": "APPROVE", "comment": f"{k} 승인"},
                )
                assert ok.status_code == 200

            done_case = client.get(f"/api/workflow/cases/{cid}").json()["case"]
            assert done_case["state"] == "SUCCEEDED"
    finally:
        get_engine().dispose()
        get_settings.cache_clear()
