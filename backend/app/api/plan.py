"""Owner settings, the hours-to-goal estimate, and the day-by-day plan (planner-3)."""

import json
import math
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import planner
from app.context import AppContext, Ctx
from app.db import utcnow
from app.models import (
    SKILLS,
    AppSetting,
    ContentItem,
    LearnerProfile,
    PlacementResult,
    PlanTask,
    PodcastEpisode,
    Resource,
    SkillLevel,
    StudySession,
)
from app.schemas import (
    EstimateIn,
    FeasibilityIn,
    PhaseIn,
    PlanTaskOut,
    RestartIn,
    SettingsIO,
    SkipIn,
)

router = APIRouter(prefix="/api/v1")

DEFAULTS = {
    "web_keep_signin": None,
    "hours_per_band": 100,  # owner, 2026-11-03: fixed at 100 hours per band (D-043)
    "study_weekdays": None,
    "break_every_minutes": 50,
    "break_minutes": 10,
    "plan_start": None,
    "interlude_seconds": 60,
    "exam_format": None,  # D-037: asked in setup; planner-4 assumes "computer" until set
    # D-026/D-042: the AI site the tutor prompt is pasted into; v0.0.21 (owner, 2026-12-21):
    # Gemini by default — it read the audio files best in his tests
    "tutor": "gemini",
    # v0.0.20 (D-051): the phase chosen (None: follow the gate), since when, and whether the
    # one-time «know your exam» screen was seen
    "phase": None,
    "phase_start": None,
    "know_exam_seen": None,
    "words_page_next": 1,
    "words_page_day": None,
}
RESTARTED_KEY = "plan_restarted_at"  # set by "start the plan again"; not an owner setting

TZ_QUERY = Query(default=0, ge=-840, le=840, description="JavaScript getTimezoneOffset()")


# ------------------------------------------------------------------------ settings


def _stored(session: Session) -> dict:
    values = dict(DEFAULTS)
    for row in session.scalars(select(AppSetting)):
        if row.key in values:
            values[row.key] = json.loads(row.value_json)
    return values


def _effective(session: Session) -> SettingsIO:
    values = _stored(session)
    profile = session.get(LearnerProfile, 1)
    if profile is not None:
        weekdays = values["study_weekdays"]
        if not weekdays or len(weekdays) != profile.study_days_per_week:
            values["study_weekdays"] = sorted(
                planner.default_weekdays(profile.study_days_per_week)
            )
        if values["plan_start"] is None:
            values["plan_start"] = profile.created_at.date().isoformat()
    return SettingsIO(**values)


@router.get("/settings", response_model=SettingsIO)
def get_settings(ctx: Ctx) -> SettingsIO:
    with ctx.session_factory() as session:
        return _effective(session)


@router.put("/settings", response_model=SettingsIO)
def put_settings(body: SettingsIO, ctx: Ctx) -> SettingsIO:
    now = utcnow()
    with ctx.session_factory.begin() as session:
        for key, value in body.model_dump(mode="json", exclude_unset=True).items():
            _set_value(session, key, value, now)
        if body.study_weekdays is not None:
            profile = session.get(LearnerProfile, 1)
            if profile is not None:
                profile.study_days_per_week = len(body.study_weekdays)
                profile.updated_at = now
    with ctx.session_factory() as session:
        return _effective(session)


# ------------------------------------------------------------------------ inputs


