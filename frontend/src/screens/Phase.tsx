// v0.0.20 (owner, 2026-12-21, D-051): the two phases. «اعرف امتحانك» once, then Dalilk's two
// quick tests (13English and the 3-minute speaking test, about a quarter of an hour), the
// result and the decision, the journey, the gap to the target, the checkpoint every third
// week, and the exam-date conflict. The app never turns answers into a band itself: the
// learner types what Dalilk's site showed (D-044). Images approved before the build.

import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError } from "../api";
import { useI18n } from "../i18n";
import { Icon, SKILL_STYLE, type IconName } from "../icons";
import { BUCKETS, BUCKET_SOURCES, STORY_SOURCES, bucketOf } from "../phase";
import { addDays, dayKey, daysUntil, formatHM, startOfDay, todayIso } from "../plan";
import {
  SKILLS,
  type PhaseStatus,
  type PlanPhase,
  type Placement,
  type PlacementTest,
  type PlanSummary,
  type PlanTask,
  type PreviewTask,
  type Profile,
  type Skill,
} from "../types";
import { TESTS, placementStudyTarget } from "./Placement";
import { StudyScreen, type StudyTarget } from "./Study";

/* ---------- data ---------- */

export function usePhaseStatus(refresh = 0) {
  const [status, setStatus] = useState<PhaseStatus | null>(null);
  const reload = useCallback(async () => {
    try {
      setStatus(await api.phase(todayIso()));
    } catch {
      setStatus(null);
    }
  }, []);
  useEffect(() => {
    void reload();
  }, [reload, refresh]);
  return { status, reload };
}

/** The level-up week (1 on its first week), from the phase's start. */
export function phaseWeek(since: string): number {
  const [y, m, d] = since.split("-").map(Number);
  const days = Math.floor(
    (startOfDay(new Date()).getTime() - new Date(y, m - 1, d).getTime()) / 86_400_000,
  );
  return Math.max(1, Math.floor(days / 7) + 1);
}

const LO = 4;
const HI = 9;
const pos = (b: number) => Math.min(100, Math.max(0, ((b - LO) / (HI - LO)) * 100));

/* ---------- the gap to the target ---------- */

export function GapRow(props: {
  label: string;
  icon: IconName;
  color: string;
  now: number | null;
  target: number;
  chip?: ReactNode;
}) {
  const { t, formatBand } = useI18n();
  const { now, target } = props;
  const gap = now === null ? null : Math.max(0, target - now);
  return (
    <div className="ph-sk">
      <div className="ph-name">
        <Icon name={props.icon} color={props.color} /> {props.label}
      </div>
      <div className="ph-bar" aria-hidden="true">
        <div
          className="ph-zone"
          style={{ insetInlineStart: `${pos(target - 0.5)}%`, width: `${pos(target) - pos(target - 0.5)}%` }}
        />
        {now !== null && (
          <div className="ph-fill" style={{ width: `${pos(now)}%`, background: props.color }} />
        )}
        <div className="ph-tgt" style={{ insetInlineStart: `${pos(target)}%` }} />
      </div>
      <div className="ph-nums" dir="ltr">
        {formatBand(now)} → {formatBand(target)}{" "}
        {gap !== null && (
          <span>
            (<bdi>{t("ph_gap", { g: gap.toFixed(1) })}</bdi>)
          </span>
        )}
      </div>
      <div>{props.chip}</div>
    </div>
  );
}

export function readyChip(now: number | null, target: number, t: ReturnType<typeof useI18n>["t"]) {
  if (now === null) return null;
  if (now >= target - 0.5) {
    return (
      <span className="ph-chip ok">
        <Icon name="check" size={13} /> {t("ph_ready")}
      </span>
    );
  }
  return <span className="ph-chip need">{t("ph_short_by", { g: (target - now).toFixed(1) })}</span>;
}

export function GapLegend() {
  const { t } = useI18n();
  return (
    <div className="ph-legend">
      <span>
        <i style={{ background: "#12806a" }} /> {t("ph_legend_now")}
      </span>
      <span>
        <i style={{ background: "var(--text)", width: 4 }} /> {t("ph_legend_target")}
      </span>
      <span>
        <i className="ph-hatch" /> {t("ph_legend_zone")}
      </span>
    </div>
  );
}

/** «مستواك قدام هدفك»: the overall approximate score (or a band per skill after the detailed
 *  assessment) and the 3-minute test's level name, which is not a band. */
export function GapCard(props: {
  status: PhaseStatus;
  profile: Profile;
  title: string;
  sub?: string;
  chipFor?: (now: number | null, target: number) => ReactNode;
  children?: ReactNode;
}) {
  const { t } = useI18n();
  const { status, profile } = props;
  const chip = props.chipFor ?? ((n: number | null, tg: number) => readyChip(n, tg, t));
  const bands = status.gate.detailed ? status.gate.bands : null;
  return (
    <article className="card stack ph-gap">
      <div className="stack-xs">
        <h2>{props.title}</h2>
        {props.sub && <p className="muted small">{props.sub}</p>}
      </div>
      {bands ? (
        SKILLS.map((s: Skill) => (
          <GapRow
            key={s}
            label={t(`skill_${s}`)}
            icon={SKILL_STYLE[s].icon}
            color={SKILL_STYLE[s].color}
            now={bands[s] ?? null}
            target={profile[`target_${s}`]}
            chip={chip(bands[s] ?? null, profile[`target_${s}`])}
          />
        ))
      ) : (
        <>
          <GapRow
            label={t("ph_overall")}
            icon="target"
            color="#12806a"
            now={status.gate.level}
            target={status.target}
            chip={chip(status.gate.level, status.target)}
          />
          <div className="ph-sk">
            <div className="ph-name">
              <Icon name="mic" color={SKILL_STYLE.speaking.color} /> {t("skill_speaking")}
            </div>
            <div className="muted small">{t("ph_speaking_label_note")}</div>
            <div className="ph-nums" dir="ltr">
              {status.gate.speaking_label ? <bdi>{status.gate.speaking_label}</bdi> : "—"}
            </div>
            <div />
          </div>
        </>
      )}
      {status.gate.source === "self" && <p className="note small">{t("ph_self_note")}</p>}
      {!bands && <GapLegend />}
      {props.children}
    </article>
  );
}

