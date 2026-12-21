"""Planner-4 rules (docs/CURRICULUM.md §4b, §4a) and the plan API."""

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import planner
from app.planner import PlanInputs, day_blocks, day_kind, estimate
from tests.conftest import VALID_PROFILE

SKILLS = planner.SKILLS
TUE = date(2026, 11, 3)  # a Tuesday


def inputs(**over) -> PlanInputs:
    base = dict(
        today=TUE,
        lang="ar",
        target_overall=7.0,
        targets=dict.fromkeys(SKILLS, 7.0),
        current={"listening": 6.0, "reading": 6.5, "writing": 5.5, "speaking": 5.5},
        exam_date=date(2027, 1, 2),
        daily_minutes=180,
        weekdays=planner.default_weekdays(6),
        hours_per_band=200,
        plan_start=TUE,
        hours_done=0.0,
    )
    base.update(over)
    return PlanInputs(**base)


# --------------------------------------------------------------------- basics


def test_default_rest_day_is_friday() -> None:
    assert planner.default_weekdays(6) == frozenset({0, 1, 2, 3, 4, 6})
    assert planner.default_weekdays(5) == frozenset({0, 1, 2, 3, 6})
    assert planner.default_weekdays(7) == frozenset(range(7))


@pytest.mark.parametrize(
    ("bands", "overall"),
    [([6.0, 6.5, 5.5, 5.5], 6.0), ([6.5, 6.5, 6.5, 6.0], 6.5), ([6.5, 6.5, 7.0, 7.0], 7.0),
     ([5.0, 5.0, 5.0, 5.5], 5.0)],
)
def test_ielts_rounding(bands: list[float], overall: float) -> None:
    assert planner.ielts_overall(bands) == overall


def test_weeks_start_on_saturday() -> None:
    assert planner.week_start(TUE) == date(2026, 10, 31)
    assert planner.week_start(date(2026, 10, 31)) == date(2026, 10, 31)


# --------------------------------------------------------------------- estimate


def test_hours_from_gap() -> None:
    e = estimate(inputs())
    # skill gaps 1.0, 0.5, 1.5, 1.5 -> mean 1.125 > overall gap 1.0
    assert e.current_overall == 6.0
    assert e.gap_bands == pytest.approx(1.125)
    assert e.total_hours == pytest.approx(225)
    assert e.remaining_hours == pytest.approx(225)
    assert e.goal_date == date(2026, 12, 29)
    assert e.final_mock_dates == [date(2026, 12, 29), date(2026, 12, 30), date(2026, 12, 31)]
    assert e.review_date == date(2027, 1, 1)


def test_unrealistic_plan_offers_three_ways_out() -> None:
    e = estimate(inputs())
    assert e.feasible is False
    assert e.needed_minutes_per_day == 282  # 225 h over 48 study days
    assert e.suggested_daily_minutes == 300  # rounded up to half hours
    assert e.earliest_exam_date is not None and e.earliest_exam_date > date(2027, 1, 2)
    assert e.reachable_band == 6.5


def test_feasible_plan() -> None:
    e = estimate(inputs(daily_minutes=300))
    assert e.feasible is True
    assert e.suggested_daily_minutes is None
    assert e.earliest_exam_date is None


def test_hours_done_reduce_remaining() -> None:
    e = estimate(inputs(hours_done=25))
    assert e.remaining_hours == pytest.approx(200)
    assert e.needed_minutes_per_day == 250


def test_impossible_when_over_14_hours() -> None:
    e = estimate(inputs(exam_date=TUE + timedelta(days=12)))
    assert e.impossible is True
    assert e.suggested_daily_minutes == 840


def test_no_level_no_estimate() -> None:
    e = estimate(inputs(current=dict.fromkeys(SKILLS)))
    assert e.total_hours is None
    assert "no_level" in e.notes


def test_hours_per_band_is_a_parameter() -> None:
    assert estimate(inputs(hours_per_band=100)).total_hours == pytest.approx(112.5)


def test_target_already_reached() -> None:
    e = estimate(inputs(current=dict.fromkeys(SKILLS, 7.5)))
    assert e.total_hours == 0
    assert e.feasible is True


# --------------------------------------------------------------------- calendar


def test_exam_countdown_days() -> None:
    i = inputs()
    assert day_kind(i, date(2027, 1, 2)) == "exam"
    assert day_kind(i, date(2027, 1, 1)) == "review"
    for d in (date(2026, 12, 29), date(2026, 12, 30), date(2026, 12, 31)):
        assert day_kind(i, d) == "final_mock"
    assert day_kind(i, date(2027, 1, 3)) == "after_exam"


def test_rest_days_have_no_tasks() -> None:
    kind, blocks = day_blocks(inputs(), date(2026, 11, 6))  # Friday
    assert kind == "rest"
    assert blocks == []



def test_no_biweekly_mock_close_to_the_exam() -> None:
    i = inputs(exam_date=date(2026, 11, 20))
    assert day_kind(i, date(2026, 11, 12)) == "study"


# --------------------------------------------------------------------- day blocks






def test_short_days_merge_tiny_blocks() -> None:
    _, blocks = day_blocks(inputs(exam_date=None, daily_minutes=30), TUE)
    assert all(b.minutes >= planner.MIN_BLOCK for b in blocks)
    assert sum(b.minutes for b in blocks) == 30



def test_mock_and_review_blocks() -> None:
    i = inputs()
    kind, blocks = day_blocks(i, date(2026, 12, 30))
    assert kind == "final_mock" and blocks[0].activity_code == "MOCK"
    assert blocks[0].minutes == planner.MOCK_MINUTES
    kind, blocks = day_blocks(i, date(2027, 1, 1))
    assert kind == "review" and blocks[0].minutes <= planner.REVIEW_MAX_MINUTES



# --------------------------------------------------------------------- API


def _setup(client: TestClient, **profile) -> None:
    client.put("/api/v1/profile", json={**VALID_PROFILE, **profile})
    client.post(
        "/api/v1/skill-levels",
        json={"entries": [
            {"skill": "listening", "band": 6.0, "source_type": "self_estimate"},
            {"skill": "reading", "band": 6.5, "source_type": "self_estimate"},
            {"skill": "writing", "band": 5.5, "source_type": "self_estimate"},
            {"skill": "speaking", "band": 5.5, "source_type": "self_estimate"},
        ]},
    )