def _current_levels(session: Session) -> tuple[dict[str, float | None], datetime | None]:
    """Latest band per skill; a skill without one falls back to the latest Dalilk
    13English estimate. Also returns when the newest measurement was recorded."""
    current: dict[str, float | None] = {}
    newest: datetime | None = None
    for skill in SKILLS:
        row = session.scalars(
            select(SkillLevel)
            .where(SkillLevel.skill == skill)
            .order_by(SkillLevel.recorded_at.desc(), SkillLevel.id.desc())
            .limit(1)
        ).first()
        current[skill] = row.band if row else None
        if row and (newest is None or row.recorded_at > newest):
            newest = row.recorded_at
    if any(b is None for b in current.values()):
        placement = session.scalars(
            select(PlacementResult)
            .where(PlacementResult.test == "dalilk_13english")
            .where(PlacementResult.approx_band.is_not(None))
            .order_by(PlacementResult.taken_on.desc(), PlacementResult.id.desc())
            .limit(1)
        ).first()
        if placement is not None:
            for skill, band in current.items():
                if band is None:
                    current[skill] = placement.approx_band
            if newest is None:
                newest = placement.created_at
    return current, newest


def _hours_since(session: Session, since: datetime | None) -> float:
    query = select(func.coalesce(func.sum(StudySession.active_seconds), 0)).where(
        StudySession.state.in_(("confirmed", "running"))
    )
    if since is not None:
        query = query.where(StudySession.started_at >= since)
    return float(session.scalar(query) or 0) / 3600


def _restarted_at(session: Session) -> datetime | None:
    row = session.get(AppSetting, RESTARTED_KEY)
    if row is None:
        return None
    value = datetime.fromisoformat(json.loads(row.value_json))
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _hours_baseline(session: Session) -> datetime | None:
    """Hours count from the newest level measurement or plan restart, whichever is later."""
    _, measured_at = _current_levels(session)
    restarted = _restarted_at(session)
    stamps = [s if s.tzinfo else s.replace(tzinfo=UTC) for s in (measured_at, restarted) if s]
    return max(stamps) if stamps else None


def _set_value(session: Session, key: str, value: object, now: datetime) -> None:
    row = session.get(AppSetting, key)
    if row is None:
        session.add(AppSetting(key=key, value_json=json.dumps(value), updated_at=now))
    else:
        row.value_json = json.dumps(value)
        row.updated_at = now


# ------------------------------------------------------------------------ phases (D-051)

QUICK_SOURCES = ("placement_quiz", "self_estimate")  # not a band per skill of its own


def _gate(session: Session) -> dict:
    """The level the gate reads (D-051): the detailed assessment (a band per skill, newer than
    the last quick test) when there is one, else Dalilk's 13English estimate, else the
    learner's own estimate (flagged). Also the 3-minute speaking test's level name."""
    quick = session.scalars(
        select(PlacementResult).where(PlacementResult.test == "dalilk_13english")
        .where(PlacementResult.approx_band.is_not(None))
        .order_by(PlacementResult.taken_on.desc(), PlacementResult.id.desc()).limit(1)
    ).first()
    speak = session.scalars(
        select(PlacementResult).where(PlacementResult.test == "dalilk_3min")
        .order_by(PlacementResult.taken_on.desc(), PlacementResult.id.desc()).limit(1)
    ).first()
    measured: dict[str, SkillLevel] = {}
    own: dict[str, SkillLevel] = {}
    for skill in SKILLS:
        rows = session.scalars(
            select(SkillLevel).where(SkillLevel.skill == skill)
            .order_by(SkillLevel.recorded_at.desc(), SkillLevel.id.desc())
        ).all()
        hit = next((r for r in rows if r.source_type not in QUICK_SOURCES), None)
        if hit is not None:
            measured[skill] = hit
        mine = next((r for r in rows if r.source_type == "self_estimate"), None)
        if mine is not None:
            own[skill] = mine
    quick_at = quick.created_at if quick else None
    if quick_at is not None and quick_at.tzinfo is None:
        quick_at = quick_at.replace(tzinfo=UTC)

    def _aware(v: datetime) -> datetime:
        return v if v.tzinfo else v.replace(tzinfo=UTC)

    detailed = len(measured) == len(SKILLS) and (
        quick_at is None or all(_aware(r.recorded_at) >= quick_at for r in measured.values()))
    if detailed:
        level, source = planner.ielts_overall([r.band for r in measured.values()]), "detailed"
    elif quick is not None:
        level, source = quick.approx_band, "dalilk"
    elif len(own) == len(SKILLS):
        level, source = planner.ielts_overall([r.band for r in own.values()]), "self"
    else:
        level, source = None, None
    return {
        "level": level,
        "source": source,
        "detailed": detailed,
        "bands": {s: r.band for s, r in measured.items()} if detailed else None,
        "quick_label": quick.level_label if quick else None,
        "quick_on": quick.taken_on.isoformat() if quick else None,
        "speaking_label": speak.level_label if speak else None,
        "speaking_on": speak.taken_on.isoformat() if speak else None,
    }