/* ---------- the journey ---------- */

function Station(props: {
  cls: string;
  icon: IconName;
  n: string;
  title: string;
  lines: (string | null | false)[];
  chip?: ReactNode;
}) {
  return (
    <li className={`ph-st ${props.cls}`}>
      <div className="row">
        <span className="ph-ic">
          <Icon name={props.icon} size={18} />
        </span>
        <span className="ph-n">{props.n}</span>
      </div>
      <b>{props.title}</b>
      {props.lines.filter(Boolean).map((line, i) => (
        <span key={i} className="small muted">
          {line}
        </span>
      ))}
      {props.chip && <div>{props.chip}</div>}
    </li>
  );
}

/** «خريطة رحلتك»: level-up → checkpoint → exam prep → the exam, "you are here". */
export function PhaseJourney(props: {
  status: PhaseStatus | null;
  variant: "intro" | "result" | "home";
  summary?: PlanSummary | null;
  title?: string;
}) {
  const { t, formatShortDate, formatDate } = useI18n();
  const s = props.status;
  const examDate = s?.exam_date ?? props.summary?.exam_date ?? null;
  const exam = (
    <Station
      cls=""
      icon="flag"
      n=""
      title={t("jr_exam")}
      lines={[
        examDate ? formatDate(examDate) : t("jr_no_date"),
        props.variant === "intro" && t("ph_exam_yours"),
        props.variant === "result" && examDate && t("ph_weeks_left", { w: Math.max(0, Math.floor(daysUntil(examDate) / 7)) }),
      ]}
    />
  );
  let stations: ReactNode[];
  if (props.variant === "intro" || !s) {
    stations = [
      <Station
        key="p"
        cls="on"
        icon="target"
        n={t("ph_first_step")}
        title={t("ph_placement")}
        lines={[t("ph_placement_line"), t("ph_placement_more")]}
      />,
      <Station
        key="1"
        cls=""
        icon="trend"
        n={t("ph_phase_1")}
        title={t("phase_levelup")}
        lines={[t("ph_if_needed"), t("ph_grammar_later"), t("ph_check_every")]}
      />,
      <Station key="2" cls="" icon="target" n={t("ph_phase_2")} title={t("phase_examprep")} lines={[t("ph_examprep_line")]} />,
      <span key="e">{exam}</span>,
    ];
  } else if (s.phase === "levelup") {
    const week = phaseWeek(s.since);
    stations = [
      <Station
        key="1"
        cls="on"
        icon="trend"
        n={t("ph_phase_1")}
        title={t("phase_levelup")}
        lines={
          props.variant === "result"
            ? [t("ph_levelup_line"), s.levelup_weeks !== null && t("ph_estimate_weeks", { w: s.levelup_weeks })]
            : [
                s.levelup_weeks !== null
                  ? t("ph_week_estimate", { n: week, w: s.levelup_weeks })
                  : t("ph_week_n", { n: week }),
              ]
        }
        chip={<span className="ph-chip here">{props.variant === "result" ? t("ph_start_here") : t("jr_here")}</span>}
      />,
      <Station
        key="c"
        cls="gate"
        icon="check"
        n={t("ph_every_3")}
        title={t("ph_checkpoint")}
        lines={[
          s.next_checkpoint
            ? t(props.variant === "result" ? "ph_first_check" : "ph_next_check", {
                d: formatShortDate(s.next_checkpoint),
              })
            : t("ph_check_line"),
          t("ph_quarter_hour"),
        ]}
      />,
      <Station
        key="2"
        cls="locked"
        icon="lock"
        n={t("ph_phase_2")}
        title={t("phase_examprep")}
        lines={[props.variant === "result" && t("ph_examprep_line"), t("ph_opens_when_ready")]}
        chip={<span className="ph-chip lock">{t("ph_locked")}</span>}
      />,
      <span key="e">{exam}</span>,
    ];
  } else {
    const plan = props.summary?.week_plan;
    const n = plan && plan.current !== null ? plan.current + 1 : 1;
    const m = plan?.weeks ?? null;
    stations = [
      <Station
        key="1"
        cls="done"
        icon="check"
        n={t("ph_phase_1")}
        title={t("phase_levelup")}
        lines={[t("ph_since_done", { d: formatShortDate(s.since) })]}
      />,
      <Station
        key="2"
        cls="on"
        icon="target"
        n={t("ph_phase_2")}
        title={t("phase_examprep")}
        lines={[m ? t("ph_week_of", { n: Math.min(n, m), m }) : t("ph_week_n", { n }), t("ph_examprep_line")]}
        chip={<span className="ph-chip here">{t("jr_here")}</span>}
      />,
      <Station
        key="f"
        cls=""
        icon="file"
        n=""
        title={t("jr_final")}
        lines={[props.summary?.goal_date ? t("ph_from", { d: formatShortDate(props.summary.goal_date) }) : t("jr_end")]}
      />,
      <span key="e">{exam}</span>,
    ];
  }
  return (
    <section className="card stack">
      <h2>{props.title ?? t("jr_title")}</h2>
      <ol className="ph-journey">
        {stations.map((st, i) => (
          <li key={i} className="ph-slot">
            {i > 0 && (
              <span className="ph-arrow" aria-hidden="true">
                <Icon name="arrowLeft" size={16} className="flip-ltr" />
              </span>
            )}
            <ol className="ph-one">{st}</ol>
          </li>
        ))}
      </ol>
    </section>
  );
}

