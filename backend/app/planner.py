"""The planner: hours-to-goal estimate and day-by-day plan (docs/CURRICULUM.md §4b, §4a).

Planner-12 (v0.0.20, D-051) runs two phases that are never mixed:

* Level-up (رفع المستوى): language only — 60 % listening and reading (Dalilk's podcast and
  BBC's 6 Minute English day about; Dalilk's novels and a story at your band day about), the
  rest word cards, a writing and a speaking task at your level. Every third week a checkpoint
  (Dalilk's two quick tests again, ~15 min).
* Exam prep (التجهيز للامتحان): Dalilk's order, one skill a week (techniques, practice,
  tests), round 1 then round 2; the writing and speaking warm-ups on their ladder A → B → C
  and 10 minutes of word cards from level-up, nothing else.

The gate (D-051): exam prep opens when the overall level (Dalilk's 13English estimate, or the
detailed assessment's bands) is within half a band of the target. With an exam date, the last
MIN_PREP_WEEKS weeks are exam prep by default and the app asks the learner what to do.

Pure functions over PlanInputs, so every rule is unit-tested and explainable:

* Estimate (D-023, D-043): total gap in bands × hours per band gives the hours needed.
* Countdown (D-024): exam −4, −3, −2 are full practice tests; exam −1 a light review.
"""

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

GENERATOR = "planner-13"  # v0.0.21: level-up writing/speaking grow every two weeks
SKILLS = ("listening", "reading", "writing", "speaking")
HOURS_PER_BAND = 100  # owner, 2026-11-03: fixed, not edited, not learned (D-043)
FINAL_MOCK_OFFSETS = (4, 3, 2)  # days before the exam
REVIEW_OFFSET = 1
LAST_STUDY_OFFSET = 5
MOCK_MINUTES = 165  # 30 + 60 + 60 + ~15
REVIEW_MAX_MINUTES = 120
MIN_BLOCK = 5
BIWEEKLY_MOCK_QUIET_DAYS = 10  # no extra mock this close to the final ones
SPELL_MINUTES = 15  # Dalilk spelling challenge, twice a week outside the exam phase
WEEK_ORDER = (6, 0, 1, 2, 3, 4, 5)  # JS weekdays from Saturday
# JavaScript weekday numbers (0 = Sunday … 6 = Saturday); rest days are taken in this
# order when only "days per week" is known: Friday first.
DEFAULT_REST_ORDER = (5, 4, 3, 2, 1, 0, 6)


def js_weekday(d: date) -> int:
    return (d.weekday() + 1) % 7


def week_start(d: date) -> date:
    """Weeks start on Saturday."""
    return d - timedelta(days=(js_weekday(d) + 1) % 7)


def default_weekdays(days_per_week: int) -> frozenset[int]:
    rest = DEFAULT_REST_ORDER[: 7 - max(1, min(7, days_per_week))]
    return frozenset(set(range(7)) - set(rest))


def ielts_overall(bands: list[float]) -> float:
    """IELTS rounding: x.25 goes up to x.5, x.75 up to the next whole band."""
    mean = sum(bands) / len(bands)
    whole = math.floor(mean)
    frac = mean - whole
    if frac < 0.25:
        return float(whole)
    if frac < 0.75:
        return whole + 0.5
    return float(whole + 1)


@dataclass(frozen=True)
class PlanInputs:
    today: date
    lang: str
    target_overall: float
    targets: dict[str, float]
    current: dict[str, float | None]
    exam_date: date | None
    daily_minutes: int
    weekdays: frozenset[int]
    hours_per_band: int
    plan_start: date
    hours_done: float = 0.0
    exam_format: str = "computer"  # D-037: computer | paper
    # v0.0.19: Dalilk's daily-phrase videos not seen before today; the task stops with them
    phrase_videos_left: int = 10
    # v0.0.20 (D-051): the phase the learner is in, since when, the level the gate reads and
    # whether it comes from the detailed assessment (a band per skill) or the quick tests
    phase: str = "levelup"  # levelup | examprep
    phase_start: date | None = None
    gate_level: float | None = None
    detailed: bool = False

    def key(self) -> dict:
        data = asdict(self)
        data.pop("hours_done")
        data.pop("today")
        data["weekdays"] = sorted(self.weekdays)
        return data