def _phase(session: Session, settings: SettingsIO, gate: dict, target: float,
           today: date) -> tuple[str, date, bool]:
    """(phase, since, derived): the stored phase, else the gate's answer for old installs."""
    if settings.phase:
        return settings.phase, settings.phase_start or settings.plan_start or today, False
    phase = "examprep" if planner.gate_ready(gate["level"], target) else "levelup"
    return phase, settings.plan_start or today, True


def _inputs(session: Session, today: date) -> planner.PlanInputs:
    profile = session.get(LearnerProfile, 1)
    if profile is None:
        raise HTTPException(404, {"error": "no_profile", "message": "setup not completed"})
    settings = _effective(session)
    current, _ = _current_levels(session)
    gate = _gate(session)
    phase, since, _ = _phase(session, settings, gate, profile.target_overall, today)
    return planner.PlanInputs(
        today=today,
        lang=profile.interface_language,
        target_overall=profile.target_overall,
        targets={s: getattr(profile, f"target_{s}") for s in SKILLS},
        current=current,
        exam_date=profile.exam_date,
        daily_minutes=profile.study_minutes_per_day,
        weekdays=frozenset(settings.study_weekdays or []),
        hours_per_band=planner.HOURS_PER_BAND,
        plan_start=settings.plan_start or today,
        hours_done=_hours_since(session, _hours_baseline(session)),
        exam_format=settings.exam_format or "computer",
        phrase_videos_left=_phrase_videos_left(session, today),
        phase=phase,
        phase_start=since,
        gate_level=gate["level"],
        detailed=gate["detailed"],
    )


def _phrase_videos_left(session: Session, today: date) -> int:
    """v0.0.19: the daily-phrase videos not seen before today (one seen today still counts,
    so today's plan does not change under the learner's feet)."""
    start = datetime.combine(today, datetime.min.time(), tzinfo=UTC)
    return int(session.scalar(
        select(func.count()).select_from(ContentItem).where(
            ContentItem.kind == "video", ContentItem.grp == "phrases",
            ContentItem.active.is_(True),
            (ContentItem.completed_at.is_(None)) | (ContentItem.completed_at >= start),
        )) or 0)