/* ---------- decisions ---------- */

/** «قرار البرنامج» after the placement or a checkpoint. */
export function Verdict(props: {
  tone: "go" | "wait";
  icon: IconName;
  title: string;
  body: ReactNode;
  action?: ReactNode;
}) {
  const { t } = useI18n();
  return (
    <section className={`ph-verdict ${props.tone}`}>
      <Icon name={props.icon} size={34} color={props.tone === "go" ? "#F5C542" : "#3d2f00"} />
      <div className="stack-xs grow">
        <span className="ph-kicker">{t("ph_decision")}</span>
        <h2>{props.title}</h2>
        <p>{props.body}</p>
      </div>
      {props.action}
    </section>
  );
}

/** The exam is too close for another round of level-up: the learner decides (owner). */
export function ExamConflict(props: {
  status: PhaseStatus;
  onStartPrep: () => void;
  onPostpone: () => void;
  onLowerTarget: () => void;
}) {
  const { t, formatShortDate } = useI18n();
  const s = props.status;
  const weeks = s.exam_date ? Math.max(0, Math.floor(daysUntil(s.exam_date) / 7)) : 0;
  return (
    <section className="ph-warn stack">
      <h2 className="row">
        <Icon name="alert" color="#C2410C" /> {t("ph_conflict_title")}
      </h2>
      <p>
        {s.decision_due
          ? t("ph_conflict_now", { w: weeks, min: s.min_prep_weeks })
          : t("ph_conflict_soon", {
              w: weeks,
              min: s.min_prep_weeks,
              d: s.next_checkpoint ? formatShortDate(s.next_checkpoint) : "—",
            })}
      </p>
      <div className="ph-options">
        <button className="ph-opt" onClick={props.onStartPrep}>
          <strong>{t("ph_opt_a")}</strong> {t("ph_opt_start_prep")}
        </button>
        <button className="ph-opt" onClick={props.onPostpone}>
          <strong>{t("ph_opt_b")}</strong> {t("ph_opt_postpone")}
        </button>
        <button className="ph-opt" onClick={props.onLowerTarget}>
          <strong>{t("ph_opt_c")}</strong> {t("ph_opt_lower")}
        </button>
      </div>
    </section>
  );
}

/** True when the exam is near enough to ask now, or at the next checkpoint. */
export function conflictAhead(s: PhaseStatus): boolean {
  if (s.phase !== "levelup" || s.ready || !s.prep_deadline) return false;
  if (s.decision_due) return true;
  return daysUntil(s.prep_deadline) <= 7 * (s.check_every_weeks + 1);
}

/* ---------- «اعرف امتحانك» (once) ---------- */

const EXAM_SKILLS: { skill: Skill; minutes: string; lines: string[] }[] = [
  { skill: "listening", minutes: "30 min", lines: ["ke_l1", "ke_l2", "ke_l3"] },
  { skill: "reading", minutes: "60 min", lines: ["ke_r1", "ke_r2", "ke_r3"] },
  { skill: "writing", minutes: "60 min", lines: ["ke_w1", "ke_w2", "ke_w3"] },
  { skill: "speaking", minutes: "11–14 min", lines: ["ke_s1", "ke_s2", "ke_s3"] },
];

export function KnowExamScreen(props: { onNext: () => void }) {
  const { t } = useI18n();
  return (
    <div className="page wide stack-lg">
      <header className="stack-xs">
        <h1>{t("ke_title")}</h1>
        <p className="muted">{t("ke_sub")}</p>
      </header>
      <KnowExamBody />
      <div>
        <button className="btn primary big-btn" onClick={props.onNext}>
          {t("ke_next")} <Icon name="arrowLeft" size={16} className="flip-ltr" />
        </button>
      </div>
    </div>
  );
}

/** The exam in brief: the four skills, the scores, and how the app will take the learner. */
export function KnowExamBody() {
  const { t } = useI18n();
  return (
    <>
      <section className="ph-skills">
        {EXAM_SKILLS.map((x) => (
          <article key={x.skill} className="card stack-xs">
            <div className="row">
              <span className="ph-ic" style={{ background: SKILL_STYLE[x.skill].bg }}>
                <Icon name={SKILL_STYLE[x.skill].icon} color={SKILL_STYLE[x.skill].color} />
              </span>
              <h2>{t(`skill_${x.skill}`)}</h2>
            </div>
            <strong className="ph-min" dir="ltr">
              {x.minutes}
            </strong>
            <ul className="ph-list">
              {x.lines.map((k) => (
                <li key={k}>{t(k as "ke_l1")}</li>
              ))}
            </ul>
          </article>
        ))}
      </section>
      <section className="ph-two">
        <article className="card stack-xs">
          <h2>{t("ke_scores")}</h2>
          <p>{t("ke_scores_body")}</p>
          <p className="muted small">{t("ke_scores_note")}</p>
        </article>
        <article className="card stack-xs">
          <h2>{t("ke_how")}</h2>
          <p>{t("ke_how_body")}</p>
        </article>
      </section>
      <PhaseJourney status={null} variant="intro" title={t("ph_your_journey")} />
    </>
  );
}