def test_estimate_preview_without_profile(client: TestClient) -> None:
    res = client.post(
        "/api/v1/plan/estimate",
        json={
            "today": TUE.isoformat(),
            "target_overall": 7.0,
            "current": {"listening": 6.0, "reading": 6.5, "writing": 5.5, "speaking": 5.5},
            "exam_date": "2027-01-02",
            "study_weekdays": [0, 1, 2, 3, 4, 6],
            "daily_minutes": 180,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total_hours"] == 112.5  # 1.125 bands × 100 h (fixed, D-043)
    assert body["feasible"] is True  # 3 h a day to January is enough at 100 h per band
    assert body["final_mock_dates"][0] == "2026-12-29"


def test_settings_weekdays_update_profile(client: TestClient) -> None:
    _setup(client)
    settings = client.get("/api/v1/settings").json()
    assert len(settings["study_weekdays"]) == VALID_PROFILE["study_days_per_week"]
    assert settings["hours_per_band"] == 100
    client.put("/api/v1/settings", json={"study_weekdays": [6, 0, 1]})
    assert client.get("/api/v1/profile").json()["study_days_per_week"] == 3
    assert client.get("/api/v1/settings").json()["study_weekdays"] == [0, 1, 6]
    assert client.put("/api/v1/settings", json={"study_weekdays": [1, 1]}).status_code == 422


def test_summary_and_day(client: TestClient) -> None:
    _setup(client, study_minutes_per_day=180, study_days_per_week=7)
    today = date.today()
    summary = client.get("/api/v1/plan/summary", params={"today": today.isoformat()}).json()
    assert summary["total_hours"] == 162.5  # targets 7.5: mean skill gap 1.625 bands × 100 h
    assert summary["today_kind"] in ("study", "mock")
    assert summary["streak_days"] == 0

    day = client.get("/api/v1/plan/day", params={"date": today.isoformat()}).json()
    assert day["preview"] is False and day["tasks"]
    again = client.get("/api/v1/plan/day", params={"date": today.isoformat()}).json()
    assert [t["id"] for t in again["tasks"]] == [t["id"] for t in day["tasks"]]

    preview = client.get(
        "/api/v1/plan/day",
        params={"date": (today + timedelta(days=2)).isoformat(), "today": today.isoformat()},
    ).json()
    assert preview["preview"] is True


def test_day_regenerates_until_started(client: TestClient) -> None:
    _setup(client, study_minutes_per_day=180, study_days_per_week=7)
    today = date.today().isoformat()
    first = client.get("/api/v1/plan/day", params={"date": today}).json()["tasks"]
    client.put("/api/v1/profile", json={**VALID_PROFILE, "study_minutes_per_day": 120,
                                        "study_days_per_week": 7})
    second = client.get("/api/v1/plan/day", params={"date": today}).json()["tasks"]
    assert sum(t["planned_minutes"] for t in first) == 180
    assert sum(t["planned_minutes"] for t in second) == 120

    client.post(f"/api/v1/plan/tasks/{second[0]['id']}/start")
    client.put("/api/v1/profile", json={**VALID_PROFILE, "study_minutes_per_day": 60,
                                        "study_days_per_week": 7})
    third = client.get("/api/v1/plan/day", params={"date": today}).json()["tasks"]
    assert [t["id"] for t in third] == [t["id"] for t in second]  # kept once started


def test_task_lifecycle_and_sessions(client: TestClient) -> None:
    _setup(client, study_minutes_per_day=180, study_days_per_week=7)
    today = date.today().isoformat()
    task = client.get("/api/v1/plan/day", params={"date": today}).json()["tasks"][0]
    assert client.post(f"/api/v1/plan/tasks/{task['id']}/start").json()["status"] == "in_progress"
    session = client.post(
        "/api/v1/sessions/start",
        json={"skill": task["skill"], "plan_task_id": task["id"],
              "resource_id": task["resource_id"]},
    ).json()
    assert session["plan_task_id"] == task["id"]
    client.post(f"/api/v1/sessions/{session['id']}/stop", json={})
    done = client.post(f"/api/v1/plan/tasks/{task['id']}/done").json()
    assert done["status"] == "done" and done["completed_at"]
    skipped = client.post(
        f"/api/v1/plan/tasks/{task['id'] + 1}/skip", json={"reason": "no internet"}
    ).json()
    assert skipped["status"] == "skipped" and skipped["skip_reason"] == "no internet"
    reset = client.post(f"/api/v1/plan/tasks/{task['id'] + 1}/reset").json()
    assert reset["status"] == "pending" and reset["skip_reason"] is None
    assert client.post("/api/v1/plan/tasks/99999/done").status_code == 404


def test_summary_needs_profile(client: TestClient) -> None:
    res = client.get("/api/v1/plan/summary", params={"today": TUE.isoformat()})
    assert res.status_code == 404


def test_hours_done_count_from_latest_measurement(client: TestClient, tmp_path) -> None:

    from sqlalchemy import text

    from app.db import make_engine
    from tests.conftest import settings_for

    _setup(client, study_minutes_per_day=180, study_days_per_week=7)
    engine = make_engine(settings_for(tmp_path).db_path)
    measured = (datetime.now(UTC) - timedelta(hours=2)).replace(tzinfo=None)
    with engine.begin() as conn:
        conn.execute(text("UPDATE skill_levels SET recorded_at = :t"), {"t": measured})
    engine.dispose()

    start = datetime.now(UTC) - timedelta(hours=5)
    client.post("/api/v1/sessions/manual",
                json={"skill": "reading", "started_at": start.isoformat(), "minutes": 120})
    summary = client.get("/api/v1/plan/summary", params={"today": date.today().isoformat()})
    # the session started before the levels were measured -> not counted
    assert summary.json()["hours_done"] == 0
    later = datetime.now(UTC) - timedelta(minutes=30)
    client.post("/api/v1/sessions/manual",
                json={"skill": "reading", "started_at": later.isoformat(), "minutes": 25})
    summary = client.get("/api/v1/plan/summary", params={"today": date.today().isoformat()})
    assert summary.json()["hours_done"] == pytest.approx(25 / 60, abs=0.01)



@pytest.mark.parametrize(
    ("weekdays", "expected"),
    [({6}, {6}), ({6, 1}, {1}), ({6, 0, 2}, {0}), ({6, 0, 1, 2, 3}, {0, 2})],
)
def test_spelling_days_for_short_weeks(weekdays: set[int], expected: set[int]) -> None:
    i = inputs(exam_date=None, weekdays=frozenset(weekdays))
    assert planner.spelling_weekdays(i) == frozenset(expected)


def test_restart_plan_counts_hours_from_now(client: TestClient) -> None:
    # no level recorded, so every earlier session counts until the restart
    client.put("/api/v1/profile", json={**VALID_PROFILE, "study_days_per_week": 7})
    today = date.today()
    start = datetime.now(UTC) - timedelta(minutes=50)
    client.post("/api/v1/sessions/manual",
                json={"skill": "reading", "started_at": start.isoformat(), "minutes": 40})
    before = client.get("/api/v1/plan/summary", params={"today": today.isoformat()}).json()
    assert before["hours_done"] == pytest.approx(40 / 60, abs=0.01)
    assert before["last_study_at"] is not None
    tasks = client.get("/api/v1/plan/day", params={"date": today.isoformat()}).json()["tasks"]
    client.post(f"/api/v1/plan/tasks/{tasks[0]['id']}/skip", json={"reason": "tired"})

    new_exam = (today + timedelta(days=90)).isoformat()
    res = client.post(
        "/api/v1/plan/restart",
        json={"today": today.isoformat(), "exam_date": new_exam, "study_minutes_per_day": 120},
    )
    assert res.status_code == 200, res.text
    assert res.json()["hours_done"] == 0
    profile = client.get("/api/v1/profile").json()
    assert profile["exam_date"] == new_exam and profile["study_minutes_per_day"] == 120
    settings = client.get("/api/v1/settings").json()
    assert settings["plan_start"] == today.isoformat()
    after = client.get("/api/v1/plan/summary", params={"today": today.isoformat()}).json()
    assert after["plan_restarted_at"] is not None
    # today's tasks are generated again, all pending
    fresh = client.get("/api/v1/plan/day", params={"date": today.isoformat()}).json()["tasks"]
    assert fresh and all(t["status"] == "pending" for t in fresh)
    # the session history is kept
    assert len(client.get("/api/v1/sessions").json()) == 1


def test_restart_plan_validation(client: TestClient) -> None:
    today = date.today().isoformat()
    assert client.post("/api/v1/plan/restart", json={"today": today}).status_code == 404
    _setup(client)
    assert client.post("/api/v1/plan/restart",
                       json={"today": today, "exam_date": today}).status_code == 422
    assert client.post("/api/v1/plan/restart",
                       json={"today": today, "study_minutes_per_day": 45}).status_code == 422
    # exam date left out -> kept
    exam = client.get("/api/v1/profile").json()["exam_date"]
    assert client.post("/api/v1/plan/restart", json={"today": today}).status_code == 200
    assert client.get("/api/v1/profile").json()["exam_date"] == exam


def test_interlude_setting_defaults_to_a_minute(client: TestClient) -> None:
    _setup(client)
    assert client.get("/api/v1/settings").json()["interlude_seconds"] == 60
    res = client.put("/api/v1/settings", json={"interlude_seconds": 0})
    assert res.json()["interlude_seconds"] == 0
    assert client.put("/api/v1/settings", json={"interlude_seconds": 999}).status_code == 422


def test_self_logged_time_counts_toward_a_task(client: TestClient) -> None:
    client.put("/api/v1/profile", json={**VALID_PROFILE, "study_days_per_week": 7})
    today = date.today().isoformat()
    task = client.get("/api/v1/plan/day", params={"date": today}).json()["tasks"][0]
    client.post(f"/api/v1/plan/tasks/{task['id']}/start")
    client.post(f"/api/v1/plan/tasks/{task['id']}/done")
    start = datetime.now(UTC) - timedelta(minutes=task["planned_minutes"])
    res = client.post(
        "/api/v1/sessions/manual",
        json={
            "skill": task["skill"],
            "started_at": start.isoformat(),
            "minutes": task["planned_minutes"],
            "plan_task_id": task["id"],
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["origin"] == "manual" and body["plan_task_id"] == task["id"]
    assert body["resource_id"] == task["resource_id"]
    day = client.get("/api/v1/plan/day", params={"date": today}).json()["tasks"]
    assert day[0]["done_minutes"] == pytest.approx(task["planned_minutes"])
    summary = client.get("/api/v1/plan/summary", params={"today": today}).json()
    assert summary["hours_done"] == pytest.approx(task["planned_minutes"] / 60, abs=0.01)
    missing = client.post(
        "/api/v1/sessions/manual",
        json={"skill": "reading", "started_at": start.isoformat(), "minutes": 5,
              "plan_task_id": 99999},
    )
    assert missing.status_code == 404


# ------------------------------------------------------------- planner-12 (D-051)

SAT = date(2026, 11, 7)  # a Saturday: weeks start on Saturday
EXAM12 = date(2027, 1, 30)  # last study day 2027-01-25 -> 12 study weeks from SAT
EXAM8 = date(2027, 1, 2)  # last study day 2026-12-28 -> 8 study weeks from SAT
LEVELUP_ONLY = {"L-EXT", "R-EXT", "R-STORY", "W-LANG", "S-LANG", "CHECK", "S-PHRASE",
                "L-SPELL", "V-PHRASES"}
EXAM_ONLY = {"P-TEST", "P-SAMPLE", "P-VID", "P-REV", "W-T1", "W-T2", "S-PRAC", "W-STEP",
             "S-STEP", "MOCK"}


def p4(**over) -> PlanInputs:
    """Level-up from SAT (a new plan's phase), exam on EXAM12."""
    base = {"today": SAT, "plan_start": SAT, "exam_date": EXAM12}
    base.update(over)
    return inputs(**base)


def ep(**over) -> PlanInputs:
    """Exam prep from SAT, exam on EXAM8: round 1 in weeks 0-3, round 2 in weeks 4-7."""
    base = {"today": SAT, "plan_start": SAT, "exam_date": EXAM8, "phase": "examprep",
            "phase_start": SAT}
    base.update(over)
    return inputs(**base)


def week(i: int, offset: int = 0) -> date:
    return SAT + timedelta(days=7 * i + offset)


def codes(blocks) -> list[str]:
    return [b.activity_code for b in blocks]


def block(blocks, code: str):
    return next(b for b in blocks if b.activity_code == code)


# ---------------------------------------------------------------- the gate


def test_the_gate_is_half_a_band_from_the_target() -> None:
    assert planner.gate_ready(6.5, 7.0) and planner.gate_ready(7.5, 7.0)
    assert not planner.gate_ready(6.0, 7.0) and not planner.gate_ready(None, 7.0)


def test_level_up_until_the_last_five_weeks_before_the_exam() -> None:
    i = p4()
    # last study day Mon 2027-01-25 -> its week starts 2027-01-23; five weeks: from 12-26
    assert planner.prep_deadline(i) == date(2026, 12, 26)
    assert planner.phase_on(i, date(2026, 12, 25)) == "levelup"
    assert planner.phase_on(i, date(2026, 12, 26)) == "examprep"
    plan = planner.week_plan(i)
    assert plan["prep_start"] == date(2026, 12, 26) and plan["weeks"] == 5
    assert "no_consolidation" in plan["notes"]
    # no exam date: level-up stays open
    open_ = p4(exam_date=None)
    assert planner.week_plan(open_)["notes"] == ["open_levelup"]
    assert planner.phase_on(open_, SAT + timedelta(days=300)) == "levelup"
    # exam prep chosen: it starts on its own day, whatever the deadline
    assert planner.phase_on(ep(exam_date=EXAM12), SAT) == "examprep"


def test_a_checkpoint_every_third_week() -> None:
    i = p4()
    days = [d for d in (SAT + timedelta(n) for n in range(49)) if planner.is_checkpoint_day(i, d)]
    assert days == [week(3), week(6)]  # the first study day of weeks 3 and 6
    assert planner.next_checkpoint(i) == week(3)
    assert planner.next_checkpoint(ep()) is None
    _, blocks = day_blocks(i, week(3))
    check = block(blocks, "CHECK")
    assert check.minutes == planner.CHECK_MINUTES and check.content == {"kind": "checkpoint"}
    assert sum(b.minutes for b in blocks) == 180
    # from the phase's own start: a new level-up after a reset counts again
    again = p4(phase_start=week(2))
    assert not planner.is_checkpoint_day(again, week(3))
    assert planner.is_checkpoint_day(again, week(5))


# ---------------------------------------------------------------- level-up


def test_level_up_minutes() -> None:
    # 60 % listening and reading (60/40), the rest words, writing and speaking (owner)
    assert planner.levelup_minutes(p4()) == {"listening": 65, "reading": 45, "words": 20,
                                             "writing": 25, "speaking": 25}
    assert sum(planner.levelup_minutes(p4(daily_minutes=60)).values()) == 60
    # the detailed assessment moves time to the skills further from their target
    gaps = p4(detailed=True, current={"listening": 5.0, "reading": 6.5, "writing": 6.5,
                                     "speaking": 5.0})
    m = planner.levelup_minutes(gaps)
    assert m["listening"] > 65 and m["speaking"] > m["writing"]
    assert sum(m.values()) == 180


def test_level_up_is_language_only() -> None:
    i = p4()
    d = SAT
    while planner.phase_on(i, d) == "levelup":
        kind, blocks = day_blocks(i, d)
        if kind == "study":
            assert not EXAM_ONLY & set(codes(blocks)), (d, codes(blocks))
            assert sum(b.minutes for b in blocks) == 180, d
        d += timedelta(days=1)
    assert d == date(2026, 12, 26)


def test_level_up_sources_take_turns() -> None:
    i = p4()  # mean level 5.875: Dalilk's IELTS podcast, intermediate novels, B2 stories
    _, first = day_blocks(i, week(0))
    assert codes(first)[:2] == ["T-VID", "L-EXT"]  # day 0: "how to listen" first
    assert block(first, "L-EXT").content == {"kind": "podcast", "feed": "dalilk_ielts"}
    assert block(first, "R-EXT").content == {"kind": "novel", "level": "intermediate"}
    _, second = day_blocks(i, week(0, 1))
    assert block(second, "L-EXT").content == {"kind": "podcast", "feed": "bbc_6min"}
    assert block(second, "R-STORY").content["kind"] == "stories"
    assert block(second, "R-STORY").content["bucket"] == "b2"
    assert block(second, "T-VID").content["skills"] == ["R"]  # day 1: "how to read"
    _, fourth = day_blocks(i, week(0, 3))
    assert block(fourth, "R-STORY").content["kind"] == "stories"  # the next unread ones
    # the level picks the podcast, the novel and the story source
    low = p4(gate_level=4.5)
    assert block(day_blocks(low, week(0))[1], "L-EXT").content["feed"] == "dalilk_english"
    assert block(day_blocks(low, week(0))[1], "R-EXT").content["level"] == "beginner"
    assert block(day_blocks(low, week(0, 1))[1], "R-STORY").content["bucket"] == "b1"
    high = p4(gate_level=7.0)
    assert block(day_blocks(high, week(0, 1))[1], "R-STORY").content["bucket"] == "c1"
    story = block(day_blocks(p4(gate_level=5.5), week(0, 1))[1], "R-STORY")
    assert story.content == {"kind": "stories", "bucket": "b2",
                             "count": max(1, round(story.minutes / planner.STORY_MINUTES))}


def test_level_up_writing_and_speaking_at_your_level() -> None:
    i = p4(gate_level=5.5)
    genres = [block(day_blocks(i, week(0, k))[1], "W-LANG").content["genre"] for k in range(4)]
    assert genres == ["opinion", "describe", "compare", "story"]
    first = day_blocks(i, week(0))[1]
    assert block(first, "W-LANG").content == {"kind": "writing", "phase": "levelup",
                                              "genre": "opinion", "words": [20, 30]}
    assert block(first, "S-LANG").content == {"kind": "speaking", "phase": "levelup",
                                              "topic": "you", "seconds": 15}
    # v0.0.21 (owner): 30 words at most at the start, a step up every two weeks of level-up
    open_ = p4(gate_level=5.5, exam_date=None)  # no exam date: level-up all along
    ladder = [block(day_blocks(open_, week(w, 1))[1], "W-LANG").content["words"]
              for w in range(0, 12, 2)]
    assert ladder == [[20, 30], [40, 50], [60, 80], [80, 100], [120, 150], [120, 150]]
    talk = [block(day_blocks(open_, week(w, 1))[1], "S-LANG").content["seconds"]
            for w in range(0, 10, 2)]
    assert talk == [15, 30, 45, 60, 60]
    assert block(day_blocks(i, week(1, 3))[1], "W-LANG").content["words"] == [20, 30]
    # the ladder counts from the start of level-up, whatever the level
    high = p4(gate_level=6.5)
    assert block(day_blocks(high, week(0))[1], "W-LANG").content["words"] == [20, 30]
    later = p4(gate_level=5.5, phase="levelup", phase_start=SAT + timedelta(weeks=4))
    assert block(day_blocks(later, week(4))[1], "W-LANG").content["words"] == [20, 30]
    # never a paragraph "about the chapter you read" (owner, 2026-12-21)
    assert all("فصل" not in t for t in planner.TEXT["ar"]["W-LANG.do"].split("."))


def test_podcast_time_in_whole_stages() -> None:
    # Dalilk's podcast = 4 stages x 15 min; the novel or story takes the difference. BBC's
    # 6-minute episodes have no 15-minute stages.
    for make in (p4, ep):
        for daily in (120, 180, 240, 300, 360, 480):
            for n in range(0, 49, 3):
                kind, blocks = day_blocks(make(daily_minutes=daily), SAT + timedelta(days=n))
                if not blocks:
                    continue
                assert sum(b.minutes for b in blocks) in (daily, planner.MOCK_MINUTES)
                for b in blocks:
                    c = b.content or {}
                    if c.get("kind") == "podcast" and c.get("feed") != "bbc_6min":
                        assert b.minutes % planner.STAGE_MINUTES == 0, (daily, n, b)


def test_spelling_and_phrase_videos_only_in_level_up() -> None:
    i = p4()
    assert planner.spelling_weekdays(i) == frozenset({0, 2})
    _, sunday = day_blocks(i, week(0, 1))
    spell = block(sunday, "L-SPELL")
    assert spell.minutes == planner.SPELL_MINUTES
    assert "الأحد" in spell.reason and "التلات" in spell.reason
    assert "رفع المستوى" in spell.reason
    for n in range(0, 49):
        _, blocks = day_blocks(ep(), SAT + timedelta(days=n))
        assert not {"L-SPELL", "S-PHRASE"} & set(codes(blocks)), n


# ---------------------------------------------------------------- exam prep


def test_exam_prep_weeks_follow_dalilks_order() -> None:
    plan = planner.week_plan(ep(exam_date=EXAM12))
    assert plan["weeks"] == 12 and plan["notes"] == [] and plan["prep_start"] == SAT
    assert [t for t, _ in plan["sequence"]] == list(planner.EXAM_ROUND) * 3
    assert [r for _, r in plan["sequence"]] == [1] * 4 + [2] * 8
    assert planner.week_plan(ep())["weeks"] == 8


def test_short_exam_prep_says_what_was_cut() -> None:
    six = planner.week_plan(ep(exam_date=SAT + timedelta(days=45)))
    assert six["notes"] == ["no_consolidation"]
    assert [t for t, _ in six["sequence"]][:4] == list(planner.EXAM_ROUND)
    tiny = ep(exam_date=SAT + timedelta(days=20))
    assert "squeezed" in planner.week_plan(tiny)["notes"]
    seen = {planner.week_info(tiny, SAT + timedelta(days=i))[0] for i in range(16)}
    assert seen == {"L", "R", "W", "S"}


def test_exam_prep_keeps_only_the_word_cards_from_level_up() -> None:
    i = ep()
    for n in range(0, 52):
        d = SAT + timedelta(days=n)
        kind, blocks = day_blocks(i, d)
        assert not LEVELUP_ONLY & set(codes(blocks)), (d, codes(blocks))
        if kind == "study":
            cards = block(blocks, "V-CARDS")
            assert cards.minutes == planner.CARDS_MINUTES
            assert cards.reason == planner.TEXT["ar"]["CARDS2.reason"]


def test_no_two_weekly_mock_any_more() -> None:
    kinds = {day_kind(p4(), SAT + timedelta(days=n)) for n in range(70)}
    assert "mock" not in kinds


def test_listening_week_techniques_then_tests() -> None:
    _, tech = day_blocks(ep(), week(0))
    assert codes(tech)[0] == "T-VID"
    assert tech[0].content["groups"] == ["core", "computer", "high"]  # target 7.0
    assert tech[0].content["skills"] == ["L"]
    _, paper = day_blocks(ep(exam_format="paper"), week(0))
    assert "paper" in paper[0].content["groups"]
    # v0.0.14 (D-044): the official sample questions right after the first round's videos
    sample = block(tech, "P-SAMPLE")
    assert sample.content["series"] == "samples" and sample.content["skills"] == ["listening"]
    _, practice = day_blocks(ep(), week(0, 2))
    assert codes(practice)[:3] == ["P-TEST", "P-VID", "P-REV"]
    assert practice[0].content == {"kind": "tests", "skills": ["listening"],
                                   "series": "practice", "count": 2}
    assert block(practice, "P-REV").content == {"kind": "review", "skill": "listening"}
    _, round2 = day_blocks(ep(), week(4, 2))
    assert round2[0].content["series"] == "practice"
    _, round2_tech = day_blocks(ep(), week(4))
    assert "P-SAMPLE" not in codes(round2_tech)  # the samples are the first round's


def test_writing_week_task1_then_task2_then_a_test() -> None:
    days = [day_blocks(ep(), week(2, i))[1] for i in range(6)]
    assert days[0][0].content["skills"] == ["W1"]
    assert days[1][0].activity_code == "W-T1" and days[1][0].content["count"] == 3
    assert days[1][0].content["test"] is True  # on named questions (D-044)
    assert days[3][0].content["skills"] == ["W2"]
    assert days[4][0].activity_code == "W-T2"
    # the last day: a whole writing test in the lab, Task 1 then Task 2
    assert codes(days[5])[:2] == ["W-T1", "W-T2"]
    assert days[5][0].content["count"] == 1
    assert all("W-STEP" not in codes(d) for d in days)  # writing in full this week


def test_speaking_week() -> None:
    _, first = day_blocks(ep(), week(3))
    assert first[0].content["skills"] == ["S"]
    _, later = day_blocks(ep(), week(3, 1))
    assert codes(later)[:2] == ["S-PRAC", "P-VID"]
    assert later[0].content == {"kind": "speaking", "parts": [1, 2, 3], "test": True}
    assert "S-STEP" not in codes(later)


def test_final_days_use_dalilk_mocks_and_the_official_test() -> None:
    i = p4()
    _, first = day_blocks(i, EXAM12 - timedelta(days=4))
    assert first[0].content["providers"] == ["britishcouncil", "dalilk"]
    _, second = day_blocks(i, EXAM12 - timedelta(days=3))
    assert second[0].content["providers"] == ["dalilk"]
    _, paper = day_blocks(p4(exam_format="paper"), EXAM12 - timedelta(days=4))
    assert paper[0].content["providers"] == ["dalilk"]
    kind, review = day_blocks(i, EXAM12 - timedelta(days=1))
    assert kind == "review" and review[0].content["review"] is True


def test_six_hours_share_every_part() -> None:
    six = ep(daily_minutes=360)
    _, tech = day_blocks(six, week(0))
    assert tech[0].activity_code == "T-VID" and tech[0].minutes == 200  # 60 % of 330
    sample = block(tech, "P-SAMPLE")
    assert sample.content["count"] == 4 and sample.minutes == 32
    assert sum(b.minutes for b in tech) == 360
    _, tests = day_blocks(six, week(0, 2))
    assert tests[0].content["count"] == 4
    assert sum(b.minutes for b in tests) == 360
    kind, final = day_blocks(six, EXAM8 - timedelta(days=3))
    assert kind == "final_mock"
    assert codes(final) == ["MOCK", "MOCK-REV", "T-STRAT"]
    assert sum(b.minutes for b in final) == 360
    _, short_final = day_blocks(ep(), EXAM8 - timedelta(days=3))
    assert codes(short_final) == ["MOCK"]


def test_long_days_are_capped_and_spill_into_review_and_other_tests() -> None:
    long = ep(daily_minutes=630)
    _, tests_day = day_blocks(long, week(0, 2))
    assert tests_day[0].content["count"] == planner.MAX_TESTS
    assert sum(b.minutes for b in tests_day) == 630
    # no podcast or novel in exam prep: the mistakes, then whole reading tests (D-051)
    assert not {"L-EXT", "R-EXT"} & set(codes(tests_day))
    extra = [b for b in tests_day if b.activity_code == "P-TEST" and b.skill == "reading"]
    assert extra and extra[0].content["series"] == "practice"
    assert block(tests_day, "P-REV").minutes >= planner.REV_MAX
    _, tech = day_blocks(long, week(0))
    assert tech[0].minutes == planner.MAX_TECH_VIDEO
    _, writing = day_blocks(long, week(2, 1))
    assert writing[0].content["count"] == planner.MAX_WRITING_TASKS
    assert sum(b.minutes for b in writing) == 630


def test_tests_are_never_cut_down() -> None:
    # a listening test needs 30 min, a reading test 60 (the exam's own time)
    for daily in (90, 120, 150, 180, 240, 360):
        for n in range(0, 56):
            kind, blocks = day_blocks(ep(daily_minutes=daily), SAT + timedelta(days=n))
            for b in blocks:
                if b.activity_code == "P-TEST" and b.skill in planner.REAL_TEST_MINUTES:
                    assert b.minutes >= planner.REAL_TEST_MINUTES[b.skill], (daily, n, b)


def test_word_cards_every_study_day() -> None:
    for make in (p4, ep):
        for daily in (90, 120, 180, 360):
            for n in range(0, 49, 5):
                day = SAT + timedelta(days=n)
                i = make(daily_minutes=daily)
                kind, blocks = day_blocks(i, day)
                if kind != "study":
                    continue
                cards = [b for b in blocks if b.activity_code == "V-CARDS"]
                assert len(cards) == 1, (daily, n)
                assert cards[0].content == {"kind": "cards", "deck": "word"}
                assert sum(b.minutes for b in blocks) == daily
                if make is ep and planner.week_info(i, day)[0] != "W":
                    dev = planner.dev_minutes(daily, planner.ladder_stage(i, day))
                    assert sum(b.minutes for b in blocks if b.activity_code == "W-STEP") == (
                        dev["writing"])
    kind, blocks = day_blocks(p4(daily_minutes=60), SAT + timedelta(days=1))
    assert "V-CARDS" in codes(blocks) and sum(b.minutes for b in blocks) == 60


def test_the_labs_ladder_in_exam_prep() -> None:
    """v0.0.19 (D-050), v0.0.20 (D-051): exam prep warms up writing and speaking every day on
    a ladder A → B → C (its first, second and last third), 5 → 10 → 15 minutes; the exam in
    full in its own weeks. Level-up has no exam-format warm-ups."""
    i = ep(exam_date=EXAM12)  # 12 weeks of exam prep: A weeks 0-3, B 4-7, C 8-11
    def step(day, code):
        b = next((b for b in day_blocks(i, day)[1] if b.activity_code == code), None)
        return (b.content["step"], b.minutes) if b else None
    assert planner.dev_minutes(180, "B") == {"listening": 30, "reading": 10, "writing": 10,
                                             "speaking": 10}
    assert planner.dev_minutes(180, "C") == {"listening": 15, "reading": 15, "writing": 15,
                                             "speaking": 15}
    a = [step(week(w, k), "W-STEP") for w in (0, 1) for k in range(6)]
    assert {x[0] for x in a} == {"A-T1", "A-T2"} and {x[1] for x in a} == {5}
    assert {step(week(0, k), "S-STEP") for k in range(6)} == {("A-P1", 5)}
    assert {step(week(4, k), "S-STEP") for k in range(6)} == {("B-P1", 10), ("B-P2", 10)}
    assert {step(week(5, k), "W-STEP")[0] for k in range(6)} == {"B-T1", "B-T2"}
    _, day = day_blocks(i, week(8, 2))
    s = block(day, "S-STEP")
    assert s.content == {"kind": "speaking", "step": "C-P23", "parts": [2, 3]}
    assert s.minutes == 15
    assert step(week(2, 2), "W-STEP") is None and step(week(2, 2), "S-STEP")
    assert step(week(3, 2), "S-STEP") is None
    assert all(sum(b.minutes for b in day_blocks(i, week(w, 2))[1]) == 180 for w in range(12))
    # level-up: no warm-ups, a writing and a speaking task at your level instead
    _, up = day_blocks(p4(), week(0, 2))
    assert not {"W-STEP", "S-STEP"} & set(codes(up))
    assert {"W-LANG", "S-LANG"} <= set(codes(up))


def test_nothing_repeats_by_accident_over_a_whole_plan() -> None:
    """v0.0.19 (owner, 2026-11-05): the phrase videos on as many days as there are videos, and
    no more "write 5 sentences about your day" or "record a minute about your day"."""
    for left in (10, 3, 0):
        i = p4(phrase_videos_left=left)
        found = 0
        d = SAT
        while d < EXAM12:
            kind, blocks = day_blocks(i, d)
            for b in blocks:
                assert b.activity_code not in ("W-DEV", "S-FLU"), (d, b.activity_code)
                if b.activity_code in ("W-STEP", "S-STEP"):
                    assert b.content and b.content["step"], d
                if b.activity_code == "S-PHRASE":
                    found += 1
            d += timedelta(days=1)
        assert found == left


def test_official_samples_on_short_and_long_technique_days() -> None:
    # v0.0.14 (D-044): a 2-hour day still gets the samples after the videos
    _, short = day_blocks(ep(daily_minutes=120), week(0))
    sample = block(short, "P-SAMPLE")
    assert sample.content["count"] == 4 and short[0].activity_code == "T-VID"
    _, reading = day_blocks(ep(daily_minutes=180), week(1))
    assert block(reading, "P-SAMPLE").content == {
        "kind": "tests", "skills": ["reading"], "series": "samples", "count": 5,
        "minutes": 65}
    for minutes in (120, 180, 360):
        for k in (0, 1):
            _, blocks = day_blocks(ep(daily_minutes=minutes), week(0, k))
            assert sum(b.minutes for b in blocks) == minutes


# ---------------------------------------------------------------- texts and totals


def test_english_texts() -> None:
    _, blocks = day_blocks(ep(lang="en"), week(0))
    assert blocks[0].title == "Listening technique videos"
    _, up = day_blocks(p4(lang="en"), week(0, 2))
    assert up[0].title == "Podcast in four stages"
    assert block(up, "W-LANG").title == "Writing: a paragraph (comparison)"
    _, story = day_blocks(p4(lang="en"), week(0, 1))
    assert block(story, "R-STORY").title == "Reading: a story at your level"
    _, check = day_blocks(p4(lang="en"), week(3))
    assert block(check, "CHECK").title == "Checkpoint"


def test_content_totals_count_the_plan() -> None:
    totals = planner.content_minutes(p4())
    assert totals["days"] > 60
    assert totals["levelup_days"] > 0 and totals["examprep_days"] > 0
    assert totals["podcast"] > 0 and totals["novel"] > 0 and totals["story"] > 0
    assert totals["checkpoints"] == 2  # weeks 3 and 6 of level-up
    assert totals["video"] > 0 and totals["tests"] > 0
    assert totals["writing_t1"] > 0 and totals["writing_t2"] > 0
    assert totals["full_tests"] == 3
    assert totals["phrase_videos"] > 0


def test_summary_has_week_plan_and_content(client: TestClient) -> None:
    _setup(client)
    client.put("/api/v1/settings", json={"exam_format": "paper"})
    today = date.today()
    data = client.get("/api/v1/plan/summary", params={"today": today.isoformat()}).json()
    assert data["exam_format"] == "paper"
    assert data["week_plan"]["notes"] == ["open_levelup"]  # no exam date: level-up stays open
    assert {"episodes", "novels", "stories", "checkpoints", "videos", "video_hours", "tests",
            "writing_t1"} <= set(data["content"])
    day = client.get("/api/v1/plan/day", params={"date": today.isoformat()}).json()
    assert any(t["content"] for t in day["tasks"])
    exam = (today + timedelta(days=120)).isoformat()
    client.put("/api/v1/profile", json={**VALID_PROFILE, "exam_date": exam})
    data = client.get("/api/v1/plan/summary", params={"today": today.isoformat()}).json()
    assert data["week_plan"]["sequence"][:4] == [
        "listening:1", "reading:1", "writing:1", "speaking:1"]
    assert data["week_plan"]["prep_start"] > today.isoformat()
    assert data["week_plan"]["current"] is None


def test_phase_from_the_gate_and_the_learners_choice(client: TestClient) -> None:
    _setup(client)  # self-estimates 6.0/6.5/5.5/5.5 -> 6.0 overall, target 7.5
    today = date.today().isoformat()
    status = client.get("/api/v1/phase", params={"today": today}).json()
    assert status["phase"] == "levelup" and status["derived"] is True
    assert status["gate"]["source"] == "self" and status["gate"]["level"] == 6.0
    assert status["ready"] is False and status["can_start_prep"] is False
    assert status["decision_due"] is False and status["prep_deadline"] is None
    # Dalilk's 13English: the gate reads its approximate score
    r = client.post("/api/v1/placements", json={
        "test": "dalilk_13english", "level_label": "Upper Intermediate", "approx_band": 7.0,
        "taken_on": today})
    assert r.status_code == 201
    client.post("/api/v1/placements", json={
        "test": "dalilk_3min", "level_label": "B2", "taken_on": today})
    status = client.get("/api/v1/phase", params={"today": today}).json()
    assert status["gate"]["source"] == "dalilk" and status["gate"]["level"] == 7.0
    assert status["gate"]["speaking_label"] == "B2"
    assert status["ready"] is True
    # old installs follow the gate until a phase is chosen
    assert status["phase"] == "examprep" and status["derived"] is True
    chosen = client.post("/api/v1/phase", json={"phase": "levelup", "today": today}).json()
    assert chosen["phase"] == "levelup" and chosen["derived"] is False
    assert chosen["can_start_prep"] is True
    assert chosen["next_checkpoint"] > today and chosen["checkpoint_today"] is False
    day = client.get("/api/v1/plan/day", params={"date": today}).json()
    assert not EXAM_ONLY & {t["activity_code"] for t in day["tasks"]}
    prep = client.post("/api/v1/phase", json={"phase": "examprep", "today": today}).json()
    assert prep["phase"] == "examprep" and prep["since"] == today
    bad = client.post("/api/v1/phase", json={"phase": "later", "today": today})
    assert bad.status_code == 422


def test_checkpoint_day_says_the_following_one(client: TestClient) -> None:
    _setup(client)
    # Monday to Friday from a Monday three weeks back: today is a checkpoint
    today = date(2026, 12, 21)
    client.put("/api/v1/settings", json={"study_weekdays": [1, 2, 3, 4, 5], "phase": "levelup",
                                         "phase_start": "2026-11-30"})
    status = client.get("/api/v1/phase", params={"today": today.isoformat()}).json()
    assert status["checkpoint_today"] is True
    assert status["next_checkpoint"] == "2027-01-11"
    day = client.get("/api/v1/plan/day", params={"date": today.isoformat(),
                                                 "today": today.isoformat()}).json()
    assert day["tasks"][0]["activity_code"] == "CHECK"


def test_the_detailed_assessment_beats_the_quick_test(client: TestClient) -> None:
    _setup(client)
    today = date.today().isoformat()
    client.post("/api/v1/placements", json={
        "test": "dalilk_13english", "level_label": "Intermediate", "approx_band": 5.5,
        "taken_on": today})
    r = client.post("/api/v1/skill-levels", json={"entries": [
        {"skill": "listening", "band": 7.0, "source_type": "practice_site",
         "source_note": "IELTS Mock Test 2026 January - Listening 1"},
        {"skill": "reading", "band": 7.0, "source_type": "practice_site",
         "source_note": "IELTS Mock Test 2025 September - Reading 1"},
        {"skill": "writing", "band": 7.0, "source_type": "ai_tutor", "source_note": "Task 2"},
        {"skill": "speaking", "band": 7.0, "source_type": "ai_tutor", "source_note": "Parts 1-3"},
    ]})
    assert r.status_code == 200
    gate = client.get("/api/v1/phase", params={"today": today}).json()["gate"]
    assert gate["source"] == "detailed" and gate["level"] == 7.0 and gate["detailed"] is True
    assert gate["bands"] == dict.fromkeys(SKILLS, 7.0)


# ---------------------------------------------------------------- v0.0.21 feasibility

SAT_TO_THU = frozenset({6, 0, 1, 2, 3, 4})


def test_feasibility_says_the_least_daily_time() -> None:
    # 5.5 → 7.0 is 150 hours; level-up to 6.5 (100 hours) before the last 5 weeks
    r = planner.feasibility(date(2026, 12, 21), 5.5, 7.0, date(2027, 3, 20), 180, SAT_TO_THU)
    assert r["total_hours"] == 150 and r["levelup_hours"] == 100
    assert r["fits"] is True and r["min_daily_minutes"] == 150
    assert r["min_daily_minutes"] % 30 == 0
    assert r["levelup_weeks"] == 6  # 100 h at 18 h a week
    assert r["prep_deadline"] == date(2027, 2, 13)
    assert r["options"] == {"daily_minutes": None, "exam_date": None, "target": None}


def test_feasibility_gives_three_ways_out() -> None:
    r = planner.feasibility(date(2026, 12, 21), 5.5, 7.0, date(2027, 3, 20), 90, SAT_TO_THU)
    assert r["fits"] is False and r["min_daily_minutes"] == 150
    opt = r["options"]
    assert opt["daily_minutes"] == 150
    later = planner.feasibility(date(2026, 12, 21), 5.5, 7.0, opt["exam_date"], 90, SAT_TO_THU)
    day_before = planner.feasibility(date(2026, 12, 21), 5.5, 7.0,
                                     opt["exam_date"] - timedelta(days=1), 90, SAT_TO_THU)
    assert later["fits"] is True and day_before["fits"] is False  # the earliest that fits
    assert opt["target"] == 6.5
    lower = planner.feasibility(date(2026, 12, 21), 5.5, 6.5, date(2027, 3, 20), 90, SAT_TO_THU)
    assert lower["fits"] is True


def test_feasibility_without_level_or_exam_date() -> None:
    none = planner.feasibility(date(2026, 12, 21), None, 7.0, date(2027, 3, 20), 120, SAT_TO_THU)
    assert none["fits"] is None and none["gap"] is None
    open_ = planner.feasibility(date(2026, 12, 21), 5.5, 7.0, None, 180, SAT_TO_THU)
    assert open_["fits"] is None and open_["levelup_weeks"] == 6
    ready = planner.feasibility(date(2026, 12, 21), 6.5, 7.0, date(2027, 3, 20), 60, SAT_TO_THU)
    assert ready["ready"] is True and ready["levelup_hours"] == 0 and ready["fits"] is True


def test_feasibility_when_the_exam_is_too_close() -> None:
    r = planner.feasibility(date(2026, 12, 21), 4.0, 7.0, date(2027, 1, 10), 60, SAT_TO_THU)
    assert r["fits"] is False and r["impossible"] is True and r["min_daily_minutes"] is None
    assert r["options"]["daily_minutes"] is None
    assert r["options"]["exam_date"] is not None


def test_feasibility_endpoint_needs_no_profile(client: TestClient) -> None:
    res = client.post("/api/v1/plan/feasibility", json={
        "today": "2026-12-21", "level": 5.5, "target": 7.0, "exam_date": "2027-03-20",
        "study_weekdays": [6, 0, 1, 2, 3, 4], "daily_minutes": 90})
    assert res.status_code == 200
    body = res.json()
    assert body["fits"] is False and body["min_daily_minutes"] == 150
    assert body["prep_deadline"] == "2027-02-13" and body["options"]["exam_date"] > "2027-03-20"


def test_levelup_weeks_run_to_the_gate(client: TestClient) -> None:
    _setup(client, target_overall=7.0, study_minutes_per_day=180, study_days_per_week=6)
    today = date.today().isoformat()
    client.post("/api/v1/placements", json={
        "test": "dalilk_13english", "level_label": "Intermediate", "approx_band": 5.5,
        "taken_on": today})
    status = client.get("/api/v1/phase", params={"today": today}).json()
    assert status["gap"] == 1.5
    assert status["levelup_weeks"] == 6  # (1.5 - 0.5) × 100 h at 18 h a week, not 9