def inputs_hash(inputs: PlanInputs, day: date) -> str:
    raw = json.dumps({"day": day, "generator": GENERATOR, **inputs.key()}, default=str,
                     sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


# --------------------------------------------------------------------- level and gap


def known_bands(inputs: PlanInputs) -> dict[str, float]:
    return {s: b for s, b in inputs.current.items() if b is not None and s in SKILLS}


def current_overall(inputs: PlanInputs) -> float | None:
    known = known_bands(inputs)
    return ielts_overall(list(known.values())) if known else None


def skill_gaps(inputs: PlanInputs) -> dict[str, float | None]:
    known = known_bands(inputs)
    return {
        s: (max(0.0, inputs.targets[s] - known[s]) if s in known else None) for s in SKILLS
    }


def exam_weights(inputs: PlanInputs) -> dict[str, float]:
    """Weight w = 0.10 + 0.60 × gap / Σgap (CURRICULUM §4 step 3); 0.25 each if no gap."""
    gaps = {s: (g if g is not None else 0.0) for s, g in skill_gaps(inputs).items()}
    total = sum(gaps.values())
    if total == 0:
        return dict.fromkeys(SKILLS, 0.25)
    return {s: round(0.10 + 0.60 * g / total, 4) for s, g in gaps.items()}


# ------------------------------------------------------------------------ calendar


def is_study_day(inputs: PlanInputs, d: date) -> bool:
    return js_weekday(d) in inputs.weekdays


def study_days(inputs: PlanInputs, start: date, end: date) -> int:
    if end < start:
        return 0
    return sum(
        1 for i in range((end - start).days + 1) if is_study_day(inputs, start + timedelta(i))
    )


def goal_date(inputs: PlanInputs) -> date | None:
    if inputs.exam_date is None:
        return None
    return inputs.exam_date - timedelta(days=max(FINAL_MOCK_OFFSETS))


def last_study_date(inputs: PlanInputs) -> date | None:
    if inputs.exam_date is None:
        return None
    return inputs.exam_date - timedelta(days=LAST_STUDY_OFFSET)


def is_biweekly_mock(inputs: PlanInputs, d: date) -> bool:
    """Last study day of every second week after the plan started."""
    if not is_study_day(inputs, d):
        return False
    weeks = (week_start(d) - week_start(inputs.plan_start)).days // 7
    if weeks % 2 != 1:
        return False
    if inputs.exam_date and (inputs.exam_date - d).days <= BIWEEKLY_MOCK_QUIET_DAYS:
        return False
    end = week_start(d) + timedelta(days=6)
    later = [end - timedelta(i) for i in range((end - d).days)]
    return not any(is_study_day(inputs, x) for x in later)


def day_kind(inputs: PlanInputs, d: date) -> str:
    if inputs.exam_date is not None:
        offset = (inputs.exam_date - d).days
        if offset == 0:
            return "exam"
        if offset < 0:
            return "after_exam"
        if offset in FINAL_MOCK_OFFSETS:
            return "final_mock"
        if offset == REVIEW_OFFSET:
            return "review"
    if not is_study_day(inputs, d):
        return "rest"
    return "study"


def next_mock_date(inputs: PlanInputs) -> date | None:
    for i in range(0, 120):
        d = inputs.today + timedelta(days=i)
        if day_kind(inputs, d) in ("mock", "final_mock"):
            return d
    return None


# ------------------------------------------------------------------------ estimate


@dataclass
class Estimate:
    current_overall: float | None
    current_complete: bool
    target_overall: float
    gap_bands: float | None
    hours_per_band: int
    total_hours: float | None
    hours_done: float
    remaining_hours: float | None
    skill_gaps: dict[str, float | None]
    exam_weights: dict[str, float]
    phase: str
    daily_minutes: int
    split: dict[str, int]
    exam_date: date | None
    goal_date: date | None
    final_mock_dates: list[date]
    review_date: date | None
    study_days_left: int | None
    needed_minutes_per_day: int | None
    feasible: bool | None
    impossible: bool
    suggested_daily_minutes: int | None
    earliest_exam_date: date | None
    reachable_band: float | None
    next_mock_date: date | None = None
    notes: list[str] = field(default_factory=list)


def _ceil_to(value: float, step: int) -> int:
    return int(step * math.ceil(value / step))


def _floor_half(value: float) -> float:
    return math.floor(value * 2) / 2


def earliest_exam(inputs: PlanInputs, remaining_hours: float) -> date | None:
    if inputs.daily_minutes <= 0 or not inputs.weekdays:
        return None
    needed_days = math.ceil(remaining_hours * 60 / inputs.daily_minutes)
    if needed_days == 0:
        return inputs.today + timedelta(days=LAST_STUDY_OFFSET)
    count = 0
    for i in range(0, 3 * 366):
        d = inputs.today + timedelta(days=i)
        if is_study_day(inputs, d):
            count += 1
            if count == needed_days:
                return d + timedelta(days=LAST_STUDY_OFFSET)
    return None


def estimate(inputs: PlanInputs) -> Estimate:
    overall = current_overall(inputs)
    gaps = skill_gaps(inputs)
    known_gaps = [g for g in gaps.values() if g is not None]
    gap = None
    if overall is not None:
        mean_skill_gap = sum(known_gaps) / len(known_gaps) if known_gaps else 0.0
        gap = max(0.0, inputs.target_overall - overall, mean_skill_gap)
    total = None if gap is None else gap * inputs.hours_per_band
    remaining = None if total is None else max(0.0, total - inputs.hours_done)

    last = last_study_date(inputs)
    days_left = None if last is None else study_days(inputs, inputs.today, last)
    needed = feasible = suggested = earliest = reachable = None
    impossible = False
    notes: list[str] = []
    if remaining is not None and days_left is not None:
        if days_left == 0:
            notes.append("no_study_days_left")
            feasible = remaining == 0
        else:
            needed = math.ceil(remaining * 60 / days_left)
            feasible = needed <= inputs.daily_minutes
            impossible = needed > 14 * 60
            if not feasible:
                suggested = min(14 * 60, _ceil_to(needed, 30))
        if not feasible:
            earliest = earliest_exam(inputs, remaining)
            available = days_left * inputs.daily_minutes / 60
            reachable = _floor_half(
                (overall or 0) + (inputs.hours_done + available) / inputs.hours_per_band
            )
            reachable = min(reachable, inputs.target_overall)
    if overall is None:
        notes.append("no_level")
    elif len(known_bands(inputs)) < len(SKILLS):
        notes.append("partial_level")

    return Estimate(
        current_overall=overall,
        current_complete=len(known_bands(inputs)) == len(SKILLS),
        target_overall=inputs.target_overall,
        gap_bands=gap,
        hours_per_band=inputs.hours_per_band,
        total_hours=total,
        hours_done=round(inputs.hours_done, 2),
        remaining_hours=None if remaining is None else round(remaining, 2),
        skill_gaps=gaps,
        exam_weights=exam_weights(inputs),
        phase=phase_of(inputs),
        daily_minutes=inputs.daily_minutes,
        split=daily_split(inputs),
        exam_date=inputs.exam_date,
        goal_date=goal_date(inputs),
        final_mock_dates=(
            [inputs.exam_date - timedelta(days=o) for o in FINAL_MOCK_OFFSETS]
            if inputs.exam_date
            else []
        ),
        review_date=(
            inputs.exam_date - timedelta(days=REVIEW_OFFSET) if inputs.exam_date else None
        ),
        study_days_left=days_left,
        needed_minutes_per_day=needed,
        feasible=feasible,
        impossible=impossible,
        suggested_daily_minutes=suggested,
        earliest_exam_date=earliest,
        reachable_band=reachable,
        next_mock_date=next_mock_date(inputs),
        notes=notes,
    )


# ------------------------------------------------------------------------ day plan

TEXT = {
    "ar": {
        "skill": {
            "listening": "الاستماع",
            "reading": "القراءة",
            "writing": "الكتابة",
            "speaking": "المحادثة",
        },
        # v0.0.20 (owner, 2026-12-21, D-051): two phases
        "phase": {"levelup": "رفع المستوى", "examprep": "التجهيز للامتحان"},
        "levelup.reason": "مرحلة رفع المستوى: لغة بس. 60% استماع وقراءة بيبنوا اللغة لكل المهارات، والباقي كلمات وكتابة ومحادثة.",
        "LANG.reason": "مرحلة رفع المستوى: الكتابة والمحادثة على قد مستواك، من غير وقت امتحان.",
        "L-BBC.title": "6 Minute English (BBC) بالمراحل الأربعة",
        "L-BBC.do": "حلقات 6 Minute English بنفس المراحل الأربعة: اسمع من غير النص، اسمع مع النص، شادوينج، واقرا النص وافهم الكلمات. الحلقة حوالي 6 دقايق، فبتاخد أكتر من حلقة. النص والكلمات من صفحة الحلقة على موقع BBC.",
        "R-STORY.title": "قراءة: قصة على قد مستواك",
        "R-STORY.do": "قصص قصيرة على قد درجتك من British Council وLinguapress، واحدة واحدة، بتتفتح من موقعها جوه البرنامج. اقرا القصة وحل تمارينها، والكلمات الجديدة ضيفها لكروتك. القصة اللي خلّصتها مبترجعش. المرة الجاية فصل من رواية دليلك.",
        "W-LANG.title": "كتابة: فقرة {genre}",
        "W-LANG.do": "سؤال واحد من المدرّس الذكي، وإنت تكتب فقرة {a}–{b} كلمة من غير وقت (المرحلة {n} من {m}، والطول بيزيد كل أسبوعين). المدرّس بيصحّح ويديك فقرة نموذجية بنفس الطول.",
        "S-LANG.title": "محادثة: {topic}",
        "S-LANG.do": "سؤال واحد عن {topic} من المدرّس الذكي، وإجابتك حوالي {s} ثانية بطريقة ROM، من غير وقت امتحان (المرحلة {n} من {m}، والوقت بيزيد كل أسبوعين).",
        "genre": {"opinion": "رأي", "describe": "وصف", "compare": "مقارنة", "story": "قصة"},
        "topic": {"you": "حياتك", "place": "مكان", "person": "شخص", "work": "الشغل أو الدراسة",
                  "travel": "السفر", "memory": "ذكرى", "hobbies": "الهوايات", "food": "الأكل"},
        "CHECK.title": "نقطة التحقق",
        "CHECK.do": "اختبارين دليلك تاني (13English والمحادثة في 3 دقايق)، حوالي ربع ساعة. اكتب اللي الموقع طلّعهولك، والبرنامج يقولك تكمّل رفع المستوى ولا تبدأ التجهيز للامتحان.",
        "CHECK.reason": "كل 3 أسابيع بنقيس مستواك عشان نعرف إمتى تبدأ التجهيز للامتحان.",
        "CARDS2.reason": "من مرحلة رفع المستوى فاضل بس مراجعة الكروت، عشان الكلمات اللي حفظتها ما تتنسيش.",
        "PREV.title": "مراجعة غلطاتك في {skill}",
        "PREV.do": "ارجع لكل سؤال غلطت فيه النهارده وفي الأيام اللي فاتت: ليه غلطت؟ واكتب التركة اللي كانت هتحله في دفتر الغلطات. لو خلّصت، ارجع لفيديو التكنيك بتاع النوع اللي بتغلط فيه أكتر.",
        "weekday": {0: "الأحد", 1: "الاتنين", 2: "التلات", 3: "الأربع", 4: "الخميس",
                    5: "الجمعة", 6: "السبت"},
        "and": " و",
        "L-EXT.title": "بودكاست بالمراحل الأربعة",
        "L-EXT.do": "كل بودكاست ساعة: 4 مراحل كل واحدة ربع ساعة — اسمع من غير PDF، اسمع مع الـ PDF، شادوينج، وقراءة بفهم. لو الوقت خلص في نص البودكاست، بكرة بتكمّل من نفس المرحلة.",
        "L-SPELL.title": "تحدي الإملاء",
        "L-SPELL.do": "اسمع واكتب الكلمات بالحروف الصح — الأسماء والأرقام والتواريخ بتضيّع درجات "
        "في الاستماع لو اتكتبت غلط.",
        "L-SPELL.reason": "الإملاء ليه يومين ثابتين في الأسبوع ({days}) في مرحلة رفع المستوى.",
        "R-EXT.title": "قراءة رواية على مستواك",
        "R-EXT.do": "الرواية حوالي نص ساعة. لو الوقت خلص قبلها، بكرة بتكمّل نفس الرواية. الكلمات الجديدة اكتبها في الملاحظات.",
        "S-FLU.title": "محادثة بصوت عالي",
        "S-FLU.do": "ابدأ بتسجيل دقيقة: اتكلم عن يومك أو عرّف نفسك، واسمع نفسك. وبعدين اختار سؤال أو موقف واتكلم بصوت عالي.",
        "W-REV.title": "كتابة حرة",
        "W-REV.do": "اكتب فقرة 120–150 كلمة عن أي موضوع، وبعدين راجعها وصلّح غلطاتك.",
        "dev.reason": "تطوير دليلك بنسب 30 استماع : 20 قراءة : 5 كتابة : 5 محادثة — ساعة على الأقل كل يوم، وبيكبر مع وقتك.",
        "devL.reason": "أسبوع تطوير الاستماع (خطة دليلك): ساعات التركيز كلها بودكاست على مستواك.",
        "devR.reason": "أسبوع تطوير القراءة (خطة دليلك): ساعات التركيز كلها روايات على مستواك.",
        "round.reason": "أسبوع {skill} (الدورة {round} من خطة دليلك): أول يومين تكنيكات، وبعدها تدريب.",
        "overflow.reason": "باقي وقتك النهارده بعد التدريب: استماع وقراءة (العمود الفقري في خطة دليلك).",
        "PHRASES.title": "عبارات اليوم",
        "PHRASES.do": "5 عبارات من الـ 150 عبارة بتاعة دليلك (موقف واحد): اقلب الكارت، اسمع النطق، وكرّر العبارة بصوت عالي.",
        "PHRASES.reason": "عبارات جاهزة للإيميلات والاجتماعات، 5 كل يوم لحد ما تخلّص الـ 150. 5 دقايق من وقت التركيز.",
        "S-P1.title": "محادثة: Part 1 في المعمل",
        "S-P1.do": "اطلب أسئلة Part 1 من المدرّس، سجّل إجاباتك، اسمع نفسك، وابعت كلامك للمدرّس يصحّحه.",
        "S-P2.title": "محادثة: Part 2 في المعمل",
        "S-P2.do": "كارت Part 2 من المدرّس: دقيقة تحضير ودقيقتين كلام، وبعدين ابعت كلامك للمدرّس يصحّحه.",
        "CARDS.title": "كلمات اليوم",
        "CARDS.do": "كروت الكلمات: المراجعات الأول، وبعدين 15 كلمة جديدة بس من أهم 350 كلمة (مش كلهم مرة واحدة). اقلب الكارت، اسمع النطق، واختار قد إيه كنت فاكرها.",
        "CARDS.reason": "كل كلمة بترجعلك قبل ما تنساها بالظبط (تكرار متباعد). 10 دقايق من وقت التركيز، والتطوير زي ما هو.",
        "MOCKREV.title": "مراجعة غلطات الاختبار",
        "MOCKREV.do": "ارجع لكل سؤال غلطت فيه في الاختبار: ليه غلطت؟ واكتب التركة اللي كانت هتحله.",
        "FOCUS-L.title": "ساعات الاستماع",
        "FOCUS-L.do": "بودكاست ورا بودكاست بالمراحل الأربعة، كل مرحلة ربع ساعة. لو تعبت خد 5 دقايق بريك كل نص ساعة وكمّل.",
        "FOCUS-R.title": "ساعات القراءة",
        "FOCUS-R.do": "رواية ورا رواية على مستواك، كل رواية حوالي نص ساعة. الكلمات الجديدة اكتبها في الملاحظات.",
        "DEVVID.title": "إزاي تبدأ: فيديو قصير",
        "VID.title": "فيديوهات تكنيكات {skill}",
        "VID.do": "الفيديوهات بتشتغل ورا بعض ملء الشاشة. اكتب أهم التركات في الملاحظات.",
        "VID-T1.title": "فيديوهات تكنيكات Task 1",
        "VID-T2.title": "فيديوهات تكنيكات Task 2",
        "PVID.title": "تدريب عملي مع الفيديو ({skill})",
        "PVID.do": "حل مع الفيديو، ووقّف وحل لوحدك قبل ما تشوف الإجابة.",
        "TEST.title": "اختبار {skill} كامل ({n})",
        "TEST.do": "الاختبار بيفتح على طول باسمه. حلّه بالوقت، وصحّح، واكتب عدد الصح والدرجة اللي الموقع طلّعها في المربع: الدرجة بتتسجّل في مستواك.",
        "SAMPLE.title": "نماذج أسئلة رسمية — {skill} ({n})",
        "SAMPLE.do": "بعد الفيديوهات: نماذج الأسئلة الرسمية من ielts.org، كل نموذج نوع سؤال. حل، وافتح ملف الإجابات، واكتب عدد الصح. النماذج بتتسجّل في صفحة «تقدّمي» ومش بتغيّر مستواك.",
        "W-T1x.do": "اكتب {n} إجابة Task 1 في معمل الكتابة، كل واحدة على سؤال باسمه (الرسمي الأول، وبعده Cambridge): 20 دقيقة (150 كلمة على الأقل) + 10 دقايق تصحيح مع المدرّس الذكي.",
        "W-T2x.do": "اكتب {n} إجابة Task 2 في معمل الكتابة، كل واحدة على سؤال باسمه (الرسمي الأول، وبعده Cambridge): 40 دقيقة (250 كلمة على الأقل) + 10 دقايق تصحيح مع المدرّس الذكي.",
        # v0.0.19 (owner, 2026-11-05/28, D-050): the labs from the first day, on a ladder
        "stage": {"A": "المرحلة أ", "B": "المرحلة ب", "C": "المرحلة ج"},
        "W-STEP.title": "تسخين الكتابة: Task {task} · {stage}",
        "S-STEP.title": "تسخين المحادثة: {part} · {stage}",
        "W-STEP.A-T2": "سؤال Task 2 حقيقي، والمطلوب رأيك وسبب في جملتين أو تلاتة بس. ده جزء من المقدمة في الامتحان.",
        "W-STEP.A-T1": "رسم Task 1 حقيقي، والمطلوب جملتين بتقارن فيهم رقمين. دي جملة من فقرة التفاصيل في الامتحان.",
        "W-STEP.B-T2": "فقرة Task 2 كاملة: فكرة ← سبب ← مثال ← نتيجة. دي فقرة من فقرتين في المقال.",
        "W-STEP.B-T1": "مقدمة Task 1 (إعادة صياغة السؤال) والـ Overview (الاتجاه العام).",
        "W-STEP.C-T2": "مقدمة Task 2 وأول فقرة، بالوقت.",
        "W-STEP.C-T1": "مقدمة Task 1 والـ Overview وأول فقرة تفاصيل، بالوقت.",
        "S-STEP.A-P1": "سؤال Part 1 واحد، وإجابتك حوالي نص دقيقة بطريقة ROM.",
        "S-STEP.B-P1": "سؤالين Part 1، سؤال سؤال، بسرعة الامتحان وبطريقة ROM.",
        "S-STEP.B-P2": "Part 2 مصغّر: نص دقيقة تحضير ودقيقة كلام.",
        "S-STEP.C-P23": "Part 2 بوقته الحقيقي (دقيقة تحضير ودقيقتين كلام) وبعده سؤال Part 3، بالأزمنة الثلاثة.",
        "STEP.reason": "كل يوم جزء من شكل الامتحان الحقيقي، وبيكبر كل كام أسبوع لحد ما توصل للامتحان كامل بوقته.",
        "W-DEV.title": "كتابة يومية",
        "W-DEV.do": "اكتب 5 جمل أو أكتر عن يومك أو عن اللي سمعته وقريته النهارده.",
        "S-PHRASE.title": "العبارات اليومية (فيديو)",
        "S-PHRASE.do": "فيديو العبارات اليومية اللي عليه الدور: ردّد العبارات بصوت عالي. كل فيديو مرة واحدة بس.",
        "T-STRAT.title": "تكنيكات {skill}",
        "T-STRAT.do": "اتفرج على فيديو تكنيكات {skill} من سلسلة أهم التكنيكات، واكتب أهم 3 تركات "
        "في الملاحظات.",
        "L-PRAC.title": "تدريب استماع بالوقت",
        "L-PRAC.do": "حل Part أو أكتر من اختبار استماع بالوقت، وبعدين صحّح وشوف السكريبت للأسئلة "
        "اللي غلطت فيها.",
        "R-PRAC.title": "تدريب قراءة بالوقت",
        "R-PRAC.do": "حل قطعة قراءة في 20 دقيقة، وبعدين صحّح وارجع للنص في كل غلطة.",
        "W-T1.title": "تدريب Writing Task 1",
        "W-T1.do": "اكتب Task 1 في 20 دقيقة (150 كلمة على الأقل). بعدها قارنها بنموذج رسمي "
        "من المكتبة.",
        "W-T2.title": "تدريب Writing Task 2",
        "W-T2.do": "اكتب Task 2 في 40 دقيقة (250 كلمة على الأقل). بعدها قارنها بنموذج رسمي "
        "من المكتبة.",
        "S-PRAC.title": "تدريب Speaking بالوقت",
        "S-PRAC.do": "ابدأ بتسجيل دقيقة عن يومك أو عرّف نفسك. وبعدين في معمل المحادثة: أسئلة اختبار باسمه (الرسمي الأول، وبعده Cambridge). جاوب Part 1 و2 و3 بالوقت (Part 2 دقيقة تحضير ودقيقتين كلام)، واكتب كلامك عشان المدرّس الذكي يصحّحه.",
        "exam.reason": "أسبوع {skill} في جزء الامتحان (فرقك فيها {gap}). نفس ترتيب جدول دليلك: "
        "تكنيك الأول، وبعدين تدريب.",
        "MOCK.title": "اختبار تجريبي كامل",
        "MOCK.do": "اختبار كامل بالترتيب وبالوقت (استماع، قراءة، كتابة، محادثة) بيفتح على طول. "
        "سجّل درجاتك بعدها في الإعدادات ← المستوى.",
        "MOCK.reason": "اختبار كل أسبوعين عشان نقيس تقدمك بأرقام حقيقية.",
        "FINAL.reason": "آخر 4 أيام: المفروض تكون وصلت لهدفك، والأيام دي اختبارات كاملة.",
        "REVIEW.title": "مراجعة التكنيكات",
        "REVIEW.do": "مراجعة خفيفة لأهم التكنيكات والتركات في كل قسم بس — "
        "مفيش حاجة جديدة النهارده. نام بدري.",
        "REVIEW.reason": "آخر يوم قبل الامتحان: مراجعة بس.",
    },
    "en": {
        "skill": {
            "listening": "Listening",
            "reading": "Reading",
            "writing": "Writing",
            "speaking": "Speaking",
        },
        # v0.0.20 (owner, 2026-12-21, D-051): two phases
        "phase": {"levelup": "Level-up", "examprep": "Exam prep"},
        "levelup.reason": "Level-up: language only. 60 % listening and reading build the language for every skill; the rest is words, writing and speaking.",
        "LANG.reason": "Level-up: writing and speaking at your level, without exam timing.",
        "L-BBC.title": "6 Minute English (BBC) in four stages",
        "L-BBC.do": "6 Minute English episodes in the same four stages: listen without the transcript, with it, shadowing, then read it and learn the words. An episode is about 6 minutes, so you take more than one. The transcript and words are on the episode's BBC page.",
        "R-STORY.title": "Reading: a story at your level",
        "R-STORY.do": "Short stories at your band from the British Council and Linguapress, one at a time, opened on their own site inside the app. Read each one and do its exercises; add new words to your cards. A story you finished never comes back. Next time: a chapter of a Dalilk novel.",
        "W-LANG.title": "Writing: a paragraph ({genre})",
        "W-LANG.do": "One question from the AI tutor; write a paragraph of {a}–{b} words, no time limit (step {n} of {m}; it grows every two weeks). The tutor marks it and gives you a model paragraph of the same length.",
        "S-LANG.title": "Speaking: {topic}",
        "S-LANG.do": "One question about {topic} from the AI tutor; answer for about {s} seconds using ROM, without exam timing (step {n} of {m}; it grows every two weeks).",
        "genre": {"opinion": "opinion", "describe": "description", "compare": "comparison",
                  "story": "story"},
        "topic": {"you": "your life", "place": "a place", "person": "a person",
                  "work": "work or study", "travel": "travel", "memory": "a memory",
                  "hobbies": "hobbies", "food": "food"},
        "CHECK.title": "Checkpoint",
        "CHECK.do": "Dalilk's two tests again (13English and the 3-minute speaking test), about a quarter of an hour. Type what the site showed; the app tells you whether to keep levelling up or start exam prep.",
        "CHECK.reason": "Every 3 weeks we measure your level to know when exam prep starts.",
        "CARDS2.reason": "From level-up only the card reviews stay, so the words you learnt are not forgotten.",
        "PREV.title": "Review your {skill} mistakes",
        "PREV.do": "Go back to every question you got wrong today and on earlier days: why? Write the trick that would have solved it in the mistakes notebook. If you finish, go back to the technique video of the type you miss most.",
        "weekday": {0: "Sunday", 1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday",
                    5: "Friday", 6: "Saturday"},
        "and": " and ",
        "L-EXT.title": "Podcast in four stages",
        "L-EXT.do": "Each podcast is an hour: four 15-minute stages — listen without the PDF, listen with it, shadowing, then read it for meaning. If time runs out mid-podcast, tomorrow carries on from the same stage.",
        "L-SPELL.title": "Spelling challenge",
        "L-SPELL.do": "Listen and write the words with the right spelling — names, numbers and "
        "dates cost Listening marks when misspelt.",
        "L-SPELL.reason": "Spelling has two fixed days a week ({days}) in level-up.",
        "R-EXT.title": "Read a story at your level",
        "R-EXT.do": "A novel takes about half an hour. If time runs out first, tomorrow carries on with the same one. Note new words.",
        "S-FLU.title": "Speak out loud",
        "S-FLU.do": "Start with a one-minute recording: talk about your day or introduce "
        "yourself, and listen to it. Then pick a question or situation and speak out loud.",
        "W-REV.title": "Free writing",
        "W-REV.do": "Write 120–150 words on any topic, then review and fix mistakes.",
        "dev.reason": "Dalilk's development, 30 listening : 20 reading : 5 writing : 5 speaking — at least an hour every day, growing with your time.",
        "devL.reason": "Listening development week (Dalilk's plan): the focus hours are podcasts at your level.",
        "devR.reason": "Reading development week (Dalilk's plan): the focus hours are novels at your level.",
        "round.reason": "{skill} week (round {round} of Dalilk's plan): two days of techniques, then practice.",
        "overflow.reason": "The rest of today's time after practice: listening and reading (the backbone of Dalilk's plan).",
        "PHRASES.title": "Today's phrases",
        "PHRASES.do": "5 of Dalilk's 150 phrases (one situation): flip the card, hear it, and say the phrase out loud.",
        "PHRASES.reason": "Ready phrases for emails and meetings, 5 a day until all 150 are done. 5 minutes from the focus time.",
        "S-P1.title": "Speaking: Part 1 in the lab",
        "S-P1.do": "Ask the tutor for Part 1 questions, record your answers, listen to yourself, and send what you said for marking.",
        "S-P2.title": "Speaking: Part 2 in the lab",
        "S-P2.do": "A Part 2 card from the tutor: one minute to prepare, two to speak, then send what you said for marking.",
        "CARDS.title": "Today's words",
        "CARDS.do": "Word cards: reviews first, then only 15 new words from the 350 (not all at once). Flip the card, hear it, and say how well you knew it.",
        "CARDS.reason": "Each word comes back just before you would forget it (spaced repetition). 10 minutes from the focus time; development stays as it is.",
        "MOCKREV.title": "Review the test's mistakes",
        "MOCKREV.do": "Go back to every question you missed: why? Note the trick that would have solved it.",
        "FOCUS-L.title": "Listening hours",
        "FOCUS-L.do": "Podcast after podcast in four stages of 15 minutes. If tired, take 5 minutes every half hour.",
        "FOCUS-R.title": "Reading hours",
        "FOCUS-R.do": "Novel after novel at your level, about half an hour each. Note new words.",
        "DEVVID.title": "How to start: a short video",
        "VID.title": "{skill} technique videos",
        "VID.do": "The videos play one after another, full screen. Note the key tricks.",
        "VID-T1.title": "Task 1 technique videos",
        "VID-T2.title": "Task 2 technique videos",
        "PVID.title": "Practice with the video ({skill})",
        "PVID.do": "Solve along; pause and try on your own before the answer.",
        "TEST.title": "Full {skill} test ({n})",
        "TEST.do": "The test opens directly, by name. Do it on time, check it, and type the right answers and the band the site showed in the box: the band goes into your level.",
        "SAMPLE.title": "Official sample questions — {skill} ({n})",
        "SAMPLE.do": "After the videos: the official sample questions from ielts.org, one question type each. Answer, open the answer key and type how many you got right. Samples are kept on «My progress» and do not change your level.",
        "W-T1x.do": "Write {n} Task 1 answers in the writing lab, each on a named question (the official one first, then Cambridge): 20 minutes (at least 150 words) + 10 minutes of marking with the AI tutor.",
        "W-T2x.do": "Write {n} Task 2 answers in the writing lab, each on a named question (the official one first, then Cambridge): 40 minutes (at least 250 words) + 10 minutes of marking with the AI tutor.",
        # v0.0.19 (owner, 2026-11-05/28, D-050)
        "stage": {"A": "stage A", "B": "stage B", "C": "stage C"},
        "W-STEP.title": "Writing warm-up: Task {task} · {stage}",
        "S-STEP.title": "Speaking warm-up: {part} · {stage}",
        "W-STEP.A-T2": "A real Task 2 question; write only your opinion and one reason, in two or three sentences. In the exam this is part of the introduction.",
        "W-STEP.A-T1": "A real Task 1 chart; write two sentences comparing two figures. In the exam this is one sentence of a details paragraph.",
        "W-STEP.B-T2": "One whole Task 2 paragraph: idea → reason → example → result. The essay has two of these.",
        "W-STEP.B-T1": "The Task 1 introduction (the question in your words) and the overview (the main trend).",
        "W-STEP.C-T2": "The Task 2 introduction and the first body paragraph, timed.",
        "W-STEP.C-T1": "The Task 1 introduction, overview and first details paragraph, timed.",
        "S-STEP.A-P1": "One Part 1 question; answer for about half a minute using ROM.",
        "S-STEP.B-P1": "Two Part 1 questions, one at a time, at the exam's pace, using ROM.",
        "S-STEP.B-P2": "A short Part 2: half a minute to prepare and one minute to speak.",
        "S-STEP.C-P23": "Part 2 at its real time (one minute to prepare, two to speak), then a Part 3 question, using the three tenses.",
        "STEP.reason": "Every day a piece of the real exam, growing every few weeks until you do the whole exam at its real time.",
        "W-DEV.title": "Daily writing",
        "W-DEV.do": "Write 5 sentences or more about your day or what you heard and read today.",
        "S-PHRASE.title": "Daily phrases (video)",
        "S-PHRASE.do": "The next daily-phrases video: repeat the phrases out loud. Each video once only.",
        "T-STRAT.title": "{skill} techniques",
        "T-STRAT.do": "Watch the {skill} techniques video and note the top 3 tricks.",
        "L-PRAC.title": "Timed listening practice",
        "L-PRAC.do": "Do one or more Listening parts on time, then check and read the transcript "
        "for the questions you missed.",
        "R-PRAC.title": "Timed reading practice",
        "R-PRAC.do": "Do one passage in 20 minutes, then check and go back to the text for each "
        "mistake.",
        "W-T1.title": "Writing Task 1 practice",
        "W-T1.do": "Write Task 1 in 20 minutes (at least 150 words), then compare with an "
        "official sample from the library.",
        "W-T2.title": "Writing Task 2 practice",
        "W-T2.do": "Write Task 2 in 40 minutes (at least 250 words), then compare with an "
        "official sample from the library.",
        "S-PRAC.title": "Timed speaking practice",
        "S-PRAC.do": "Start with a one-minute recording about your day or yourself. Then, in the "
        "speaking lab, the questions of a named test (the official one first, then Cambridge): "
        "answer Part 1, 2 and 3 on time (Part 2: one minute to prepare, two to speak) and write "
        "what you said for the AI tutor.",
        "exam.reason": "{skill} week in the exam part (your gap: {gap}). Same order as Dalilk's "
        "plan: technique first, then practice.",
        "MOCK.title": "Full practice test",
        "MOCK.do": "A full test in order and on time (Listening, Reading, Writing, Speaking) opens "
        "directly. Record your scores in Settings → Level afterwards.",
        "MOCK.reason": "A full test every two weeks measures your progress with real numbers.",
        "FINAL.reason": "Last 4 days: you should have reached your goal; "
        "these days are full tests.",
        "REVIEW.title": "Techniques review",
        "REVIEW.do": "Light review of the key techniques and tricks for each section only — "
        "nothing new today. Sleep early.",
        "REVIEW.reason": "The day before the exam: review only.",
    },
}

LISTEN_EASY, LISTEN_IELTS = "DLK-11", "DLK-20"
STORIES = "DLK-07"
WORDS = "DLK-04"
PHRASES = "DLK-12"
SPELLING = "DLK-21"
SPEAK_EASY, SPEAK_IELTS = "DLK-13", "DLK-19"
TECHNIQUES = "DLK-17"
PRACTICE_TESTS = ("OFF-01", "ENG-01", "OFF-02")

# planner-4 (CURRICULUM §4b)
DEV_HOUR = 60
STAGE_MINUTES = 15  # one of the podcast's four stages (owner, 2026-11-03)
PODCAST_MINUTES = 4 * STAGE_MINUTES
NOVEL_MINUTES = 30  # a Dalilk novel, on average (owner, 2026-11-03)
CARDS_MINUTES = 10  # word cards every study day, from the focus time (D-041)
PHRASE_MINUTES = 5  # Dalilk's phrases: one situation (5 phrases) a day (owner, D-043)
WRITE_DEV = SPEAK_DEV = 5
PHRASE_VIDEO_MINUTES = 20  # Dalilk's daily-phrases videos average ~19 min
TEST_MINUTES = {"listening": 40, "reading": 75, "writing": 70, "speaking": 20}
REAL_TEST_MINUTES = {"listening": 30, "reading": 60}  # the exam's own time
# v0.0.14 (D-044): the official sample questions on the technique days of the first round,
# about the time one takes with its answer key (8 listening and 10 reading samples)
SAMPLE_MINUTES = {"listening": 8, "reading": 12}
SAMPLES_PER_DAY = {"listening": 4, "reading": 5}
# caps per day, so a very long day does not become 14 tests in a row; the rest of the
# focus time goes to podcast + novels (Dalilk: listening/reading input is the backbone)
MAX_TECH_VIDEO = 240
MAX_TESTS = 4
# focus time in the exam weeks is shared, not given to one thing (owner 2026-11-03)
TECH_SHARE = 0.6  # technique days: 60 % videos, 40 % practice right away
TEST_SHARE = 0.5  # test days: about half the focus time in tests (review included)
WRITE_SHARE = 0.6  # writing days: about 60 % writing answers
MOCK_REVIEW_MAX = 60  # final test days: mistakes review after the full test
MAX_PRACTICE_VIDEO = 120
MAX_WRITING_TASKS = 4
MAX_SPEAKING = 60
T1_MINUTES, T2_MINUTES = 30, 50  # 20 + 10 review, 40 + 10 review
EXAM_ROUND = ("listening", "reading", "writing", "speaking")
DEFAULT_WEEKS = 12
SKILL_CODE = {"listening": "L", "reading": "R", "speaking": "S"}


@dataclass
class Block:
    category: str
    skill: str
    activity_code: str
    minutes: int
    catalog_id: str | None
    title: str
    instructions: str
    reason: str
    content: dict | None = None


def _mean_level(inputs: PlanInputs) -> float | None:
    known = known_bands(inputs)
    return sum(known.values()) / len(known) if known else None


def _round5(x: float) -> int:
    return int(5 * round(x / 5))


def spelling_weekdays(inputs: PlanInputs) -> frozenset[int]:
    """Fixed spelling days: the 2nd and 4th study day of the week (one day with 1-3)."""
    days = [w for w in WEEK_ORDER if w in inputs.weekdays]
    if not days:
        return frozenset()
    if len(days) >= 4:
        return frozenset((days[1], days[3]))
    return frozenset((days[min(1, len(days) - 1)],))


def _weekday_names(t: dict, weekdays: frozenset[int]) -> str:
    return t["and"].join(t["weekday"][w] for w in WEEK_ORDER if w in weekdays)


# ------------------------------------------------------------------ phases (planner-12)
# v0.0.20 (owner, 2026-12-21, D-051): two phases, never mixed. Level-up (language only:
# listening, reading, words, writing and speaking at your level) until the level is at the
# target or half a band under it — the gate —, measured every 3 weeks with Dalilk's two
# quick tests; then exam prep (techniques, question types, timed tests, the labs on their
# ladder). With an exam date, exam prep needs at least MIN_PREP_WEEKS: from that week on the
# plan shows exam prep and the app asks the learner what to do (start, postpone, lower).

MIN_PREP_WEEKS = 5
CHECK_EVERY_WEEKS = 3
CHECK_MINUTES = 15
GATE_MARGIN = 0.5
INPUT_SHARE = 0.6  # level-up: listening and reading build the language for every skill


def gate_ready(level: float | None, target: float) -> bool:
    return level is not None and level >= target - GATE_MARGIN


def prep_deadline(inputs: PlanInputs) -> date | None:
    """The first day of the last MIN_PREP_WEEKS weeks before the exam (None: no exam date)."""
    last = last_study_date(inputs)
    if last is None:
        return None
    return week_start(last) - timedelta(weeks=MIN_PREP_WEEKS - 1)


def prep_start(inputs: PlanInputs) -> date | None:
    if inputs.phase == "examprep":
        return inputs.phase_start or inputs.plan_start
    return prep_deadline(inputs)


def levelup_start(inputs: PlanInputs) -> date:
    if inputs.phase == "levelup" and inputs.phase_start:
        return inputs.phase_start
    return inputs.plan_start


def phase_on(inputs: PlanInputs, d: date) -> str:
    ps = prep_start(inputs)
    return "examprep" if ps is not None and d >= ps else "levelup"


def levelup_index(inputs: PlanInputs, d: date) -> int:
    """Study days of the level-up phase before d (0 on its first study day)."""
    start = levelup_start(inputs)
    if d < start:
        return 0
    return max(0, study_days(inputs, start, d) - 1)


def is_checkpoint_day(inputs: PlanInputs, d: date) -> bool:
    """The first study day of every third week of the level-up phase."""
    if phase_on(inputs, d) != "levelup" or day_kind(inputs, d) != "study":
        return False
    start = levelup_start(inputs)
    weeks = (week_start(d) - week_start(start)).days // 7
    if weeks <= 0 or weeks % CHECK_EVERY_WEEKS:
        return False
    first = next(week_start(d) + timedelta(i) for i in range(7)
                 if is_study_day(inputs, week_start(d) + timedelta(i)))
    return d == first


def next_checkpoint(inputs: PlanInputs) -> date | None:
    for i in range(0, 7 * (CHECK_EVERY_WEEKS + 1)):
        d = inputs.today + timedelta(days=i)
        if phase_on(inputs, d) != "levelup":
            return None
        if is_checkpoint_day(inputs, d):
            return d
    return None


MAX_DAILY_MINUTES = 14 * 60
FEASIBILITY_YEARS = 3


def _calendar(today: date, weekdays: frozenset[int], days: int) -> list[int]:
    """cum[i] = study days from today to today + i - 1 (cum[0] = 0)."""
    cum = [0]
    for i in range(days):
        cum.append(cum[-1] + (js_weekday(today + timedelta(i)) in weekdays))
    return cum


def _exam_windows(today: date, exam: date) -> tuple[date, date]:
    """(prep deadline, last study day) for an exam date, as the plan computes them."""
    last = exam - timedelta(days=LAST_STUDY_OFFSET)
    return week_start(last) - timedelta(weeks=MIN_PREP_WEEKS - 1), last


def feasibility(today: date, level: float | None, target: float, exam_date: date | None,
                daily_minutes: int, weekdays: frozenset[int],
                hours_per_band: int = HOURS_PER_BAND) -> dict:
    """v0.0.21 (owner, 2026-12-21): does the plan fit, and the least daily time that makes it.

    The hours are the fixed 100 per band (D-043). Level-up goes to target - 0.5 (the gate) and
    must end before the last MIN_PREP_WEEKS weeks; all the hours must fit before the last study
    day. The least daily time is the larger of the two needs, rounded up to half an hour. When
    it does not fit: the time that would, the earliest exam date that would at the time typed,
    and the highest target that would by the exam date typed."""
    out: dict = {
        "level": level, "target": target, "gap": None, "total_hours": None,
        "levelup_hours": None, "levelup_weeks": None, "exam_date": exam_date,
        "prep_deadline": None, "prep_weeks": MIN_PREP_WEEKS, "weeks_to_exam": None,
        "levelup_weeks_available": None, "hours_available": None, "study_days_left": None,
        "min_daily_minutes": None,
        "fits": None, "impossible": False, "ready": False,
        "options": {"daily_minutes": None, "exam_date": None, "target": None},
    }
    if level is None:
        return out
    gap = max(0.0, target - level)
    total = gap * hours_per_band
    up = max(0.0, gap - GATE_MARGIN) * hours_per_band
    per_week = daily_minutes * len(weekdays)
    out.update(gap=gap, total_hours=total, levelup_hours=up, ready=gap <= GATE_MARGIN)
    out["levelup_weeks"] = (0 if up == 0 else None if per_week <= 0
                            else math.ceil(up * 60 / per_week))
    if exam_date is None or exam_date <= today:
        return out

    span = (exam_date - today).days + FEASIBILITY_YEARS * 366
    cum = _calendar(today, weekdays, span)

    def days_until(d: date) -> int:  # study days from today to d, d included
        i = (d - today).days + 1
        return 0 if i <= 0 else cum[min(i, len(cum) - 1)]

    def needs(exam: date, up_h: float, total_h: float) -> int | None:
        deadline, last = _exam_windows(today, exam)
        n_up = days_until(deadline - timedelta(days=1))
        n_all = days_until(last)
        need = 0.0
        if up_h > 0:
            if n_up == 0:
                return None
            need = up_h * 60 / n_up
        if total_h > 0:
            if n_all == 0:
                return None
            need = max(need, total_h * 60 / n_all)
        return _ceil_to(need, 30)

    deadline, last = _exam_windows(today, exam_date)
    out["prep_deadline"] = deadline
    out["weeks_to_exam"] = max(0, round((exam_date - today).days / 7))
    out["levelup_weeks_available"] = max(0, (deadline - today).days // 7)
    out["study_days_left"] = days_until(last)
    out["hours_available"] = round(out["study_days_left"] * daily_minutes / 60, 1)
    least = needs(exam_date, up, total)
    out["impossible"] = least is None or least > MAX_DAILY_MINUTES
    out["min_daily_minutes"] = None if out["impossible"] else least
    out["fits"] = not out["impossible"] and daily_minutes >= least
    if out["fits"]:
        return out

    if not out["impossible"]:
        out["options"]["daily_minutes"] = least
    if daily_minutes > 0 and weekdays:
        for i in range(1, FEASIBILITY_YEARS * 366):
            exam = exam_date + timedelta(days=i)
            n = needs(exam, up, total)
            if n is not None and n <= daily_minutes:
                out["options"]["exam_date"] = exam
                break
    t = target - 0.5
    while t > level:
        g = t - level
        n = needs(exam_date, max(0.0, g - GATE_MARGIN) * hours_per_band, g * hours_per_band)
        if n is not None and n <= daily_minutes:
            out["options"]["target"] = t
            break
        t -= 0.5
    return out


def study_weeks(inputs: PlanInputs) -> int | None:
    """Calendar weeks (from Saturday) from the plan start to the last study day."""
    last = last_study_date(inputs)
    if last is None:
        return None
    start = week_start(inputs.plan_start)
    if last < inputs.plan_start:
        return 0
    return (week_start(last) - start).days // 7 + 1


def week_plan(inputs: PlanInputs) -> dict:
    """Exam prep's weeks from its start: one skill a week (Dalilk's order), round 1 then
    round 2 again until the exam; under 4 weeks the days are shared ("squeezed")."""
    ps = prep_start(inputs)
    if ps is None:
        return {"weeks": None, "default": True, "sequence": [], "notes": ["open_levelup"],
                "prep_start": None}
    last = last_study_date(inputs)
    notes: list[str] = []
    if last is None:
        total, default = 2 * len(EXAM_ROUND), True
    else:
        total, default = max(0, (week_start(last) - week_start(ps)).days // 7 + 1), False
    if total >= len(EXAM_ROUND):
        seq = [(s, 1) for s in EXAM_ROUND]
        seq += [(EXAM_ROUND[i % len(EXAM_ROUND)], 2) for i in range(total - len(EXAM_ROUND))]
        if total < 2 * len(EXAM_ROUND):
            notes.append("no_consolidation")
    else:
        seq = []
        notes.append("squeezed")
    return {"weeks": total, "default": default, "sequence": seq, "notes": notes,
            "prep_start": ps}


def _study_days_between(inputs: PlanInputs, start: date, end: date) -> list[date]:
    return [
        start + timedelta(i)
        for i in range((end - start).days + 1)
        if is_study_day(inputs, start + timedelta(i))
    ]


def week_info(inputs: PlanInputs, d: date) -> tuple[str, int, int, int]:
    """(week type, round, k = study-day index in that run, n = study days in the run).
    Level-up days are "up"; exam prep runs Dalilk's skill weeks from its own start."""
    last = last_study_date(inputs)
    if phase_on(inputs, d) == "levelup":
        ws = week_start(d)
        lo = max(ws, levelup_start(inputs))
        hi = ws + timedelta(days=6)
        ps = prep_start(inputs)
        if ps is not None:
            hi = min(hi, ps - timedelta(days=1))
        if last is not None:
            hi = min(hi, last)
        days = _study_days_between(inputs, lo, hi)
        return "up", 0, (days.index(d) if d in days else 0), max(1, len(days))
    plan = week_plan(inputs)
    ps = plan["prep_start"]
    if "squeezed" in plan["notes"] and last is not None:
        days = _study_days_between(inputs, max(ps, inputs.plan_start), last)
        if d not in days:
            return "L", 1, 0, 1
        idx = days.index(d)
        total = len(days)
        bounds = [round(i * total / 4) for i in range(5)]
        part = max(i for i in range(4) if bounds[i] <= idx)
        run = max(1, bounds[part + 1] - bounds[part])
        return EXAM_ROUND[part][0].upper(), 1, idx - bounds[part], run
    i = (week_start(d) - week_start(ps)).days // 7
    seq = plan["sequence"]
    if i < len(seq):
        wtype, rnd = seq[i]
    else:  # no exam date: keep repeating the consolidation round
        wtype, rnd = EXAM_ROUND[(i - len(seq)) % 4], 2
    ws = week_start(d)
    lo = max(ws, ps)
    hi = ws + timedelta(days=6)
    if last is not None:
        hi = min(hi, last)
    days = _study_days_between(inputs, lo, hi)
    k = days.index(d) if d in days else 0
    return wtype[0].upper(), rnd, k, max(1, len(days))


def phase_of(inputs: PlanInputs) -> str:
    return phase_on(inputs, inputs.today)


LADDER = {"A": 1, "B": 2, "C": 3}  # writing and speaking minutes, times the stage's base


def split_dev(dev: int, stage: str = "A") -> dict[str, int]:
    """Development minutes split 30:20:5:5 (writing and speaking each 1/12, at least 5) — the
    extra time of a long final-test day. On the ladder writing and speaking grow from 5 to 10
    to 15 minutes (an hour's development), from the rest of the hour."""
    base = max(WRITE_DEV, _round5(dev / 12)) if dev >= 30 else 0
    out = base * LADDER.get(stage, 1)
    listening = _round5((dev - 2 * base) * 0.6)
    if stage == "C" and dev - 2 * out >= 2 * STAGE_MINUTES:
        rest = dev - 2 * out
        listening = max(STAGE_MINUTES, round(rest / 2 / STAGE_MINUTES) * STAGE_MINUTES)
    listening = min(listening, max(0, dev - 2 * out - 10))
    reading = dev - 2 * out - listening
    return {"listening": listening, "reading": reading, "writing": out, "speaking": out}


def dev_minutes(daily: int, stage: str = "A") -> dict[str, int]:
    """Dalilk's ratio (his 3-hour day: 1 h development + 2 h focus), never under an hour
    (D-039): 2 h -> 30/20/5/5, 3 h -> 30/20/5/5, 6 h -> 60/40/10/10. Exam prep keeps only its
    writing and speaking minutes, the warm-ups of the ladder."""
    dev = min(daily, max(DEV_HOUR, _round5(daily / 3)))
    return split_dev(dev, stage)


def ladder_stage(inputs: PlanInputs, d: date) -> str:
    """v0.0.20: the ladder runs inside exam prep — A its first third, B the second, C the
    last (a squeezed exam prep is all C). Level-up days have no exam-format warm-ups."""
    if phase_on(inputs, d) == "levelup":
        return "A"
    plan = week_plan(inputs)
    seq = plan["sequence"]
    if not seq:
        return "C"
    i = (week_start(d) - week_start(plan["prep_start"])).days // 7
    if i < len(seq) / 3:
        return "A"
    return "B" if i < 2 * len(seq) / 3 else "C"


def levelup_minutes(inputs: PlanInputs) -> dict[str, int]:
    """A level-up day: 60 % listening and reading (60/40), the rest words, writing and
    speaking. With the detailed assessment (a band per skill) the skills further from their
    target get more of each share."""
    daily = inputs.daily_minutes
    inp = _round5(daily * INPUT_SHARE)
    out = daily - inp
    words = 0 if out < 25 else min(20, max(10, _round5(out * 0.3)))
    rest = out - words
    l_share, w_share = 0.6, 0.5
    if inputs.detailed:
        gaps = {k: (v or 0.0) for k, v in skill_gaps(inputs).items()}
        if gaps["listening"] + gaps["reading"] > 0:
            l_share = 0.4 + 0.4 * gaps["listening"] / (gaps["listening"] + gaps["reading"])
        if gaps["writing"] + gaps["speaking"] > 0:
            w_share = 0.3 + 0.4 * gaps["writing"] / (gaps["writing"] + gaps["speaking"])
    listening = _round5(inp * l_share)
    writing = _round5(rest * w_share)
    return {"listening": listening, "reading": inp - listening, "words": words,
            "writing": writing, "speaking": rest - writing}


_PHRASE_DAYS: dict[str, frozenset[date]] = {}


def phrase_days(inputs: PlanInputs) -> frozenset[date]:
    """The days of the daily-phrase videos: the first level-up study days from today, one per
    video not seen yet — after the last video the task is gone (owner, 2026-11-05)."""
    key = json.dumps({"today": inputs.today, **inputs.key()}, default=str, sort_keys=True)
    if key in _PHRASE_DAYS:
        return _PHRASE_DAYS[key]
    days: list[date] = []
    last = last_study_date(inputs)
    d = max(inputs.today, inputs.plan_start)
    end = last if last is not None else d + timedelta(days=7 * DEFAULT_WEEKS)
    while len(days) < inputs.phrase_videos_left and d <= end:
        if day_kind(inputs, d) == "study" and phase_on(inputs, d) == "levelup":
            days.append(d)
        d += timedelta(days=1)
    if len(_PHRASE_DAYS) > 64:
        _PHRASE_DAYS.clear()
    _PHRASE_DAYS[key] = frozenset(days)
    return _PHRASE_DAYS[key]


def daily_split(inputs: PlanInputs) -> dict[str, int]:
    """Today's minutes by part, for the charts."""
    if phase_on(inputs, inputs.today) == "levelup":
        m = levelup_minutes(inputs)
        return {"listening": m["listening"], "reading": m["reading"],
                "output": m["writing"] + m["speaking"] + m["words"], "exam": 0}
    dev = dev_minutes(inputs.daily_minutes, ladder_stage(inputs, inputs.today))
    output = dev["writing"] + dev["speaking"] + CARDS_MINUTES
    return {"listening": 0, "reading": 0, "output": output,
            "exam": max(0, inputs.daily_minutes - output)}


def focus_skill(inputs: PlanInputs, d: date) -> str | None:
    code, _, _, _ = week_info(inputs, d)
    return {"L": "listening", "R": "reading", "W": "writing", "S": "speaking"}.get(code)


# ------------------------------------------------------------------ day blocks


def _video_groups(inputs: PlanInputs, rnd: int) -> list[str]:
    level = _mean_level(inputs)
    groups = ["core", "computer" if inputs.exam_format == "computer" else "paper"]
    if level is not None and level < 5.5:
        groups.append("low")
    if rnd >= 2 or inputs.target_overall >= 7.0:
        groups.append("high")
    if rnd >= 2:
        groups.append("practice")
    return groups


def _videos(t: dict, skills: list[str], groups: list[str], minutes: int, reason: str,
            skill: str, title_key: str = "VID.title") -> Block:
    return Block("exam", skill, "T-VID", minutes, TECHNIQUES,
                 t[title_key].format(skill=t["skill"].get(skill, skill)),
                 t["VID.do"], reason,
                 {"kind": "videos", "groups": groups, "skills": skills, "minutes": minutes})


REV_MAX = 60  # exam prep: at most an hour a day on the mistakes notebook
OVERFLOW_TESTS = {"listening": ("reading",), "reading": ("listening",),
                  "writing": ("listening", "reading"), "speaking": ("listening", "reading")}


def _overflow(inputs: PlanInputs, t: dict, minutes: int, reason: str,
              skill: str = "listening") -> list[Block]:
    """Exam prep's time beyond the day's caps (v0.0.20, D-051): no podcast or novel any more
    — the phases are not mixed. A review of today's and earlier mistakes (up to an hour), then
    whole tests of the other timed skills so they stay warm, then more review."""
    if minutes < MIN_BLOCK:
        return []
    del inputs
    review = Block("exam", skill, "P-REV", min(minutes, REV_MAX), None,
                   t["PREV.title"].format(skill=t["skill"][skill]), t["PREV.do"], reason,
                   {"kind": "review", "skill": skill})
    blocks = [review]
    rest = minutes - review.minutes
    for other in OVERFLOW_TESTS[skill]:
        per = TEST_MINUTES[other]
        count = min(MAX_TESTS, rest // per)
        if count < 1:
            continue
        blocks.append(Block("exam", other, "P-TEST", count * per, None,
                            t["TEST.title"].format(skill=t["skill"][other], n=count),
                            t["TEST.do"], reason,
                            {"kind": "tests", "skills": [other], "series": "practice",
                             "count": count}))
        rest -= count * per
    review.minutes += rest
    return blocks


def _tests(inputs: PlanInputs, t: dict, skill: str, rnd: int, minutes: int,
           reason: str) -> list[Block]:
    per = TEST_MINUTES[skill]
    if minutes < REAL_TEST_MINUTES.get(skill, 0):
        # no time for a whole test today: a practice video instead of a cut-down test
        return [Block("exam", skill, "P-VID", minutes, TECHNIQUES,
                      t["PVID.title"].format(skill=t["skill"][skill]), t["PVID.do"], reason,
                      {"kind": "videos", "groups": ["practice", "high"],
                       "skills": [SKILL_CODE.get(skill, "W1")], "minutes": minutes})]
    count = max(1, min(MAX_TESTS, round(minutes * TEST_SHARE / per)))
    test_minutes = min(minutes, count * per)
    title = t["TEST.title"].format(skill=t["skill"][skill], n=count)
    # by name, in the approved order (D-044): the official full test, then Cambridge 21, 20,
    # 19 (engnovate), then ieltsonlinetests; each once, so the second round goes on from there
    content = {"kind": "tests", "skills": [skill], "series": "practice", "count": count}
    del rnd
    blocks = [Block("exam", skill, "P-TEST", test_minutes, None, title, t["TEST.do"], reason,
                    content)]
    rest = minutes - test_minutes
    video = min(_round5(rest / 2) if rest >= 40 else rest, MAX_PRACTICE_VIDEO)
    if video >= 10:
        blocks.append(Block("exam", skill, "P-VID", video, TECHNIQUES,
                            t["PVID.title"].format(skill=t["skill"][skill]), t["PVID.do"], reason,
                            {"kind": "videos", "groups": ["practice", "high"],
                             "skills": [SKILL_CODE.get(skill, "W1")], "minutes": video}))
        rest -= video
    return blocks + _overflow(inputs, t, rest, reason, skill)


def _samples(inputs: PlanInputs, t: dict, skill: str, minutes: int,
             reason: str) -> list[Block]:
    """The first round's technique days (D-044): the official sample questions after the
    videos, one question type each (day 1: Parts 1–2 / the first five types, day 2: the
    rest). Done before? The block opens the next full test when it has the time."""
    per = SAMPLE_MINUTES[skill]
    count = min(SAMPLES_PER_DAY[skill], minutes // per)
    if count < 1:
        return _overflow(inputs, t, minutes, reason, skill)
    used = count * per
    if used < REAL_TEST_MINUTES[skill] <= minutes:
        used = REAL_TEST_MINUTES[skill]  # room for a full test if the samples were done
    if minutes - used < 2 * MIN_BLOCK:
        used = minutes  # a few minutes left: more time on the answer keys
    blocks = [Block("exam", skill, "P-SAMPLE", used, None,
                    t["SAMPLE.title"].format(skill=t["skill"][skill], n=count), t["SAMPLE.do"],
                    reason, {"kind": "tests", "skills": [skill], "series": "samples",
                             "count": count, "minutes": used})]
    return blocks + _overflow(inputs, t, minutes - used, reason, skill)


def _techniques(inputs: PlanInputs, t: dict, skills: list[str], groups: list[str],
                minutes: int, reason: str, skill: str, rnd: int,
                title_key: str = "VID.title") -> list[Block]:
    video = min(_round5(minutes * TECH_SHARE) if minutes >= 60 else minutes, MAX_TECH_VIDEO)
    if rnd == 1 and skill in SAMPLE_MINUTES and 30 <= minutes < 60:
        # a short day still gets one official sample after the videos (D-044)
        video = 5 * ((minutes - SAMPLE_MINUTES[skill]) // 5)
    real = REAL_TEST_MINUTES.get(skill) if rnd >= 2 else None  # round 1: samples, any size
    if real and 0 < minutes - video < real:
        # never a cut-down test: give the test its real time, or keep the day for videos
        video = minutes - real if minutes - real >= 15 else min(minutes, MAX_TECH_VIDEO)
    blocks = [_videos(t, skills, groups, video, reason, skill, title_key)]
    rest = minutes - video
    if rest >= MIN_BLOCK:
        if skill in ("listening", "reading") and rnd == 1:
            blocks += _samples(inputs, t, skill, rest, reason)
        elif skill in ("listening", "reading"):
            blocks += _tests(inputs, t, skill, rnd, rest, reason)
        elif skill == "writing":
            task = 2 if skills == ["W2"] else 1
            blocks += _writing(inputs, t, task, rest, reason)
        else:
            blocks += _speaking(inputs, t, rest, reason)
    return blocks


def _writing(inputs: PlanInputs, t: dict, task: int, minutes: int, reason: str) -> list[Block]:
    per = T1_MINUTES if task == 1 else T2_MINUTES
    count = max(1, min(MAX_WRITING_TASKS, round(minutes * WRITE_SHARE / per)))
    if count * per > minutes:
        count = max(1, minutes // per)
    used = min(minutes, count * per)
    blocks = [Block("exam", "writing", f"W-T{task}", used, None, t[f"W-T{task}.title"],
                    t[f"W-T{task}x.do"].format(n=count), reason,
                    {"kind": "writing", "task": task, "count": count, "test": True})]
    rest = minutes - used
    video = min(_round5(rest / 2) if rest >= 40 else rest, MAX_PRACTICE_VIDEO)
    if video >= 10:
        blocks.append(Block("exam", "writing", "P-VID", video, TECHNIQUES,
                            t["PVID.title"].format(skill=t["skill"]["writing"]), t["PVID.do"],
                            reason, {"kind": "videos", "groups": ["practice", "high"],
                                     "skills": [f"W{task}"], "minutes": video}))
        rest -= video
    return blocks + _overflow(inputs, t, rest, reason, "writing")


def _speaking(inputs: PlanInputs, t: dict, minutes: int, reason: str) -> list[Block]:
    practice = min(MAX_SPEAKING, _round5(minutes / 2) if minutes >= 40 else minutes)
    blocks = [Block("exam", "speaking", "S-PRAC", practice, SPEAK_IELTS,
                    t["S-PRAC.title"], t["S-PRAC.do"], reason,
                    {"kind": "speaking", "parts": [1, 2, 3], "test": True})]
    rest = minutes - practice
    video = min(_round5(rest / 2) if rest >= 40 else rest, MAX_PRACTICE_VIDEO)
    if video >= 10:
        blocks.append(Block("exam", "speaking", "P-VID", video, TECHNIQUES,
                            t["PVID.title"].format(skill=t["skill"]["speaking"]), t["PVID.do"],
                            reason, {"kind": "videos", "groups": ["practice", "high"],
                                     "skills": ["S"], "minutes": video}))
        rest -= video
    return blocks + _overflow(inputs, t, rest, reason, "speaking")


def _focus_blocks(inputs: PlanInputs, t: dict, d: date, focus: int) -> list[Block]:
    """Exam prep's focus time: the week's skill (Dalilk's order)."""
    if focus <= 0:
        return []
    code, rnd, k, n = week_info(inputs, d)
    groups = _video_groups(inputs, rnd)
    skill = {"L": "listening", "R": "reading", "W": "writing", "S": "speaking"}[code]
    reason = t["round.reason"].format(skill=t["skill"][skill], round=rnd)
    if code in ("L", "R"):
        if k <= 1:
            return _techniques(inputs, t, [code], groups, focus, reason, skill, rnd)
        return _tests(inputs, t, skill, rnd, focus, reason)
    if code == "W":
        t1_days = max(1, -(-3 * n // 7))
        task = 1 if k < t1_days else 2
        first = k == 0 or k == t1_days
        if first:
            return _techniques(inputs, t, [f"W{task}"], groups, focus, reason, "writing", rnd,
                               f"VID-T{task}.title")
        blocks: list[Block] = []
        if k == n - 1 and n >= 3 and focus >= T1_MINUTES + MIN_BLOCK:
            # the week's last day: a whole writing test, Task 1 then Task 2 (in the labs, on
            # named questions, D-044), then Task 2 practice as before
            blocks += _writing(inputs, t, 1, T1_MINUTES, reason)
            focus -= T1_MINUTES
        return blocks + _writing(inputs, t, task, focus, reason)
    # speaking
    if k == 0:
        return _techniques(inputs, t, ["S"], groups, focus, reason, "speaking", rnd)
    return _speaking(inputs, t, focus, reason)


def novel_level(mean_band: float | None) -> str:
    if mean_band is None or mean_band < 5.0:
        return "beginner"
    if mean_band <= 6.0:
        return "intermediate"
    return "upper"


def day_blocks(inputs: PlanInputs, d: date) -> tuple[str, list[Block]]:
    t = TEXT.get(inputs.lang, TEXT["ar"])
    kind = day_kind(inputs, d)

    if kind in ("exam", "after_exam", "rest"):
        return kind, []
    if kind == "final_mock":
        offset = (inputs.exam_date - d).days if inputs.exam_date else 0
        providers = (["britishcouncil", "dalilk"]
                     if inputs.exam_format == "computer" and offset == max(FINAL_MOCK_OFFSETS)
                     else ["dalilk"])
        blocks = [Block("exam", "general", "MOCK", MOCK_MINUTES, None, t["MOCK.title"],
                        t["MOCK.do"], t["FINAL.reason"],
                        {"kind": "tests", "skills": ["full"], "providers": providers,
                         "count": 1})]
        rest = inputs.daily_minutes - MOCK_MINUTES
        if rest >= 20:  # a long day: the test's mistakes, then the techniques again (D-051)
            review = min(MOCK_REVIEW_MAX, rest)
            if rest - review < 2 * MIN_BLOCK:
                review = rest
            blocks.append(Block("exam", "general", "MOCK-REV", review, None,
                                t["MOCKREV.title"], t["MOCKREV.do"], t["FINAL.reason"], None))
            if rest > review:
                blocks.append(Block("exam", "techniques", "T-STRAT", rest - review, TECHNIQUES,
                                    t["REVIEW.title"], t["REVIEW.do"], t["FINAL.reason"],
                                    {"kind": "videos", "groups": ["core"],
                                     "skills": ["L", "R", "W1", "W2", "S"],
                                     "minutes": rest - review, "review": True}))
        return kind, _units([b for b in blocks if b.minutes >= MIN_BLOCK])
    if kind == "review":
        minutes = min(REVIEW_MAX_MINUTES, max(30, inputs.daily_minutes))
        return kind, [Block("exam", "techniques", "T-STRAT", minutes, TECHNIQUES,
                            t["REVIEW.title"], t["REVIEW.do"], t["REVIEW.reason"],
                            {"kind": "videos", "groups": ["core"], "skills": ["L", "R", "W1",
                             "W2", "S"], "minutes": minutes, "review": True})]

    if phase_on(inputs, d) == "levelup":
        return kind, _units(_levelup_day(inputs, t, d))
    return kind, _units(_examprep_day(inputs, t, d))


# ------------------------------------------------------------------ level-up (D-051)

# The second story source by band (IELTS ↔ CEFR from ielts.org: 4–5 ≈ B1, 5.5–6.5 ≈ B2,
# 7–8 ≈ C1); every story opens on its own site, nothing is copied (D-036).
STORY_MINUTES = 20  # a short story with its exercises, about (v0.0.21)
WRITE_GENRES = ("opinion", "describe", "compare", "story")
SPEAK_TOPICS = ("you", "place", "person", "work", "travel", "memory", "hobbies", "food")
BBC_FEED = "bbc_6min"
# v0.0.21 (owner, 2026-12-21): level-up writing starts at 30 words at most and grows every
# two weeks of level-up; speaking the same way. The tutor's model answer keeps the same length.
LANG_WORDS = ((20, 30), (40, 50), (60, 80), (80, 100), (120, 150))
LANG_SECONDS = (15, 30, 45, 60)
LANG_STEP_WEEKS = 2


def lang_stage(inputs: PlanInputs, d: date) -> int:
    """0, 1, 2 … : the two-week step of level-up that d falls in."""
    weeks = (week_start(d) - week_start(levelup_start(inputs))).days // 7
    return max(0, weeks) // LANG_STEP_WEEKS


def story_bucket(level: float | None) -> str:
    if level is None or level < 5.5:
        return "b1"
    return "b2" if level < 7.0 else "c1"


def _levelup_day(inputs: PlanInputs, t: dict, d: date) -> list[Block]:
    """Language only: listening (Dalilk's podcast and BBC's 6 Minute English, day about),
    reading (Dalilk's novels and a story at your band, day about), words, a writing and a
    speaking task at your level; a checkpoint every third week (D-051)."""
    m = levelup_minutes(inputs)
    idx = levelup_index(inputs, d)
    level = inputs.gate_level if inputs.gate_level is not None else _mean_level(inputs)
    other = idx % 2 == 1  # the second source today
    reason = t["levelup.reason"]
    blocks: list[Block] = []
    listen, read = m["listening"], m["reading"]
    if is_checkpoint_day(inputs, d):
        take = CHECK_MINUTES if listen - CHECK_MINUTES >= STAGE_MINUTES else 0
        listen -= take
        read -= CHECK_MINUTES - take
        blocks.append(Block("support", "general", "CHECK", CHECK_MINUTES, None, t["CHECK.title"],
                            t["CHECK.do"], t["CHECK.reason"], {"kind": "checkpoint"}))
    if idx == 0 and listen >= 10 + STAGE_MINUTES:
        video = _videos(t, ["L"], ["dev"], 10, reason, "listening", "DEVVID.title")
        video.category = "listening"  # Dalilk's "how to listen", not a technique (D-051)
        blocks.append(video)
        listen -= 10
    phrase = d in phrase_days(inputs) and listen - PHRASE_VIDEO_MINUTES >= STAGE_MINUTES
    if phrase:
        listen -= PHRASE_VIDEO_MINUTES
    spell_days = spelling_weekdays(inputs)
    spell = min(SPELL_MINUTES, listen - STAGE_MINUTES)
    spelling = js_weekday(d) in spell_days and spell >= 10
    if spelling:
        listen -= spell
    dalilk = "dalilk_english" if level is not None and level < 5.0 else "dalilk_ielts"
    if other:
        blocks.append(Block("listening", "listening", "L-EXT", listen, None, t["L-BBC.title"],
                            t["L-BBC.do"], reason, {"kind": "podcast", "feed": BBC_FEED}))
    else:
        blocks.append(Block("listening", "listening", "L-EXT", listen,
                            LISTEN_EASY if dalilk == "dalilk_english" else LISTEN_IELTS,
                            t["L-EXT.title"], t["L-EXT.do"], reason,
                            {"kind": "podcast", "feed": dalilk}))
    if phrase:  # watched in English: listening time (D-051)
        blocks.append(Block("listening", "listening", "S-PHRASE", PHRASE_VIDEO_MINUTES, None,
                            t["S-PHRASE.title"], t["S-PHRASE.do"], reason,
                            {"kind": "videos", "groups": ["phrases"], "skills": ["S"],
                             "count": 1}))
    if spelling:
        blocks.append(Block("listening", "listening", "L-SPELL", spell, SPELLING,
                            t["L-SPELL.title"], t["L-SPELL.do"],
                            t["L-SPELL.reason"].format(days=_weekday_names(t, spell_days))))
    if idx == 1 and read >= 20 + MIN_BLOCK * 2:
        video = _videos(t, ["R"], ["dev"], 20, reason, "reading", "DEVVID.title")
        video.category = "reading"
        blocks.append(video)
        read -= 20
    if other:
        # v0.0.21 (owner, 2026-12-21): the next unread stories of the band, one at a time,
        # from the catalogue (British Council, Linguapress); never one read before
        bucket = story_bucket(level)
        blocks.append(Block("reading", "reading", "R-STORY", read, None, t["R-STORY.title"],
                            t["R-STORY.do"], reason,
                            {"kind": "stories", "bucket": bucket,
                             "count": max(1, round(read / STORY_MINUTES))}))
    else:
        blocks.append(Block("reading", "reading", "R-EXT", read, STORIES, t["R-EXT.title"],
                            t["R-EXT.do"], reason,
                            {"kind": "novel", "level": novel_level(level)}))
    if m["words"]:
        phrases = PHRASE_MINUTES if m["words"] >= CARDS_MINUTES + PHRASE_MINUTES else 0
        blocks.append(Block("support", "vocabulary", "V-CARDS", m["words"] - phrases, WORDS,
                            t["CARDS.title"], t["CARDS.do"], t["CARDS.reason"],
                            {"kind": "cards", "deck": "word"}))
        if phrases:
            blocks.append(Block("support", "vocabulary", "V-PHRASES", phrases, PHRASES,
                                t["PHRASES.title"], t["PHRASES.do"], t["PHRASES.reason"],
                                {"kind": "cards", "deck": "phrase"}))
    genre = WRITE_GENRES[idx % len(WRITE_GENRES)]
    stage = lang_stage(inputs, d)
    words = LANG_WORDS[min(stage, len(LANG_WORDS) - 1)]
    if m["writing"] >= MIN_BLOCK:
        blocks.append(Block("output", "writing", "W-LANG", m["writing"], None,
                            t["W-LANG.title"].format(genre=t["genre"][genre]),
                            t["W-LANG.do"].format(a=words[0], b=words[1],
                                                  n=min(stage, len(LANG_WORDS) - 1) + 1,
                                                  m=len(LANG_WORDS)),
                            t["LANG.reason"],
                            {"kind": "writing", "phase": "levelup", "genre": genre,
                             "words": list(words)}))
    topic = SPEAK_TOPICS[idx % len(SPEAK_TOPICS)]
    seconds = LANG_SECONDS[min(stage, len(LANG_SECONDS) - 1)]
    if m["speaking"] >= MIN_BLOCK:
        blocks.append(Block("output", "speaking", "S-LANG", m["speaking"], SPEAK_IELTS,
                            t["S-LANG.title"].format(topic=t["topic"][topic]),
                            t["S-LANG.do"].format(topic=t["topic"][topic], s=seconds,
                                                  n=min(stage, len(LANG_SECONDS) - 1) + 1,
                                                  m=len(LANG_SECONDS)),
                            t["LANG.reason"],
                            {"kind": "speaking", "phase": "levelup", "topic": topic,
                             "seconds": seconds}))
    return [b for b in blocks if b.minutes >= MIN_BLOCK]


def _examprep_day(inputs: PlanInputs, t: dict, d: date) -> list[Block]:
    """Exam prep: the week's skill (techniques, practice, tests), the writing and speaking
    warm-ups on their ladder, and the word cards from level-up so nothing learnt is lost."""
    stage = ladder_stage(inputs, d)
    dev = dev_minutes(inputs.daily_minutes, stage)
    code, _, k, _ = week_info(inputs, d)
    turn = ((week_start(d) - week_start(prep_start(inputs) or d)).days // 7 + k) % 2
    warm: list[Block] = []
    if dev["writing"] and code != "W":
        task = 2 if turn == 0 else 1
        step = f"{stage}-T{task}"
        warm.append(Block("output", "writing", "W-STEP", dev["writing"], None,
                          t["W-STEP.title"].format(task=task, stage=t["stage"][stage]),
                          t[f"W-STEP.{step}"], t["STEP.reason"],
                          {"kind": "writing", "task": task, "count": 1, "step": step}))
    if dev["speaking"] and code != "S":
        part = {"A": "P1", "B": "P1" if turn == 0 else "P2", "C": "P23"}[stage]
        step = f"{stage}-{part}"
        label = "Part 2 + Part 3" if part == "P23" else f"Part {part[1]}"
        warm.append(Block("output", "speaking", "S-STEP", dev["speaking"], SPEAK_IELTS,
                          t["S-STEP.title"].format(part=label, stage=t["stage"][stage]),
                          t[f"S-STEP.{step}"], t["STEP.reason"],
                          {"kind": "speaking", "step": step,
                           "parts": [2, 3] if part == "P23" else [int(part[1])]}))
    cards = CARDS_MINUTES if inputs.daily_minutes >= DEV_HOUR else 0
    focus = inputs.daily_minutes - sum(b.minutes for b in warm) - cards
    blocks = _focus_blocks(inputs, t, d, focus) + warm
    if cards:
        blocks.append(Block("support", "vocabulary", "V-CARDS", cards, WORDS, t["CARDS.title"],
                            t["CARDS.do"], t["CARDS2.reason"], {"kind": "cards", "deck": "word"}))
    merged: list[Block] = []
    for b in blocks:
        same = next((x for x in merged if x.activity_code == b.activity_code
                     and x.content == b.content and b.activity_code in ("L-EXT", "R-EXT",
                                                                       "P-REV")), None)
        if same is not None:
            same.minutes += b.minutes
        else:
            merged.append(b)
    return [b for b in merged if b.minutes >= MIN_BLOCK]


def _units(blocks: list[Block]) -> list[Block]:
    """Podcast time in whole stages of 15 minutes (a podcast = 4 stages = 1 hour); the
    difference goes to the novel, so the day keeps its length (D-039)."""
    novel = next((b for b in blocks if b.content and b.content.get("kind") in ("novel", "story")),
                 None)
    for b in blocks:
        if not b.content or b.content.get("kind") != "podcast" or b.minutes < STAGE_MINUTES:
            continue
        if b.content.get("feed") == BBC_FEED:
            continue  # 6-minute episodes: no 15-minute stages
        target = round(b.minutes / STAGE_MINUTES) * STAGE_MINUTES
        diff = target - b.minutes
        if diff and novel is not None and novel.minutes - diff >= MIN_BLOCK:
            b.minutes = target
            novel.minutes -= diff
    return blocks


# ------------------------------------------------------------------ content totals


def content_minutes(inputs: PlanInputs, max_days: int = 400) -> dict:
    """Minutes and counts by content kind over the study days left (plan header)."""
    last = last_study_date(inputs)
    if last is None:
        last = week_start(inputs.plan_start) + timedelta(days=7 * DEFAULT_WEEKS - 1)
    end = inputs.exam_date - timedelta(days=1) if inputs.exam_date else last
    out = {"podcast": 0, "novel": 0, "story": 0, "checkpoints": 0, "levelup_days": 0,
           "examprep_days": 0, "video": 0, "phrase_videos": 0, "tests": 0,
           "test_minutes": 0, "writing_t1": 0, "writing_t2": 0, "full_tests": 0,
           "samples": 0, "speaking": 0, "warmup_writing": 0, "warmup_speaking": 0, "days": 0}
    day = inputs.today
    for _ in range(max_days):
        if day > end:
            break
        kind, blocks = day_blocks(inputs, day)
        if blocks:
            out["days"] += 1
            out[f"{phase_on(inputs, day)}_days"] += 1
        for b in blocks:
            c = b.content or {}
            ck = c.get("kind")
            if ck == "podcast":
                out["podcast"] += b.minutes
            elif ck == "novel":
                out["novel"] += b.minutes
            elif ck in ("story", "stories"):
                out["story"] += b.minutes
            elif ck == "checkpoint":
                out["checkpoints"] += 1
            elif ck == "videos":
                if c.get("groups") == ["phrases"]:
                    out["phrase_videos"] += 1
                elif not c.get("review"):
                    out["video"] += b.minutes
            elif ck == "tests":
                if c.get("skills") == ["full"]:
                    out["full_tests"] += 1
                elif c.get("series") == "samples":
                    out["samples"] += c.get("count", 1)
                    out["test_minutes"] += b.minutes
                else:
                    out["tests"] += c.get("count", 1)
                    out["test_minutes"] += b.minutes
            elif ck in ("writing", "speaking") and c.get("step"):
                out[f"warmup_{ck}"] += 1  # v0.0.19: a warm-up on the ladder
            elif ck == "writing" and c.get("task") in (1, 2):
                out[f"writing_t{c['task']}"] += c.get("count", 1)
            elif ck == "speaking":
                out["speaking"] += 1
        day += timedelta(days=1)
    return out