/* ---------- the two quick tests ---------- */

const ORDER: PlacementTest[] = ["dalilk_13english", "dalilk_3min"];
const LEVELS = [
  "Beginner",
  "Elementary",
  "Pre-Intermediate",
  "Intermediate",
  "Upper-Intermediate",
  "Advanced",
  "Proficient",
  "A1",
  "A2",
  "B1",
  "B2",
  "C1",
  "C2",
];
const BANDS = [3, 3.5, 4, 4.5, 5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5, 9];

function latestSince(list: Placement[], test: PlacementTest, since: string): Placement | null {
  return (
    [...list]
      .filter((p) => p.test === test && p.taken_on >= since)
      .sort((a, b) => b.taken_on.localeCompare(a.taken_on) || b.id - a.id)[0] ?? null
  );
}

/** The result as the site showed it, typed by the learner (no conversion by the app). */
function QuickResult(props: {
  test: PlacementTest;
  existing: Placement[];
  onSaved: (p: Placement) => void;
  stacked?: boolean;
  saveLabel?: string;
}) {
  const { t } = useI18n();
  const [label, setLabel] = useState("");
  const [band, setBand] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const quick = props.test === "dalilk_13english";
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      const hasSpeaking = props.existing.some((p) => p.test === "dalilk_3min");
      const saved = await api.addPlacement({
        test: props.test,
        level_label: label.trim(),
        approx_band: quick ? band : null,
        taken_on: todayIso(),
        notes: "",
        apply_to_skills:
          quick && band !== null
            ? TESTS.dalilk_13english.defaultSkills.filter((s) => !hasSpeaking || s !== "speaking")
            : [],
      });
      props.onSaved(saved);
      setLabel("");
      setBand(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const listId = `ph-levels-${props.test}`;
  return (
    <div className={`ph-typed stack-xs${props.stacked ? " stacked" : ""}`}>
      <h3>{t("ph_type_result")}</h3>
      <div className={props.stacked ? "stack" : "row wrap"}>
        <label className="field ph-field">
          <span className="field-label">{t(quick ? "ph_level_13" : "ph_level_speaking")}</span>
          <input dir="ltr" list={listId} value={label} maxLength={40} onChange={(e) => setLabel(e.target.value)} />
          <datalist id={listId}>
            {LEVELS.map((l) => (
              <option key={l} value={l} />
            ))}
          </datalist>
        </label>
        {quick && (
          <label className="field ph-field">
            <span className="field-label">{t("ph_approx_band")}</span>
            <select
              value={band === null ? "" : String(band)}
              onChange={(e) => setBand(e.target.value ? Number(e.target.value) : null)}
            >
              <option value="">—</option>
              {BANDS.map((b) => (
                <option key={b} value={b}>
                  {b.toFixed(1)}
                </option>
              ))}
            </select>
          </label>
        )}
        <button
          className="btn primary"
          disabled={busy || !label.trim() || (quick && band === null)}
          onClick={() => void save()}
        >
          {props.saveLabel ?? t("ph_save_result")}
        </button>
      </div>
      {quick && <p className="muted small">{t("ph_band_from_site")}</p>}
      {error && <p className="error-box small">{error}</p>}
    </div>
  );
}

/** Dalilk's two tests in order; the result typed beside them. v0.0.21 (owner, 2026-12-21):
 * a test opens on its own full-window screen (TestRunner), never inside this card. */
export function QuickTests(props: {
  since: string;
  placements: Placement[];
  onSaved: (p: Placement) => void;
  onOpen: (test: PlacementTest) => void;
  footer?: (done: boolean) => ReactNode;
}) {
  const { t, formatBand } = useI18n();
  const done = ORDER.map((test) => latestSince(props.placements, test, props.since));
  const current = ORDER.findIndex((_, i) => !done[i]);
  return (
    <div className="stack">
      {ORDER.map((test, i) => {
        const result = done[i];
        const now = i === current;
        return (
          <article key={test} className={`ph-step${result ? " done" : now ? " now" : ""}`}>
            <span className="ph-num">{result ? <Icon name="check" size={16} /> : i + 1}</span>
            <div className="stack-xs grow">
              <strong>{t(`pl_${test}_name`)}</strong>
              <span className="muted small">{t(`ph_${test}_desc`)}</span>
            </div>
            {result ? (
              <span className="ph-chip ok">
                <bdi>{result.level_label}</bdi>
                {result.approx_band !== null && <> · {t("ph_approx", { b: formatBand(result.approx_band) })}</>}
              </span>
            ) : (
              <button className={`btn${now ? " primary" : ""}`} onClick={() => props.onOpen(test)}>
                <Icon name="play" size={12} /> {t("ph_open_test")}
              </button>
            )}
          </article>
        );
      })}
      {current !== -1 && (
        <QuickResult test={ORDER[current]} existing={props.placements} onSaved={props.onSaved} />
      )}
      {current !== 0 && done[0] && current !== -1 && (
        <p className="muted small">
          {t("ph_first_saved", {
            label: done[0].level_label,
            b: formatBand(done[0].approx_band),
          })}
        </p>
      )}
      {props.footer?.(current === -1)}
    </div>
  );
}

export function usePlacements() {
  const [list, setList] = useState<Placement[] | null>(null);
  const reload = useCallback(async () => setList(await api.placements().catch(() => [])), []);
  useEffect(() => {
    void reload();
  }, [reload]);
  return { list, reload, add: (p: Placement) => setList((l) => [p, ...(l ?? [])]) };
}

/** v0.0.21 (owner, 2026-12-21; image fix-d): a Dalilk test on the whole window, with only a
 * narrow column on the right for the result. After the first test it goes on to the second
 * when `chain` is set (setup, the placement page); the checkpoint needs only 13English. */
export function TestRunner(props: {
  test: PlacementTest;
  keepSignIn: boolean;
  existing: Placement[];
  chain: boolean;
  onSaved: (p: Placement) => void;
  onDone: () => void;
}) {
  const { t } = useI18n();
  const [test, setTest] = useState<PlacementTest>(props.test);
  const [saved, setSaved] = useState<Placement[]>([]);
  const all = [...saved, ...props.existing];
  const index = ORDER.indexOf(test);
  const next = props.chain ? ORDER[index + 1] : undefined;
  return (
    <StudyScreen
      key={test}
      study={placementStudyTarget(test, t(`pl_${test}_name`))}
      keepSignIn={props.keepSignIn}
      onBack={props.onDone}
      sidebar={
        <div className="stack ph-runner">
          <span className="pill">{t("ph_test_n_of", { n: index + 1, total: ORDER.length })}</span>
          <p className="muted small">{t(`pl_${test}_steps`)}</p>
          <QuickResult
            key={test}
            test={test}
            existing={all}
            stacked
            saveLabel={next ? t("ph_save_next", { name: t(`pl_${next}_name`) }) : t("ph_save_back")}
            onSaved={(p) => {
              setSaved((l) => [p, ...l]);
              props.onSaved(p);
              if (next) setTest(next);
              else props.onDone();
            }}
          />
          {props.chain && index > 0 && (
            <button className="btn subtle small self-start" onClick={props.onDone}>
              {t("ph_runner_later")}
            </button>
          )}
        </div>
      }
    />
  );
}

/** «تحديد المستوى»: the two quick tests, then «التالي: نتيجتك». */
export function PlacementScreen(props: {
  onNext: () => void;
  onDetailed: () => void;
  onOpenTest: (test: PlacementTest) => void;
}) {
  const { t } = useI18n();
  const { list, add } = usePlacements();
  const since = dayKey(addDays(new Date(), -14));
  if (!list) return <div className="center-screen"><div className="spinner" aria-hidden="true" /></div>;
  const has13 = !!latestSince(list, "dalilk_13english", since);
  return (
    <div className="page wide stack-lg">
      <header className="stack-xs">
        <h1>{t("ph_placement")}</h1>
        <p className="muted">{t("ph_placement_sub")}</p>
      </header>
      <div className="ph-grid">
        <section className="card">
          <QuickTests
            since={since}
            placements={list}
            onSaved={add}
            onOpen={props.onOpenTest}
            footer={(both) => (
              <div className="row wrap">
                <span className="muted small grow">
                  {both ? t("ph_both_done") : has13 ? t("ph_speaking_left") : t("ph_start_with_13")}
                </span>
                <button className="btn primary big-btn" disabled={!has13} onClick={props.onNext}>
                  {t("ph_next_result")} <Icon name="arrowLeft" size={16} className="flip-ltr" />
                </button>
              </div>
            )}
          />
        </section>
        <aside className="stack">
          <DetailedOffer onStart={props.onDetailed} />
          <section className="ph-honest stack-xs">
            <h2 className="row">
              <Icon name="alert" color="#12806A" /> {t("ph_honest")}
            </h2>
            <p>{t("ph_honest_body")}</p>
          </section>
        </aside>
      </div>
    </div>
  );
}

function DetailedOffer(props: { onStart: () => void; compact?: boolean }) {
  const { t } = useI18n();
  if (props.compact) {
    return (
      <section className="card row wrap">
        <div className="stack-xs grow">
          <h2>{t("ph_detailed_q")}</h2>
          <p className="muted small">{t("ph_detailed_short")}</p>
        </div>
        <button className="btn big-btn" onClick={props.onStart}>
          {t("ph_detailed")}
        </button>
      </section>
    );
  }
  return (
    <section className="card stack-xs">
      <div className="row">
        <h2 className="grow">{t("ph_detailed_q")}</h2>
        <span className="pill">{t("optional")}</span>
      </div>
      <p className="muted small">{t("ph_detailed_body")}</p>
      <ul className="ph-list">
        <li>{t("ph_detailed_l")}</li>
        <li>{t("ph_detailed_r")}</li>
        <li>{t("ph_detailed_w")}</li>
        <li>{t("ph_detailed_s")}</li>
      </ul>
      <button className="btn big-btn self-start" onClick={props.onStart}>
        {t("ph_detailed_start")}
      </button>
    </section>
  );
}

/* ---------- the result ---------- */

export function PlacementResult(props: {
  profile: Profile;
  onStarted: () => void;
  onDetailed: () => void;
  onOpenPlan: (restart?: boolean) => void;
  onOpenProfile: () => void;
}) {
  const { t, formatBand, formatHours } = useI18n();
  const { status } = usePhaseStatus();
  const [busy, setBusy] = useState(false);
  if (!status) return <div className="center-screen"><div className="spinner" aria-hidden="true" /></div>;
  const start = async (phase: PlanPhase) => {
    setBusy(true);
    try {
      await api.setPhase(phase, todayIso());
      props.onStarted();
    } finally {
      setBusy(false);
    }
  };
  const level = status.gate.level;
  const ready = status.ready;
  const startBtn = (phase: PlanPhase) => (
    <button className="btn ph-white big-btn" disabled={busy || level === null} onClick={() => void start(phase)}>
      {t("ph_start")} <Icon name="arrowLeft" size={16} className="flip-ltr" />
    </button>
  );
  return (
    <div className="page wide stack-lg">
      <header className="stack-xs">
        <h1>{t("ph_result_title")}</h1>
        <p className="muted">{t(status.gate.detailed ? "ph_result_sub_detailed" : "ph_result_sub")}</p>
      </header>
      <GapCard
        status={status}
        profile={props.profile}
        title={t("ph_level_vs_target")}
        chipFor={(n, tg) =>
          n === null ? null : n >= tg - 0.5 ? readyChip(n, tg, t) : <span className="ph-chip need">{t("ph_needs_up")}</span>
        }
      />
      <section className="ph-rule">
        <h2 className="row">
          <Icon name="gate" color="#0f6e5b" /> {t("ph_rule")}
        </h2>
        <div className="ph-split">
          <div>{t("ph_rule_ready")}</div>
          <div>{t("ph_rule_not")}</div>
        </div>
        {!status.gate.detailed && <p className="muted small">{t("ph_rule_overall_note")}</p>}
      </section>
      {level === null ? (
        <p className="note">{t("ph_no_level")}</p>
      ) : ready ? (
        <Verdict
          tone="go"
          icon="target"
          title={t("ph_go_prep")}
          body={t("ph_go_prep_body", { l: formatBand(level), tg: formatBand(status.target) })}
          action={startBtn("examprep")}
        />
      ) : (
        <Verdict
          tone="go"
          icon="trend"
          title={t("ph_go_levelup")}
          body={
            status.levelup_weeks !== null
              ? t("ph_go_levelup_body", {
                  l: formatBand(level),
                  tg: formatBand(status.target),
                  w: status.levelup_weeks,
                  h: formatHours(props.profile.study_minutes_per_day),
                })
              : t("ph_go_levelup_body_short", { l: formatBand(level), tg: formatBand(status.target) })
          }
          action={startBtn("levelup")}
        />
      )}
      {level !== null && !ready && status.prep_deadline && daysUntil(status.prep_deadline) <= 7 * status.check_every_weeks && (
        <ExamConflict
          status={{ ...status, decision_due: daysUntil(status.prep_deadline) <= 0 }}
          onStartPrep={() => void start("examprep")}
          onPostpone={() => props.onOpenPlan(true)}
          onLowerTarget={props.onOpenProfile}
        />
      )}
      {!status.gate.detailed && <DetailedOffer compact onStart={props.onDetailed} />}
      <PhaseJourney
        status={{ ...status, phase: ready ? "examprep" : "levelup" }}
        variant={ready ? "home" : "result"}
        title={t("ph_your_journey")}
      />
    </div>
  );
}

/* ---------- the detailed assessment (optional) ---------- */

export function DetailedScreen(props: {
  onStudy: (s: StudyTarget) => void;
  onBack: () => void;
}) {
  const { t, formatBand, formatShortDate } = useI18n();
  const [levels, setLevels] = useState<Awaited<ReturnType<typeof api.levels>> | null>(null);
  const { status } = usePhaseStatus();
  useEffect(() => {
    void api.levels().then(setLevels).catch(() => setLevels(null));
  }, []);
  const quickOn = status?.gate.quick_on ?? null;
  const measured = (skill: Skill) =>
    (levels?.history ?? [])
      .filter((l) => l.skill === skill && !["placement_quiz", "self_estimate"].includes(l.source_type))
      .filter((l) => !quickOn || l.recorded_at.slice(0, 10) >= quickOn)
      .sort((a, b) => b.recorded_at.localeCompare(a.recorded_at))[0] ?? null;
  const items: { skill: Skill; key: string; target: StudyTarget }[] = [
    {
      skill: "listening",
      key: "ph_detailed_l",
      target: {
        title: t("ph_detailed_l"),
        target: null,
        resource: null,
        skill: "listening",
        activityCode: "P-TEST",
        timer: true,
        queue: { kind: "tests", skills: ["listening"], series: "practice", count: 1 },
      },
    },
    {
      skill: "reading",
      key: "ph_detailed_r",
      target: {
        title: t("ph_detailed_r"),
        target: null,
        resource: null,
        skill: "reading",
        activityCode: "P-TEST",
        timer: true,
        queue: { kind: "tests", skills: ["reading"], series: "practice", count: 1 },
      },
    },
    {
      skill: "writing",
      key: "ph_detailed_w",
      target: {
        title: t("ph_detailed_w"),
        target: null,
        resource: null,
        skill: "writing",
        activityCode: "W-T2",
        timer: true,
        lab: "writing",
        labTask: 2,
        labCount: 1,
      },
    },
    {
      skill: "speaking",
      key: "ph_detailed_s",
      target: {
        title: t("ph_detailed_s"),
        target: null,
        resource: null,
        skill: "speaking",
        activityCode: "S-PRAC",
        timer: true,
        lab: "speaking",
        labParts: [1, 2, 3],
      },
    },
  ];
  return (
    <div className="page wide stack-lg">
      <header className="stack-xs">
        <h1>{t("ph_detailed")}</h1>
        <p className="muted">{t("ph_detailed_body")}</p>
      </header>
      <section className="ph-skills">
        {items.map((it) => {
          const m = measured(it.skill);
          return (
            <article key={it.skill} className="card stack-xs">
              <div className="row">
                <span className="ph-ic" style={{ background: SKILL_STYLE[it.skill].bg }}>
                  <Icon name={SKILL_STYLE[it.skill].icon} color={SKILL_STYLE[it.skill].color} />
                </span>
                <h2>{t(`skill_${it.skill}`)}</h2>
              </div>
              <p className="small">{t(it.key as "ph_detailed_l")}</p>
              {m ? (
                <span className="ph-chip ok self-start">
                  <Icon name="check" size={13} /> {formatBand(m.band)} · {formatShortDate(m.recorded_at.slice(0, 10))}
                </span>
              ) : (
                <button className="btn primary self-start" onClick={() => props.onStudy(it.target)}>
                  <Icon name="play" size={12} /> {t("ph_open_test")}
                </button>
              )}
            </article>
          );
        })}
      </section>
      <p className="muted small">{t("ph_detailed_how")}</p>
      <div>
        <button className="btn big-btn" onClick={props.onBack}>
          {t("ph_back_to_result")}
        </button>
      </div>
    </div>
  );
}

/* ---------- the checkpoint (every third week of level-up) ---------- */

export function CheckpointView(props: {
  profile: Profile;
  onOpenTest: (test: PlacementTest) => void;
  onDetailed?: () => void;
  onOpenPlan?: (restart?: boolean) => void;
  onOpenProfile?: () => void;
  footer: (decided: boolean) => ReactNode;
}) {
  const { t, formatBand, formatShortDate, formatDate } = useI18n();
  const { list, add } = usePlacements();
  const [refresh, setRefresh] = useState(0);
  const { status } = usePhaseStatus(refresh);
  const [started, setStarted] = useState(false);
  const today = todayIso();
  const done13 = list ? latestSince(list, "dalilk_13english", today) : null;
  const before = useMemo(
    () =>
      (list ?? [])
        .filter((p) => p.test === "dalilk_13english" && p.taken_on < today && p.approx_band !== null)
        .sort((a, b) => b.taken_on.localeCompare(a.taken_on))[0] ?? null,
    [list, today],
  );
  if (!list || !status) return <div className="center-screen"><div className="spinner" aria-hidden="true" /></div>;
  const startPrep = async () => {
    await api.setPhase("examprep", today);
    setStarted(true);
    setRefresh((n) => n + 1);
  };
  return (
    <div className="page wide stack-lg">
      <header className="stack-xs">
        <h1>{t("ph_check_title", { d: formatDate(today) })}</h1>
        <p className="muted">{t("ph_check_sub")}</p>
      </header>
      {!done13 ? (
        <section className="card">
          <QuickTests
            since={today}
            onOpen={props.onOpenTest}
            placements={list}
            onSaved={(p) => {
              add(p);
              setRefresh((n) => n + 1);
            }}
          />
        </section>
      ) : (
        <>
          <GapCard
            status={status}
            profile={props.profile}
            title={t("ph_check_result")}
            chipFor={(n, tg) =>
              n === null ? null : n >= tg - 0.5 ? (
                readyChip(n, tg, t)
              ) : (
                <span className="ph-chip no">{t("ph_not_yet_by", { g: (tg - n).toFixed(1) })}</span>
              )
            }
          >
            {before && (
              <p className="muted small">
                {t("ph_was_now", { a: formatBand(before.approx_band), b: formatBand(status.gate.level) })}
              </p>
            )}
          </GapCard>
          {status.phase === "examprep" || started ? (
            <Verdict tone="go" icon="target" title={t("ph_prep_started")} body={t("ph_prep_started_body")} />
          ) : status.ready ? (
            <Verdict
              tone="go"
              icon="target"
              title={t("ph_ready_title")}
              body={t("ph_ready_body")}
              action={
                <div className="stack-xs">
                  <button className="btn ph-white big-btn" onClick={() => void startPrep()}>
                    {t("ph_start_prep")}
                  </button>
                  {props.onDetailed && (
                    <button className="btn ph-ghost" onClick={props.onDetailed}>
                      {t("ph_detailed_first")}
                    </button>
                  )}
                </div>
              }
            />
          ) : (
            <Verdict
              tone="wait"
              icon="redo"
              title={t("ph_not_yet")}
              body={t("ph_not_yet_body", {
                d: status.next_checkpoint ? formatShortDate(status.next_checkpoint) : "—",
              })}
            />
          )}
          {conflictAhead(status) && !started && (
            <ExamConflict
              status={status}
              onStartPrep={() => void startPrep()}
              onPostpone={() => props.onOpenPlan?.(true)}
              onLowerTarget={() => props.onOpenProfile?.()}
            />
          )}
          {!status.ready && (
            <section className="ph-rule row wrap">
              <Icon name="check" color="#0f6e5b" />
              <div className="stack-xs grow">
                <strong>{t("ph_when_ready")}</strong>
                <span className="muted small">{t("ph_when_ready_body")}</span>
              </div>
            </section>
          )}
        </>
      )}
      {props.footer(!!done13)}
    </div>
  );
}

/* ---------- home and plan pieces ---------- */

/** A short label for a task in the week view and today's list. */
export function chipLabel(task: PlanTask | PreviewTask, t: ReturnType<typeof useI18n>["t"]): string {
  const title = task.title;
  const after = title.includes(":") ? title.slice(title.indexOf(":") + 1).trim() : title;
  switch (task.activity_code) {
    case "L-EXT":
      return /BBC/.test(title) ? "BBC 6 Min" : t("chip_podcast");
    case "R-EXT":
      return t("chip_novel");
    case "R-STORY":
      return t("chip_story");
    case "V-CARDS":
    case "V-PHRASES":
      return t("chip_words");
    case "W-LANG": {
      // «كتابة: فقرة رأي» → «كتابة · رأي»; "Writing: a paragraph (opinion)" → "Writing · opinion"
      const genre = /\(([^)]+)\)/.exec(after)?.[1] ?? after.replace(/^فقرة\s+/, "");
      return t("chip_writing", { x: genre });
    }
    case "S-LANG":
      return t("chip_speaking", { x: after });
    case "CHECK":
      return t("chip_check");
    case "L-SPELL":
      return t("chip_spelling");
    case "S-PHRASE":
      return t("chip_phrases");
    case "T-VID":
      return t("chip_video");
    default:
      return title;
  }
}

