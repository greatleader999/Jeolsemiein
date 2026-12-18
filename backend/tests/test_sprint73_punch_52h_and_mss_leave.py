"""Sprint 7-3 E2E Tests: Clock Punch, 52-Hour Workweek Monitor, Payroll Overtime Sync & MSS Leave Approval."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

ADMIN = ("admin@jeolsemiein.local", "jeolsemiein2026!")
LEAD = ("lee.tl@jeolsemiein.local", "Password123!")  # EMP002 · 기술연구소 팀장 (hr_team)
MEMBER = ("park.sr@jeolsemiein.local", "Password123!")  # EMP003 · 기술연구소 팀원 (hr_self)

WEEK = ["2026-11-09", "2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13"]


def _login(client: TestClient, cred: tuple[str, str]) -> None:
    client.post("/api/auth/logout")
    res = client.post("/api/auth/login", json={"email": cred[0], "password": cred[1]})
    assert res.status_code == 200


def _row(overview: dict, emp_id: str) -> dict | None:
    return next((e for e in overview["employees"] if e["empId"] == emp_id), None)


def test_sprint73_punch_52h_payroll_sync_and_mss_leave(monkeypatch):
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, ADMIN)
            depts = client.get("/api/hr/departments").json()["departments"]
            rnd = next(d for d in depts if d["deptCode"] == "DEPT-RND")
            mfg = next(d for d in depts if d["deptCode"] == "DEPT-MFG")

            # 조직 배치: EMP002·EMP003 기술연구소, EMP004 제조·품질본부
            for emp_id, dept in (("EMP002", rnd), ("EMP003", rnd), ("EMP004", mfg)):
                assert client.put(f"/api/hr/employees/{emp_id}/profile", json={"deptId": dept["id"]}).status_code == 200

            for (email, pw), name, perms in (
                (LEAD, "이팀장", ["hr_self", "hr_team"]),
                (MEMBER, "박선임", ["hr_self"]),
            ):
                res = client.post(
                    "/api/auth/users",
                    json={"email": email, "name": name, "role": "팀원", "accessLevel": "USER", "permissions": perms, "password": pw},
                )
                assert res.status_code == 200

            # HR 관리자 수기 보정: EMP003 하루 8h+2h(주 50h), EMP004 하루 8h+1h(주 45h)
            for d in WEEK:
                for emp_id, ot in (("EMP003", 2.0), ("EMP004", 1.0)):
                    res = client.post(
                        "/api/hr/punches/manual",
                        json={"empId": emp_id, "workDate": d, "regularHours": 8, "overtimeHours": ot},
                    )
                    assert res.status_code == 200, res.text
                    assert res.json()["punch"]["totalHours"] == 8 + ot

            ov = client.get("/api/hr/weekly-hours", params={"weekDate": "2026-11-11", "workYm": "2026-11"}).json()
            assert ov["scopeMode"] == "ADMIN_ALL"
            assert (ov["weekStart"], ov["weekEnd"]) == ("2026-11-09", "2026-11-15")
            e3, e4 = _row(ov, "EMP003"), _row(ov, "EMP004")
            assert e3["weekTotalHours"] == 50.0 and e3["riskLevel"] == "CRITICAL" and e3["remaining52h"] == 2.0
            assert e4["weekTotalHours"] == 45.0 and e4["riskLevel"] == "WARNING"
            assert ov["kpis"]["critical52hCount"] >= 1 and ov["kpis"]["warning52hCount"] >= 1
            assert ov["kpis"]["totalMonthlyOvertimePayKrw"] is not None

            # 급여 연계: 출퇴근 합산이 월 근태·연장수당에 그대로 반영된다 (통상시급 × 1.5)
            att = client.get("/api/payroll/attendance", params={"workYm": "2026-11"}).json()
            a3 = next(e for e in att["employees"] if e["empId"] == "EMP003")
            assert a3["overtimeHours"] == 10.0
            assert a3["workDays"] == 5.0
            assert a3["overtimePayKrw"] == round(4_500_000 / 209.0 * 10.0 * 1.5)
            assert e3["monthlyOvertimePayKrw"] == a3["overtimePayKrw"]

            # 제조본부 EMP004 휴가는 HR 관리자가 대리 신청
            lv4 = client.post(
                "/api/hr/leaves",
                json={"empId": "EMP004", "leaveType": "ANNUAL", "startDate": "2026-12-28", "days": 1, "reason": "개인 사유"},
            )
            assert lv4.status_code == 200
            lv4_id = lv4.json()["leave"]["id"]

            # ===== ESS 팀원 (EMP003) =====
            _login(client, MEMBER)
            cin = client.post("/api/hr/punches/clock-in", json={"workMode": "REMOTE", "workDate": "2026-01-01"})
            assert cin.status_code == 200
            p = cin.json()["punch"]
            assert p["empId"] == "EMP003" and p["workMode"] == "REMOTE"
            assert p["workDate"] != "2026-01-01"  # 본인은 근무일자를 바꿀 수 없다
            cout = client.post("/api/hr/punches/clock-out", json={"overtimeHours": 12})
            assert cout.status_code == 200
            assert cout.json()["punch"]["overtimeHours"] == 0.0  # 직접 입력한 연장시간은 무시
            assert cout.json()["punch"]["clockOutAt"]

            today = client.get("/api/hr/punches/today").json()
            assert today["myEmpId"] == "EMP003" and today["todayPunch"]["clockOutAt"]

            mine = client.get("/api/hr/weekly-hours", params={"weekDate": "2026-11-11", "workYm": "2026-11"}).json()
            assert mine["scopeMode"] == "SELF_ONLY"
            assert [e["empId"] for e in mine["employees"]] == ["EMP003"]
            assert mine["kpis"]["totalMonthlyOvertimePayKrw"] is None

            assert client.post("/api/hr/punches/clock-in", json={"empId": "EMP004"}).status_code == 403
            assert client.post("/api/hr/punches/manual", json={"empId": "EMP003", "workDate": "2026-12-19"}).status_code == 403
            assert client.post("/api/hr/leaves", json={"empId": "EMP004", "leaveType": "ANNUAL"}).status_code == 403

            lv3 = client.post("/api/hr/leaves", json={"leaveType": "HALF_AM", "startDate": "2026-12-24", "reason": "병원"})
            assert lv3.status_code == 200
            lv3_id = lv3.json()["leave"]["id"]
            assert client.post(f"/api/hr/leaves/{lv3_id}/decide", json={"decision": "APPROVE"}).status_code == 403

            # ===== MSS 팀장 (EMP002) =====
            _login(client, LEAD)
            team = client.get("/api/hr/weekly-hours", params={"weekDate": "2026-11-11", "workYm": "2026-11"}).json()
            assert team["scopeMode"] == "TEAM_SCOPE"
            ids = {e["empId"] for e in team["employees"]}
            assert {"EMP002", "EMP003"} <= ids and "EMP004" not in ids
            assert _row(team, "EMP003")["riskLevel"] == "CRITICAL"
            assert _row(team, "EMP003")["monthlyOvertimePayKrw"] is None  # 팀원 급여 금액은 비노출
            assert all(lv["empId"] != "EMP004" for lv in team["leaves"])

            ok = client.post(f"/api/hr/leaves/{lv3_id}/decide", json={"decision": "APPROVE"})
            assert ok.status_code == 200 and ok.json()["state"] == "APPROVED"
            assert client.post(f"/api/hr/leaves/{lv4_id}/decide", json={"decision": "APPROVE"}).status_code == 403

            own = client.post("/api/hr/leaves", json={"leaveType": "ANNUAL", "startDate": "2026-12-30", "days": 1})
            assert own.status_code == 200
            own_id = own.json()["leave"]["id"]
            assert client.post(f"/api/hr/leaves/{own_id}/decide", json={"decision": "APPROVE"}).status_code == 403

            # 승인된 반차가 EMP003 잔여 연차에 반영된다
            after = client.get("/api/hr/weekly-hours", params={"weekDate": "2026-11-11", "workYm": "2026-11"}).json()
            assert _row(after, "EMP003")["usedLeaveDays"] == 0.5

            # ===== HR 관리자: 타부서 건 최종 결재 가능 =====
            _login(client, ADMIN)
            assert client.post(f"/api/hr/leaves/{lv4_id}/decide", json={"decision": "REJECT"}).json()["state"] == "REJECTED"
            assert client.post(f"/api/hr/leaves/{own_id}/decide", json={"decision": "APPROVE"}).status_code == 200
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()


def test_sprint73_52h_risk_levels_and_hours_from_timestamps():
    from app.services.hr_time_52h_service import _52h_risk_level, _compute_hours_from_timestamps, _week_bounds

    assert _52h_risk_level(40.0) == "SAFE"
    assert _52h_risk_level(42.0) == "CAUTION"
    assert _52h_risk_level(45.0) == "WARNING"
    assert _52h_risk_level(50.0) == "CRITICAL"
    assert _52h_risk_level(52.0) == "CRITICAL" and _52h_risk_level(53.0) == "VIOLATION"

    # 09:00~18:00 은 휴게 1시간 차감 후 8시간, 4시간 근무는 차감 없음
    assert _compute_hours_from_timestamps("2026-12-16T09:00:00+09:00", "2026-12-16T18:00:00+09:00") == 8.0
    assert _compute_hours_from_timestamps("2026-12-16T09:00:00+09:00", "2026-12-16T13:00:00+09:00") == 4.0
    assert _compute_hours_from_timestamps("", "2026-12-16T13:00:00+09:00") is None

    assert _week_bounds("2026-12-20") == ("2026-12-14", "2026-12-20")
    assert _week_bounds("bad-date")[0] <= _week_bounds("bad-date")[1]


def _setup_org(client: TestClient) -> None:
    depts = client.get("/api/hr/departments").json()["departments"]
    rnd = next(d for d in depts if d["deptCode"] == "DEPT-RND")
    mfg = next(d for d in depts if d["deptCode"] == "DEPT-MFG")
    for emp_id, dept in (("EMP002", rnd), ("EMP003", rnd), ("EMP004", mfg)):
        assert client.put(f"/api/hr/employees/{emp_id}/profile", json={"deptId": dept["id"]}).status_code == 200
    for (email, pw), name, perms in ((LEAD, "이팀장", ["hr_self", "hr_team"]), (MEMBER, "박선임", ["hr_self"])):
        res = client.post(
            "/api/auth/users",
            json={"email": email, "name": name, "role": "팀원", "accessLevel": "USER", "permissions": perms, "password": pw},
        )
        assert res.status_code == 200


def test_sprint73_overtime_preapproval_promotion_notices_and_alerts(monkeypatch):
    """승인된 연장시간만 급여 반영, 52시간 초과 신청 차단, 연차촉진 통보 기록, 알림센터 경보."""
    monkeypatch.setenv("JEOLSEMIEIN_TEST_DB_URL", "sqlite:///:memory:")
    from app.config import get_settings
    from app.database import get_engine, get_session_factory
    from app.models import ErpDailyPunch

    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            _login(client, ADMIN)
            _setup_org(client)

            # 직원이 직접 찍은 출퇴근(CLOSED): 11/16(월) 09:00~21:00 = 휴게 1h 뺀 11h, 정규 8h + 연장 3h
            db = get_session_factory()()
            db.add(
                ErpDailyPunch(
                    id="punch-emp003-1116",
                    emp_id="EMP003",
                    emp_name="박선임",
                    work_date="2026-11-16",
                    clock_in_at="2026-11-16T09:00:00+09:00",
                    clock_out_at="2026-11-16T21:00:00+09:00",
                    regular_hours=8.0,
                    overtime_hours=3.0,
                    total_hours=11.0,
                    status="CLOSED",
                )
            )
            db.commit()
            db.close()

            # 수기 보정 하나로 월 근태를 다시 합산: 사전 승인이 없으니 11/16 연장 3h는 급여에서 빠진다
            assert client.post(
                "/api/hr/punches/manual",
                json={"empId": "EMP003", "workDate": "2026-11-17", "regularHours": 8, "overtimeHours": 0},
            ).status_code == 200
            a3 = next(
                e for e in client.get("/api/payroll/attendance", params={"workYm": "2026-11"}).json()["employees"] if e["empId"] == "EMP003"
            )
            assert a3["overtimeHours"] == 0.0 and a3["overtimePayKrw"] == 0
            assert "사전 미승인" in a3["note"]

            # 팀원이 11/16 연장 2h 사후 신청 → 팀장 승인 → 급여에는 2h만 인정
            _login(client, MEMBER)
            otr = client.post(
                "/api/hr/overtime-requests",
                json={"workDate": "2026-11-16", "otType": "OVERTIME", "hours": 2, "reason": "시제품 시험"},
            )
            assert otr.status_code == 200, otr.text
            otr_id = otr.json()["request"]["id"]
            assert otr.json()["request"]["requestNo"].startswith("OTR-")
            assert client.post(f"/api/hr/overtime-requests/{otr_id}/decide", json={"decision": "APPROVE"}).status_code == 403
            assert client.post("/api/hr/overtime-requests", json={"empId": "EMP004", "workDate": "2026-11-16", "hours": 1}).status_code == 403
            assert client.post("/api/hr/overtime-requests", json={"workDate": "2026-11-16", "hours": 20}).status_code == 400
            assert client.post("/api/hr/leave-promotion/notices", json={"empIds": ["EMP003"], "stage": 1}).status_code == 403

            _login(client, LEAD)
            team = client.get("/api/hr/weekly-hours", params={"weekDate": "2026-11-16", "workYm": "2026-11"}).json()
            assert team["kpis"]["pendingOvertimeCount"] == 1
            assert _row(team, "EMP003")["weekUnapprovedExtraHours"] == 3.0
            assert client.post(f"/api/hr/overtime-requests/{otr_id}/decide", json={"decision": "APPROVE"}).json()["state"] == "APPROVED"

            _login(client, ADMIN)
            a3 = next(
                e for e in client.get("/api/payroll/attendance", params={"workYm": "2026-11"}).json()["employees"] if e["empId"] == "EMP003"
            )
            assert a3["overtimeHours"] == 2.0
            assert a3["overtimePayKrw"] == round(4_500_000 / 209.0 * 2.0 * 1.5)

            # 52시간 사전 차단: EMP004 주 45h 기록 뒤 8h 연장 신청은 53h가 되어 거절
            for d in ("2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20"):
                assert client.post(
                    "/api/hr/punches/manual", json={"empId": "EMP004", "workDate": d, "regularHours": 8, "overtimeHours": 1}
                ).status_code == 200
            over = client.post(
                "/api/hr/overtime-requests",
                json={"empId": "EMP004", "workDate": "2026-11-21", "otType": "OVERTIME", "hours": 8},
            )
            assert over.status_code == 400 and "52" in over.json()["detail"]
            ok = client.post(
                "/api/hr/overtime-requests",
                json={"empId": "EMP004", "workDate": "2026-11-21", "otType": "OVERTIME", "hours": 4},
            )
            assert ok.status_code == 200 and ok.json()["projectedWeekHours"] == 49.0

            # 연차촉진 통보: 1차 기록 → 중복 거절, 2차는 1차가 있어야 기록
            n1 = client.post("/api/hr/leave-promotion/notices", json={"empIds": ["EMP003", "EMP004"], "stage": 1, "refYear": 2026})
            assert n1.status_code == 200
            assert {c["empId"] for c in n1.json()["created"]} == {"EMP003", "EMP004"}
            assert n1.json()["created"][0]["noticeNo"].startswith("LPN-2026-")
            dup = client.post("/api/hr/leave-promotion/notices", json={"empIds": ["EMP003"], "stage": 1, "refYear": 2026}).json()
            assert dup["created"] == [] and dup["skipped"][0]["empId"] == "EMP003"
            no1 = client.post("/api/hr/leave-promotion/notices", json={"empIds": ["EMP005"], "stage": 2, "refYear": 2026}).json()
            assert no1["created"] == [] and "1차" in no1["skipped"][0]["reason"]
            ov = client.get("/api/hr/weekly-hours", params={"weekDate": "2026-11-16", "workYm": "2026-11"}).json()
            promo3 = next(p for p in ov["promotionList"] if p["empId"] == "EMP003")
            assert promo3["lastNoticeStage"] == 1 and "1차 통보 완료" in promo3["noticeStage"]

            # 알림센터: 이번 주 실데이터가 없어도 HR 카테고리 키가 있고, 결재 대기 연장근로가 잡힌다
            notifs = client.get("/api/erp/notifications").json()
            assert "HR" in notifs["categoryCounts"]
            assert any(n["categoryLabel"] == "연장근로 결재" for n in notifs["notifications"])

            # 팀원은 퇴근 체크 전에 출근 기록이 없으면 400
            _login(client, MEMBER)
            today = client.get("/api/hr/punches/today").json()
            if not today["todayPunch"]:
                assert client.post("/api/hr/punches/clock-out", json={}).status_code == 400
            cin = client.post("/api/hr/punches/clock-in", json={"workMode": "FIELD"}).json()["punch"]
            assert cin["clockInIp"] != "" and cin["status"] in {"OPEN", "CLOSED", "ADJUSTED"}
    finally:
        try:
            get_engine().dispose()
        except Exception:
            pass
        get_settings.cache_clear()


def test_sprint73_night_sunday_and_midnight_breakdown():
    from app.services.hr_time_52h_service import compute_punch_breakdown

    # 평일 14:00~24:00 → 휴게 1h 뺀 9h, 연장 1h, 야간 2h
    bd = compute_punch_breakdown("2026-12-16T14:00:00+09:00", "2026-12-17T00:00:00+09:00", "2026-12-16")
    assert bd == {"regular": 8.0, "overtime": 1.0, "night": 2.0, "holiday": 0.0}
    # 자정을 넘긴 22:00~다음날 07:00 → 야간 8h(22~06), 실근로 8h
    bd = compute_punch_breakdown("2026-12-16T22:00:00+09:00", "2026-12-17T07:00:00+09:00", "2026-12-16")
    assert bd["night"] == 8.0 and bd["regular"] == 8.0
    # UTC로 저장된 시각도 KST로 환산: 13:00Z~15:00Z = 22:00~24:00 KST
    bd = compute_punch_breakdown("2026-12-16T13:00:00+00:00", "2026-12-16T15:00:00+00:00", "2026-12-16")
    assert bd["night"] == 2.0
    # 일요일 근무는 전부 휴일근로
    bd = compute_punch_breakdown("2026-12-20T09:00:00+09:00", "2026-12-20T14:00:00+09:00", "2026-12-20")
    assert bd == {"regular": 0.0, "overtime": 0.0, "night": 0.0, "holiday": 4.0}
