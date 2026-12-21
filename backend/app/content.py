"""Content catalogue for planner-4 (D-036): videos, novels, practice tests and (v0.0.21)
short stories.

The CSV files in content/catalog/items/ hold facts only (ids, titles, durations, levels,
URLs). They are synced into `content_items` at start; the owner's progress (started,
completed) is never touched by a sync. Items that disappear from the catalogue are kept
but marked inactive.
"""

import csv
import json
import logging
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog import catalog_dir
from app.db import utcnow
from app.models import ContentItem

log = logging.getLogger("ielts_pilot.content")

NOVEL_LEVELS = ("beginner", "intermediate", "upper")
STORY_BUCKETS = ("b1", "b2", "c1")  # IELTS 4-5, 5.5-6.5, 7-8 (phase.ts BUCKETS)
PUBLUU = "https://publuu.com/flip-book/232773/{id}/page/1?embed"
YOUTUBE = "https://www.youtube.com/watch?v={id}"


def items_dir() -> Path:
    return catalog_dir() / "items"


def _read(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        log.warning("content catalogue missing: %s", path)
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


_NOTES: dict[str, str] | None = None
SKILL_AR = {"L": "الاستماع", "R": "القراءة", "W1": "Task 1", "W2": "Task 2", "S": "المحادثة"}


def video_note(key: str, group: str, skill: str) -> str:
    """One line on what a video gives (owner, 2026-11-03): our own wording from its title
    (content/catalog/items/video_notes.csv), or a line for its kind."""
    global _NOTES
    if _NOTES is None:
        _NOTES = {r["video_id"]: r["note_ar"] for r in _read(items_dir() / "video_notes.csv")}
    if key in _NOTES:
        return _NOTES[key]
    if group == "practice":
        part = SKILL_AR.get(skill, "الامتحان")
        return f"حل عملي على {part}: حل مع الفيديو، ووقّف وحل لوحدك قبل الإجابة."
    if group == "phrases":
        return "عبارات يومية جاهزة للكلام: ردّدها بصوت عالي ورا الفيديو."
    return ""


def catalogue(directory: Path | None = None) -> list[dict]:
    directory = directory or items_dir()
    rows: list[dict] = []
    for r in _read(directory / "videos.csv"):
        rows.append(
            {
                "kind": "video",
                "key": r["video_id"].strip(),
                "title": r["title"].strip(),
                "grp": r["group"].strip(),
                "skill": r["skill"].strip(),
                "level": "",
                "provider": "youtube",
                "sort": int(r["order"]),
                "duration_seconds": int(r["duration_seconds"]),
                "url": YOUTUBE.format(id=r["video_id"].strip()),
            }
        )
    for r in _read(directory / "novels.csv"):
        rows.append(
            {
                "kind": "novel",
                "key": r["book_id"].strip(),
                "title": r["title"].strip(),
                "grp": "",
                "skill": "reading",
                "level": r["level"].strip(),
                "provider": "dalilk",
                "sort": int(r["order"]),
                "duration_seconds": None,
                "url": PUBLUU.format(id=r["book_id"].strip()),
            }
        )
    # v0.0.21 (owner, 2026-12-21): short stories by band — titles and links only (D-036),
    # each read on its own site, one at a time, never twice
    for r in _read(directory / "stories.csv"):
        rows.append(
            {
                "kind": "story",
                "key": r["story_id"].strip(),
                "title": r["title"].strip(),
                "grp": r["source"].strip(),
                "skill": "reading",
                "level": r["bucket"].strip(),
                "provider": r["source"].strip(),
                "sort": int(r["order"]),
                "duration_seconds": None,
                "url": r["url"].strip(),
                "meta_json": json.dumps({"story": r["story"].strip(), "cefr": r["cefr"].strip()},
                                        sort_keys=True, ensure_ascii=False),
            }
        )
    for r in _read(directory / "practice_tests.csv"):
        meta = {k: (r.get(k) or "").strip() for k in TEST_META}
        meta = {k: (int(v) if k == "part" else v) for k, v in meta.items() if v}
        rows.append(
            {
                "kind": "test",
                "key": r["test_key"].strip(),
                "title": r["title"].strip(),
                "grp": (r.get("group") or "").strip(),
                "skill": r["skill"].strip(),
                "level": "",
                "provider": r["provider"].strip(),
                "sort": int(r["order"]),
                "duration_seconds": int(r["minutes"]) * 60,
                "url": r["url"].strip(),
                "meta_json": json.dumps(meta, sort_keys=True) if meta else None,
            }
        )
    return rows


# v0.0.14 (owner, 2026-11-03, D-044): tests by name, in the order of the approved map
# (docs/research/tests_map.md). Each test once; one done goes on to the next.
REAL_TEST_MINUTES = {"listening": 30, "reading": 60}  # the exam's own time (planner too)
TEST_META = ("part", "qtype", "answer_url", "transcript_url", "format")
# official samples first (technique days), then the full tests of the practice days
SERIES = {
    "samples": [("official", "sample")],
    "practice": [("official", "full"), ("engnovate", None), ("ieltsonlinetests", None)],
    # the labs: the official question first, then Cambridge 21, 20, 19, then the rest
    "lab": [("official", None), ("engnovate", None), ("ieltsonlinetests", None)],
}


def meta(item: ContentItem) -> dict:
    try:
        return json.loads(item.meta_json) if item.meta_json else {}
    except ValueError:
        return {}


def test_kind(item: ContentItem) -> str:
    """"sample" for an official sample question (a part of a test), else "full"."""
    return "sample" if item.provider == "official" and item.grp == "sample" else "full"


def series_order(rows: list[ContentItem], series: str) -> list[ContentItem]:
    """The rows of a test series in its order (rows outside the series are left out)."""
    steps = SERIES.get(series, [])

    def rank(r: ContentItem) -> int | None:
        for i, (provider, grp) in enumerate(steps):
            if r.provider == provider and (grp is None or r.grp == grp):
                return i
        return None

    ranked = [(rank(r), r) for r in rows]
    return [r for k, r in sorted((x for x in ranked if x[0] is not None),
                                 key=lambda x: (x[0], x[1].sort))]


def sync(session: Session, directory: Path | None = None) -> int:
    now = utcnow()
    existing = {(c.kind, c.key): c for c in session.scalars(select(ContentItem))}
    seen: set[tuple[str, str]] = set()
    changed = 0
    for row in catalogue(directory):
        k = (row["kind"], row["key"])
        seen.add(k)
        current = existing.get(k)
        if current is None:
            session.add(ContentItem(active=True, created_at=now, updated_at=now, **row))
            changed += 1
        elif not current.active or any(getattr(current, f) != v for f, v in row.items()):
            for f, v in row.items():
                setattr(current, f, v)
            current.active = True
            current.updated_at = now
            changed += 1
    for k, item in existing.items():
        if k not in seen and item.active:
            item.active = False
            item.updated_at = now
            changed += 1
    return changed


def story_key(item: ContentItem) -> str:
    return meta(item).get("story", item.key)


def _stories(session: Session, base, bucket: str | None, providers: list[str] | None,
             limit: int | None) -> list[ContentItem]:
    """The next stories: the band asked for, then the bands above, then the ones below once
    those are read. A story read at one band is not offered again at another (the British
    Council tells the same story at A2/B1 and B2/C1)."""
    done = {story_key(c) for c in session.scalars(
        select(ContentItem).where(ContentItem.kind == "story",
                                  ContentItem.completed_at.is_not(None)))}
    start = STORY_BUCKETS.index(bucket) if bucket in STORY_BUCKETS else 0
    order = list(STORY_BUCKETS[start:]) + list(reversed(STORY_BUCKETS[:start]))
    if providers:
        base = base.where(ContentItem.provider.in_(providers))
    for lv in order:
        found = [c for c in session.scalars(base.where(ContentItem.level == lv)
                                            .order_by(ContentItem.sort))
                 if c.completed_at is not None or story_key(c) not in done]
        if found:
            return found[: limit or 1]
    return []


def novel_level(mean_band: float | None) -> str:
    """Dalilk's three novel levels from the learner's mean band (CURRICULUM §4b)."""
    if mean_band is None or mean_band < 5.0:
        return "beginner"
    if mean_band <= 6.0:
        return "intermediate"
    return "upper"


def queue(
    session: Session,
    kind: str,
    *,
    groups: list[str] | None = None,
    skills: list[str] | None = None,
    providers: list[str] | None = None,
    level: str | None = None,
    minutes: int | None = None,
    limit: int | None = None,
    include_done: bool = False,
    series: str | None = None,
) -> list[ContentItem]:
    """The next unfinished items of a kind, in catalogue order (each item once).

    Videos: filtered by group and skill, taken until `minutes` is filled (at least one).
    Tests: by skill, providers in the given order. Novels: the level asked for, else the
    next level up when that level is finished.
    """
    base = select(ContentItem).where(ContentItem.kind == kind, ContentItem.active.is_(True))
    if not include_done:  # the review day may show watched technique videos again
        base = base.where(ContentItem.completed_at.is_(None))
    if skills:
        base = base.where(ContentItem.skill.in_(skills))
    if groups:
        base = base.where(ContentItem.grp.in_(groups))
    if kind == "story":
        return _stories(session, base, level, providers, limit)
    if kind == "novel":
        levels = list(NOVEL_LEVELS[NOVEL_LEVELS.index(level) :]) if level else list(NOVEL_LEVELS)
        for lv in levels:
            found = list(
                session.scalars(base.where(ContentItem.level == lv).order_by(ContentItem.sort))
            )
            if found:
                return found[: limit or 1]
        return []
    rows = list(session.scalars(base.order_by(ContentItem.sort)))
    if kind == "test" and series:
        rows = series_order(rows, series)
        real = REAL_TEST_MINUTES.get(skills[0]) if skills and len(skills) == 1 else None
        if not rows and series == "samples" and minutes and real and minutes >= real:
            # the samples were done before: the next full test, when the task has its time
            rows = series_order(
                list(session.scalars(base.order_by(ContentItem.sort))), "practice")[:1]
    elif kind == "test" and providers:
        rank = {p: i for i, p in enumerate(providers)}
        rows = [r for r in rows if r.provider in rank]
        rows.sort(key=lambda r: (rank[r.provider], r.sort))
    if kind == "video" and groups:
        rank = {g: i for i, g in enumerate(groups)}
        rows.sort(key=lambda r: (rank.get(r.grp, 99), r.sort))
    if minutes is not None and kind == "video":
        # in order, skipping videos that do not fit the time left (they come on a day
        # with more time); when none fits, the next one comes alone
        picked: list[ContentItem] = []
        left = minutes * 60
        for r in rows:
            length = r.duration_seconds or 0
            if length <= left:
                picked.append(r)
                left -= length
        rows = picked or rows[:1]
    return rows[:limit] if limit else rows