/** Minutes by part (listening, reading, writing, speaking, words) for the charts. */
export function minutesByPart(tasks: (PlanTask | PreviewTask)[]): Record<string, number> {
  const out: Record<string, number> = { listening: 0, reading: 0, writing: 0, speaking: 0, words: 0, other: 0 };
  for (const x of tasks) {
    const key =
      x.skill === "vocabulary"
        ? "words"
        : ["listening", "reading", "writing", "speaking"].includes(x.skill)
          ? x.skill
          : "other";
    out[key] += x.planned_minutes;
  }
  return out;
}

export const PART_COLOR: Record<string, string> = {
  listening: "#2563EB",
  reading: "#0F766E",
  writing: "#C2410C",
  speaking: "#7C3AED",
  words: "#BE185D",
  other: "#475569",
};

/** «ليه الوقت متوزع كده»: the day's parts as bars. */
export function WhySplit(props: { tasks: (PlanTask | PreviewTask)[]; phase: PlanPhase }) {
  const { t } = useI18n();
  const parts = minutesByPart(props.tasks);
  const total = Object.values(parts).reduce((a, b) => a + b, 0) || 1;
  const keys = ["listening", "reading", "writing", "speaking", "words", "other"].filter((k) => parts[k] > 0);
  return (
    <article className="card stack">
      <h2>{t("ph_why_title")}</h2>
      <p className="muted small">{t(props.phase === "levelup" ? "ph_why_levelup" : "ph_why_examprep")}</p>
      <ul className="ph-bars">
        {keys.map((k) => (
          <li key={k}>
            <span>{t(`part_${k}` as "part_listening")}</span>
            <span className="ph-bar-track">
              <span style={{ width: `${(parts[k] / total) * 100}%`, background: PART_COLOR[k] }} />
            </span>
            <strong dir="ltr">{Math.round((parts[k] / total) * 100)}%</strong>
          </li>
        ))}
      </ul>
    </article>
  );
}