def _content_totals(session: Session | None, inputs: planner.PlanInputs) -> dict:
    """The plan's hours as content (CURRICULUM §4b, plan header). Estimates are flagged."""
    minutes = planner.content_minutes(inputs)
    avg_episode = 11.5
    measured_episode = False
    if session is not None:
        avg = session.scalar(
            select(func.avg(PodcastEpisode.duration_seconds)).where(
                PodcastEpisode.feed == "dalilk_ielts", PodcastEpisode.duration_seconds > 0
            )
        )
        if avg:
            avg_episode, measured_episode = float(avg) / 60, True
    level = planner._mean_level(inputs)
    video_groups = ["core", "computer" if inputs.exam_format == "computer" else "paper",
                    "practice", "high"]
    if level is not None and level < 5.5:
        video_groups.append("low")
    video_seconds = video_count = 0
    if session is not None:
        video_seconds, video_count = session.execute(
            select(func.coalesce(func.sum(ContentItem.duration_seconds), 0), func.count())
            .where(ContentItem.kind == "video", ContentItem.active.is_(True),
                   ContentItem.completed_at.is_(None), ContentItem.grp.in_(video_groups))
        ).one()
    scheduled = minutes["video"] * 60
    if video_seconds > scheduled and video_seconds:
        # only part of the videos fit in the video time of the plan
        ratio = scheduled / video_seconds
        video_count, video_seconds = round(video_count * ratio), scheduled
    return {
        "days": minutes["days"],
        "podcast_minutes": minutes["podcast"],
        # owner, 2026-11-03: a podcast = 4 stages × 15 min = 1 h; a novel = 30 min on average
        "episodes": round(minutes["podcast"] / planner.PODCAST_MINUTES),
        "episode_minutes": round(avg_episode, 1),
        "episode_measured": measured_episode,
        "novel_minutes": minutes["novel"],
        "novels": round(minutes["novel"] / planner.NOVEL_MINUTES),
        # v0.0.20 (D-051): the band-graded stories, the checkpoints and the days by phase
        "story_minutes": minutes["story"],
        "stories": round(minutes["story"] / planner.STORY_MINUTES),
        "checkpoints": minutes["checkpoints"],
        "levelup_days": minutes["levelup_days"],
        "examprep_days": minutes["examprep_days"],
        "videos": int(video_count) + minutes["phrase_videos"],
        "video_hours": round((video_seconds + minutes["phrase_videos"] * 20 * 60) / 3600, 1),
        "tests": minutes["tests"],
        "samples": minutes["samples"],  # v0.0.14: the official sample questions (D-044)
        "speaking": minutes["speaking"],  # v0.0.17: speaking-lab tasks
        "warmup_writing": minutes["warmup_writing"],  # v0.0.19: the ladder's warm-ups
        "warmup_speaking": minutes["warmup_speaking"],
        "full_tests": minutes["full_tests"],
        "writing_t1": minutes["writing_t1"],
        "writing_t2": minutes["writing_t2"],
    }


def _estimate_dict(inputs: planner.PlanInputs, session: Session | None = None) -> dict:
    est = planner.estimate(inputs)
    data = est.__dict__.copy()
    plan = planner.week_plan(inputs)
    plan["sequence"] = [f"{t}:{r}" for t, r in plan["sequence"]]
    ps = plan.pop("prep_start")
    plan["prep_start"] = ps.isoformat() if ps else None
    plan["current"] = (
        (planner.week_start(inputs.today) - planner.week_start(ps)).days // 7
        if ps is not None and inputs.today >= ps else None
    )
    data["week_plan"] = plan
    data["exam_format"] = inputs.exam_format
    data["content"] = _content_totals(session, inputs)
    data["final_mock_dates"] = [d.isoformat() for d in est.final_mock_dates]
    for key in ("exam_date", "goal_date", "review_date", "earliest_exam_date", "next_mock_date"):
        value = data[key]
        data[key] = value.isoformat() if value else None
    return data


@router.post("/plan/feasibility")
def feasibility_preview(body: FeasibilityIn) -> dict:
    """v0.0.21: the setup's check while the learner types the time and the exam date."""
    data = planner.feasibility(body.today, body.level, body.target, body.exam_date,
                               body.daily_minutes, frozenset(body.study_weekdays))
    for key in ("exam_date", "prep_deadline"):
        data[key] = data[key].isoformat() if data[key] else None
    opt = data["options"]
    opt["exam_date"] = opt["exam_date"].isoformat() if opt["exam_date"] else None
    return data


@router.post("/plan/estimate")
def estimate_preview(body: EstimateIn) -> dict:
    targets = {s: (body.targets or {}).get(s, body.target_overall) for s in SKILLS}
    inputs = planner.PlanInputs(
        today=body.today,
        lang="ar",
        target_overall=body.target_overall,
        targets=targets,
        current={s: body.current.get(s) for s in SKILLS},
        exam_date=body.exam_date,
        daily_minutes=body.daily_minutes,
        weekdays=frozenset(body.study_weekdays),
        hours_per_band=planner.HOURS_PER_BAND,
        plan_start=body.today,
    )
    return _estimate_dict(inputs)


# ------------------------------------------------------------------------ day plan


def _local_bounds(day: date, tz_offset: int) -> tuple[datetime, datetime]:
    """UTC range of a local calendar day (tz_offset as from JS getTimezoneOffset)."""
    start = datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(minutes=tz_offset)
    return start, start + timedelta(days=1)


def _task_out(session: Session, task: PlanTask) -> PlanTaskOut:
    seconds = session.scalar(
        select(func.coalesce(func.sum(StudySession.active_seconds), 0))
        .where(StudySession.plan_task_id == task.id)
        .where(StudySession.state.in_(("confirmed", "running", "unconfirmed")))
    )
    out = PlanTaskOut.model_validate(task, from_attributes=True)
    out.content = json.loads(task.content_json) if task.content_json else None
    out.done_minutes = round(float(seconds or 0) / 60, 1)
    return out


def _resource_ids(session: Session) -> dict[str, int]:
    rows = session.execute(
        select(Resource.catalog_id, Resource.id).where(Resource.catalog_id.is_not(None))
    )
    return {cid: rid for cid, rid in rows}


def _ensure_day(session: Session, inputs: planner.PlanInputs, day: date) -> list[PlanTask]:
    """Stored tasks for the day; (re)generated while none of them has been started."""
    digest = planner.inputs_hash(inputs, day)
    tasks = list(
        session.scalars(
            select(PlanTask).where(PlanTask.plan_date == day).order_by(PlanTask.order_in_day)
        )
    )
    touched = any(t.status != "pending" for t in tasks)
    if tasks and (touched or all(t.inputs_hash == digest for t in tasks)):
        return tasks
    if tasks:
        session.execute(delete(PlanTask).where(PlanTask.plan_date == day))
        session.flush()
    kind, blocks = planner.day_blocks(inputs, day)
    ids = _resource_ids(session)
    now = utcnow()
    tasks = []
    for order, block in enumerate(blocks, start=1):
        task = PlanTask(
            plan_date=day,
            order_in_day=order,
            day_type=kind,
            category=block.category,
            skill=block.skill,
            activity_code=block.activity_code,
            planned_minutes=block.minutes,
            resource_id=ids.get(block.catalog_id) if block.catalog_id else None,
            title=block.title,
            instructions=block.instructions,
            reason=block.reason,
            content_json=json.dumps(block.content) if block.content else None,
            status="pending",
            inputs_hash=digest,
            generator_version=planner.GENERATOR,
            created_at=now,
        )
        session.add(task)
        tasks.append(task)
    session.flush()
    return tasks


def _day_minutes(session: Session, day: date, tz_offset: int) -> float:
    start, end = _local_bounds(day, tz_offset)
    seconds = session.scalar(
        select(func.coalesce(func.sum(StudySession.active_seconds), 0))
        .where(StudySession.state.in_(("confirmed", "running")))
        .where(StudySession.started_at >= start)
        .where(StudySession.started_at < end)
    )
    return float(seconds or 0) / 60


def _streak(session: Session, inputs: planner.PlanInputs, tz_offset: int) -> int:
    """Study days in a row (rest days skipped) that met the daily goal. Today counts only
    once its goal is met, so an unfinished today does not break the streak."""
    streak = 0
    day = inputs.today
    for _ in range(366):
        if planner.is_study_day(inputs, day):
            met = _day_minutes(session, day, tz_offset) >= inputs.daily_minutes
            if met:
                streak += 1
            elif day != inputs.today:
                break
        day -= timedelta(days=1)
        if day < inputs.plan_start - timedelta(days=1):
            break
    return streak