/** One day as coloured chips (the plan's week view). */
export function DayChips(props: { tasks: (PlanTask | PreviewTask)[] }) {
  const { t } = useI18n();
  const merged: { label: string; minutes: number; skill: string }[] = [];
  for (const x of props.tasks) {
    const label = chipLabel(x, t);
    const same = merged.find((m) => m.label === label);
    if (same) same.minutes += x.planned_minutes;
    else merged.push({ label, minutes: x.planned_minutes, skill: x.skill });
  }
  return (
    <ul className="ph-chips">
      {merged.map((m, i) => (
        <li key={i} className={`ph-daychip sk-${m.skill}`}>
          <span>{m.label}</span>
          <strong dir="ltr">{formatHM(m.minutes)}</strong>
        </li>
      ))}
    </ul>
  );
}

/* ---------- the stories by band (Library) ---------- */

export function StoriesByBand(props: { level: number | null; onOpen: (url: string, title: string) => void }) {
  const { t, formatBand } = useI18n();
  const mine = bucketOf(props.level);
  return (
    <section className="stack">
      <div className="stack-xs">
        <h2>{t("st_title")}</h2>
        <p className="muted small">{t("st_sub")}</p>
      </div>
      <div className="ph-buckets">
        {BUCKETS.map((b) => (
          <article key={b.id} className={`card stack-xs${b.id === mine ? " ph-mine" : ""}`}>
            <div className="row wrap">
              <h3 className="grow">{t("st_range", { a: formatBand(b.from), b: formatBand(b.to) })}</h3>
              <span className="ph-chip ok">≈ {b.cefr}</span>
              {b.id === mine && props.level !== null && (
                <span className="ph-chip here">{t("st_you", { b: formatBand(props.level) })}</span>
              )}
            </div>
            <div className="ph-src">
              <strong>{t("st_dalilk")}</strong>
              <span className="muted small">{t(`st_dalilk_${b.id}` as "st_dalilk_b1")}</span>
            </div>
            {BUCKET_SOURCES[b.id].map((src) => (
              <button
                key={src}
                className="ph-src ph-src-btn"
                onClick={() => props.onOpen(STORY_SOURCES[src].url, STORY_SOURCES[src].name)}
              >
                <strong dir="ltr">{STORY_SOURCES[src].name}</strong>
                <span className="muted small">{t(`st_${src}_${b.id}` as "st_bc_story_b1")}</span>
              </button>
            ))}
          </article>
        ))}
      </div>
      <article className="card stack-xs">
        <h3>{t("st_how")}</h3>
        <ul className="ph-list">
          <li>{t("st_how_1")}</li>
          <li>{t("st_how_2")}</li>
          <li>{t("st_how_3")}</li>
        </ul>
        <p className="muted small">{t("st_source_note")}</p>
      </article>
    </section>
  );
}