@router.get("/plan/summary")
def plan_summary(ctx: Ctx, today: date, tz: int = TZ_QUERY) -> dict:
    with ctx.session_factory.begin() as session:
        inputs = _inputs(session, today)
        data = _estimate_dict(inputs, session)
        data["today_kind"] = planner.day_kind(inputs, today)
        data["today_minutes"] = round(_day_minutes(session, today, tz), 1)
        data["streak_days"] = _streak(session, inputs, tz)
        data["focus_skill"] = planner.focus_skill(inputs, today)
        data["weekdays"] = sorted(inputs.weekdays)
        data["spelling_weekdays"] = sorted(planner.spelling_weekdays(inputs))
        last = session.scalar(
            select(func.max(StudySession.started_at)).where(
                StudySession.state.in_(("confirmed", "running"))
            )
        )
        data["last_study_at"] = last.isoformat() if last else None
        restarted = _restarted_at(session)
        data["plan_restarted_at"] = restarted.isoformat() if restarted else None
        return data


@router.post("/plan/restart")
def restart_plan(body: RestartIn, ctx: Ctx) -> dict:
    """Start the plan again from today. History (sessions, levels, finished tasks of earlier
    days) stays; hours studied before now no longer count toward the hours left."""
    now = utcnow()
    with ctx.session_factory.begin() as session:
        profile = session.get(LearnerProfile, 1)
        if profile is None:
            raise HTTPException(404, {"error": "no_profile", "message": "setup not completed"})
        if "exam_date" in body.model_fields_set:
            profile.exam_date = body.exam_date
        if body.study_minutes_per_day is not None:
            profile.study_minutes_per_day = body.study_minutes_per_day
        profile.updated_at = now
        _set_value(session, "plan_start", body.today.isoformat(), now)
        _set_value(session, RESTARTED_KEY, now.isoformat(), now)
        session.execute(delete(PlanTask).where(PlanTask.plan_date >= body.today))
    with ctx.session_factory.begin() as session:
        inputs = _inputs(session, body.today)
        return _estimate_dict(inputs, session)


@router.get("/plan/day")
def plan_day(
    ctx: Ctx, date_: Annotated[date, Query(alias="date")], today: date | None = None
) -> dict:
    """Tasks for a day. Today and later days within a week are stored so they can be
    resumed; further days are a preview."""
    today = today or date_
    with ctx.session_factory.begin() as session:
        inputs = _inputs(session, today)
        kind = planner.day_kind(inputs, date_)
        if date_ < today:
            tasks = list(
                session.scalars(
                    select(PlanTask)
                    .where(PlanTask.plan_date == date_)
                    .order_by(PlanTask.order_in_day)
                )
            )
        elif date_ == today:
            tasks = _ensure_day(session, inputs, date_)
        else:
            _, blocks = planner.day_blocks(inputs, date_)
            return {
                "date": date_.isoformat(),
                "kind": kind,
                "preview": True,
                "tasks": [
                    {"title": b.title, "category": b.category, "skill": b.skill,
                     "activity_code": b.activity_code, "planned_minutes": b.minutes,
                     "content": b.content}
                    for b in blocks
                ],
            }
        return {
            "date": date_.isoformat(),
            "kind": kind,
            "preview": False,
            "tasks": [_task_out(session, t).model_dump(mode="json") for t in tasks],
        }


def _get_task(session: Session, task_id: int) -> PlanTask:
    task = session.get(PlanTask, task_id)
    if task is None:
        raise HTTPException(404, {"error": "not_found", "message": "no such task"})
    return task


def _set_status(ctx: AppContext, task_id: int, status: str, reason: str | None = None):
    now = utcnow()
    with ctx.session_factory.begin() as session:
        task = _get_task(session, task_id)
        task.status = status
        if status == "in_progress" and task.started_at is None:
            task.started_at = now
        if status in ("done", "skipped"):
            task.completed_at = now
        if status == "pending":
            task.started_at = task.completed_at = None
            task.skip_reason = None
        if status == "skipped":
            task.skip_reason = (reason or "").strip() or None
        session.flush()
        return _task_out(session, task)


@router.post("/plan/tasks/{task_id}/start", response_model=PlanTaskOut)
def start_task(task_id: int, ctx: Ctx) -> PlanTaskOut:
    return _set_status(ctx, task_id, "in_progress")


@router.post("/plan/tasks/{task_id}/done", response_model=PlanTaskOut)
def finish_task(task_id: int, ctx: Ctx) -> PlanTaskOut:
    return _set_status(ctx, task_id, "done")


@router.post("/plan/tasks/{task_id}/skip", response_model=PlanTaskOut)
def skip_task(task_id: int, body: SkipIn, ctx: Ctx) -> PlanTaskOut:
    return _set_status(ctx, task_id, "skipped", body.reason)


@router.post("/plan/tasks/{task_id}/reset", response_model=PlanTaskOut)
def reset_task(task_id: int, ctx: Ctx) -> PlanTaskOut:
    return _set_status(ctx, task_id, "pending")


@router.get("/phase")
def phase_status(ctx: Ctx, today: date) -> dict:
    """Where the learner is (D-051): the phase, the gate's level and its source, the next
    checkpoint, and whether a decision is due (the gate passed, or the exam is too close)."""
    with ctx.session_factory() as session:
        profile = session.get(LearnerProfile, 1)
        if profile is None:
            raise HTTPException(404, {"error": "no_profile", "message": "setup not completed"})
        settings = _effective(session)
        gate = _gate(session)
        phase, since, derived = _phase(session, settings, gate, profile.target_overall, today)
        inputs = _inputs(session, today)
        target = profile.target_overall
        ready = planner.gate_ready(gate["level"], target)
        deadline = planner.prep_deadline(inputs)
        weekly_hours = profile.study_minutes_per_day * len(inputs.weekdays) / 60
        gap = None if gate["level"] is None else max(0.0, target - gate["level"])
        # v0.0.21 (owner, 2026-12-21): level-up runs to the gate (target - 0.5), not the target
        up = None if gap is None else max(0.0, gap - planner.GATE_MARGIN)
        weeks = (None if up is None or weekly_hours <= 0
                 else 0 if up == 0
                 else max(1, math.ceil(up * planner.HOURS_PER_BAND / weekly_hours)))
        check = planner.next_checkpoint(inputs) if phase == "levelup" else None
        checkpoint_today = check == today
        if checkpoint_today:  # the one after today, for "next checkpoint: …"
            check = planner.next_checkpoint(replace(inputs, today=today + timedelta(days=1)))
        return {
            "phase": phase,
            "since": since.isoformat(),
            "derived": derived,
            "gate": gate,
            "target": target,
            "margin": planner.GATE_MARGIN,
            "ready": ready,
            "gap": gap,
            "levelup_weeks": int(weeks) if weeks is not None else None,
            "next_checkpoint": check.isoformat() if check else None,
            "checkpoint_today": checkpoint_today,
            "prep_deadline": deadline.isoformat() if deadline else None,
            "min_prep_weeks": planner.MIN_PREP_WEEKS,
            "check_every_weeks": planner.CHECK_EVERY_WEEKS,
            # the gate passed while in level-up: offer exam prep (and the detailed test first)
            "can_start_prep": phase == "levelup" and ready,
            # the exam is too close for another level-up round: start, postpone or lower
            "decision_due": phase == "levelup" and not ready and deadline is not None
            and today >= deadline,
            "exam_date": profile.exam_date.isoformat() if profile.exam_date else None,
        }


@router.post("/phase")
def set_phase(body: PhaseIn, ctx: Ctx) -> dict:
    """Start a phase from a day: after placement, a checkpoint that passed, or the learner's
    choice when the exam is near. Days already started keep their tasks."""
    now = utcnow()
    with ctx.session_factory.begin() as session:
        if session.get(LearnerProfile, 1) is None:
            raise HTTPException(404, {"error": "no_profile", "message": "setup not completed"})
        _set_value(session, "phase", body.phase, now)
        _set_value(session, "phase_start", body.today.isoformat(), now)
    return phase_status(ctx, body.today)
