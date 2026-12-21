// First-run setup wizard (PRD F1). v0.0.21 (owner, 2026-12-21; images fix-a, fix-b, fix-c):
// the level comes before the target and the time, so the time step can say at once whether
// the plan fits and the least daily time that makes it. Order: welcome → «اعرف امتحانك» →
// Dalilk's two quick tests → target → time and exam date (with the check) → the result page.
// The app never turns answers into a band itself: the learner types what Dalilk showed (D-044).

import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import {
  ExamFormatPicker,
  GoalsFields,
  TimeFields,
  goalsDefault,
  timeDefault,
  toProfileInput,
  validateGoals,
  type GoalsDraft,
  type TimeDraft,
} from "../forms";
import { useI18n } from "../i18n";
import { BrandMark, Icon, type IconName } from "../icons";
import { addDays, dayKey, todayIso } from "../plan";
import { SKILLS, type ExamFormat, type Feasibility, type Lang, type Placement, type PlacementTest, type Profile } from "../types";
import { KnowExamBody, QuickTests, TestRunner, usePlacements } from "./Phase";

const HOURS_PER_BAND = 100; // owner, 2026-11-03: fixed
const STEPS = ["welcome", "know", "placement", "goals", "time"] as const;
const CHIPS = [...STEPS, "result"] as const;
type Step = (typeof STEPS)[number];

/** Minutes as h:mm (2:30), the way the owner writes daily time. */
export function clock(minutes: number): string {
  return `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`;
}

/** The latest 13English approximate score typed in the last two weeks. */
function levelFrom(list: Placement[] | null, since: string): number | null {
  const last = (list ?? [])
    .filter((p) => p.test === "dalilk_13english" && p.taken_on >= since && p.approx_band !== null)
    .sort((a, b) => b.taken_on.localeCompare(a.taken_on) || b.id - a.id)[0];
  return last?.approx_band ?? null;
}

export function SetupScreen(props: {
  lang: Lang;
  onLangChange: (lang: Lang) => void;
  onDone: (profile: Profile) => void;
}) {
  const { t, formatBand } = useI18n();
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [goals, setGoals] = useState<GoalsDraft>(goalsDefault);
  const [time, setTime] = useState<TimeDraft>(timeDefault);
  const [showErrors, setShowErrors] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [keepSignIn, setKeepSignIn] = useState(false);
  const [examFormat, setExamFormat] = useState<ExamFormat | null>(null);
  const [openTest, setOpenTest] = useState<PlacementTest | null>(null);
  const [skipped, setSkipped] = useState(false);
  const [fit, setFit] = useState<Feasibility | null>(null);
  const { list, add } = usePlacements();
  const since = dayKey(addDays(new Date(), -14));
  const level = levelFrom(list, since);
  const goalErrors = validateGoals(goals, t);
  const current: Step = STEPS[step];
  const stepValid =
    current === "goals"
      ? Object.keys(goalErrors).filter((k) => k !== "exam_date").length === 0
      : current === "time"
        ? !goalErrors.exam_date
        : current === "placement"
          ? level !== null || skipped
          : true;

  function next() {
    if (!stepValid) {
      setShowErrors(true);
      return;
    }
    setShowErrors(false);
    setStep((s) => Math.min(s + 1, STEPS.length - 1));
  }

  async function finish() {
    if (!stepValid) {
      setShowErrors(true);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const profile = await api.saveProfile(
        toProfileInput({ display_name: name, interface_language: props.lang }, goals, time),
      );
      await api.saveSettings({
        web_keep_signin: keepSignIn,
        hours_per_band: HOURS_PER_BAND,
        study_weekdays: time.weekdays,
        plan_start: todayIso(),
        know_exam_seen: true,
        ...(examFormat ? { exam_format: examFormat } : {}),
      });
      props.onDone(profile);
    } catch (e) {
      setError(t("err_generic", { msg: e instanceof ApiError ? e.message : String(e) }));
    } finally {
      setSaving(false);
    }
  }

  // v0.0.21 (owner): a test opens on the whole window; the speaking test follows 13English
  if (openTest) {
    return (
      <TestRunner
        test={openTest}
        chain
        keepSignIn={keepSignIn}
        existing={list ?? []}
        onSaved={add}
        onDone={() => setOpenTest(null)}
      />
    );
  }

  const nextChip = CHIPS[step + 1];
  const blocked = current === "time" && fit !== null && fit.fits === false;

  return (
    <div className="setup">
      <div className="setup-card wide">
        <ol className="setup-chips" aria-label={t("step_of", { n: step + 1, total: CHIPS.length })}>
          {CHIPS.map((c, i) => (
            <li
              key={c}
              className={i < step ? "done" : i === step ? "now" : ""}
              aria-current={i === step ? "step" : undefined}
            >
              {i + 1}. {t(`setup_chip_${c}`)}
            </li>
          ))}
        </ol>

        {current === "welcome" && (
          <section className="stack">
            <BrandMark size={56} />
            <h1>{t("welcome_title")}</h1>
            <p>{t("welcome_body")}</p>
            <p className="note">{t("welcome_local")}</p>
            <p className="muted small">{t("about_independent")}</p>
            <div className="segmented" role="radiogroup" aria-label={t("field_language")}>
              {(["ar", "en"] as const).map((l) => (
                <button
                  key={l}
                  type="button"
                  role="radio"
                  aria-checked={props.lang === l}
                  className={props.lang === l ? "active" : ""}
                  onClick={() => props.onLangChange(l)}
                >
                  {t(`lang_${l}`)}
                </button>
              ))}
            </div>
            <label className="field">
              <span className="field-label">
                {t("field_name")} ({t("optional")})
              </span>
              <input value={name} maxLength={60} onChange={(e) => setName(e.target.value)} />
            </label>
            <ExamFormatPicker value={examFormat} onChange={setExamFormat} />
            <div className="consent">
              <label className="check">
                <input
                  type="checkbox"
                  checked={keepSignIn}
                  onChange={(e) => setKeepSignIn(e.target.checked)}
                />
                <strong>{t("consent_label")}</strong>
              </label>
              <p className="muted small">{t("consent_body")}</p>
            </div>
          </section>
        )}

        {current === "know" && (
          <section className="stack-lg">
            <header className="stack-xs">
              <h1>{t("ke_title")}</h1>
              <p className="muted">{t("ke_sub")}</p>
            </header>
            <KnowExamBody />
          </section>
        )}

        {current === "placement" && (
          <section className="stack">
            <h1>{t("ph_placement")}</h1>
            <p className="muted">{t("setup_placement_sub")}</p>
            {list === null ? (
              <div className="spinner" aria-hidden="true" />
            ) : (
              <QuickTests since={since} placements={list} onSaved={add} onOpen={setOpenTest} />
            )}
            <p className="muted small">{t("setup_detailed_later")}</p>
            {level === null && (
              <div className="stack-xs">
                <label className="check small">
                  <input type="checkbox" checked={skipped} onChange={(e) => setSkipped(e.target.checked)} />
                  {t("setup_skip_tests")}
                </label>
                {skipped && <p className="muted small">{t("setup_skip_note")}</p>}
                {showErrors && !skipped && (
                  <p className="field-message">{t("setup_need_13")}</p>
                )}
              </div>
            )}
          </section>
        )}

        {current === "goals" && (
          <section className="stack">
            <h1>{t("goals_title")}</h1>
            {level !== null && (
              <p className="note">{t("setup_level_line", { b: formatBand(level) })}</p>
            )}
            <GoalsFields
              value={goals}
              onChange={setGoals}
              errors={showErrors ? goalErrors : {}}
              showExamDate={false}
            />
          </section>
        )}

        {current === "time" && (
          <section className="stack">
            <h1>{t("schedule_title")}</h1>
            <label className={`field${showErrors && goalErrors.exam_date ? " field-error" : ""}`}>
              <span className="field-label row">
                <Icon name="flag" color="#12806A" /> {t("field_exam_date")} ({t("optional")})
              </span>
              <input
                type="date"
                value={goals.exam_date}
                min={todayIso()}
                onChange={(e) => setGoals({ ...goals, exam_date: e.target.value })}
              />
              {showErrors && goalErrors.exam_date && (
                <span className="field-message">{goalErrors.exam_date}</span>
              )}
              <span className="field-hint">{t("schedule_exam_hint")}</span>
            </label>
            <TimeFields value={time} onChange={setTime} />
            <FeasibilityCard
              level={level}
              target={goals.target_overall}
              examDate={goals.exam_date || null}
              minutes={time.study_minutes_per_day}
              weekdays={time.weekdays}
              onResult={setFit}
              onPickMinutes={(m) => setTime({ ...time, study_minutes_per_day: Math.min(m, 14 * 60) })}
              onPickExam={(d) => setGoals({ ...goals, exam_date: d })}
              onPickTarget={(b) =>
                setGoals({
                  ...goals,
                  target_overall: b,
                  targets: Object.fromEntries(
                    SKILLS.map((s) => [s, Math.min(goals.targets[s], b)]),
                  ) as GoalsDraft["targets"],
                })
              }
            />
            {error && (
              <p className="error-box" role="alert">
                {error}
              </p>
            )}
          </section>
        )}

        <div className="setup-nav">
          {step > 0 && (
            <button className="btn" disabled={saving} onClick={() => setStep((s) => s - 1)}>
              {t("back")}
            </button>
          )}
          <span className="spacer" />
          {current !== "time" ? (
            <button className="btn primary" onClick={next}>
              {t("setup_next_to", { name: t(`setup_chip_${nextChip}`) })}{" "}
              <Icon name="arrowLeft" size={16} className="flip-ltr" />
            </button>
          ) : blocked ? (
            <button className="btn" disabled={saving} onClick={() => void finish()}>
              {saving ? t("saving") : t("fz_go_anyway")}
            </button>
          ) : (
            <button className="btn primary" disabled={saving} onClick={() => void finish()}>
              {saving ? t("saving") : t("setup_next_to", { name: t("setup_chip_result") })}{" "}
              <Icon name="arrowLeft" size={16} className="flip-ltr" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

/** v0.0.21 (owner, 2026-12-21): does the plan fit, the least daily time, and three ways out. */
export function FeasibilityCard(props: {
  level: number | null;
  target: number;
  examDate: string | null;
  minutes: number;
  weekdays: number[];
  onResult?: (f: Feasibility | null) => void;
  onPickMinutes: (m: number) => void;
  onPickExam: (d: string) => void;
  onPickTarget: (b: number) => void;
}) {
  const { t, formatBand, formatDate } = useI18n();
  const [fit, setFit] = useState<Feasibility | null>(null);
  const { level, target, examDate, minutes, weekdays, onResult } = props;
  const days = weekdays.join(",");
  useEffect(() => {
    let live = true;
    const timer = window.setTimeout(() => {
      if (!days) return;
      void api
        .feasibility({
          today: todayIso(),
          level,
          target,
          exam_date: examDate,
          study_weekdays: days.split(",").map(Number),
          daily_minutes: minutes,
        })
        .then((f) => {
          if (!live) return;
          setFit(f);
          onResult?.(f);
        })
        .catch(() => {
          if (!live) return;
          setFit(null);
          onResult?.(null);
        });
    }, 250);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [level, target, examDate, minutes, days, onResult]);

  if (level === null) return <p className="note">{t("fz_no_level")}</p>;
  if (!fit) return null;
  const hours = (n: number | null) => t("fz_hours_n", { n: Math.round(n ?? 0) });
  const gate = Math.max(level, target - 0.5);

  if (fit.fits === null) {
    return (
      <section className="fz-card fz-info stack-xs">
        <h2 className="row">
          <Icon name="calendar" color="#12806A" /> {t("fz_no_date_title")}
        </h2>
        <p>
          {fit.ready
            ? t("fz_no_date_ready")
            : t("fz_no_date_body", { w: fit.levelup_weeks ?? 0, prep: fit.prep_weeks })}
        </p>
      </section>
    );
  }

  const ok = fit.fits;
  const opt = fit.options;
  const options: { icon: IconName; color: string; title: string; sub?: string; pick: () => void }[] = [];
  if (!ok && opt.daily_minutes !== null) {
    const m = opt.daily_minutes;
    options.push({ icon: "clock", color: "#B45309", title: t("fz_opt_time", { h: clock(m) }), pick: () => props.onPickMinutes(m) });
  }
  if (!ok && opt.exam_date) {
    const d = opt.exam_date;
    options.push({
      icon: "flag",
      color: "#12806A",
      title: t("fz_opt_exam", { d: formatDate(d) }),
      sub: t("fz_opt_exam_sub", { h: clock(minutes) }),
      pick: () => props.onPickExam(d),
    });
  }
  if (!ok && opt.target !== null) {
    const b = opt.target;
    options.push({
      icon: "target",
      color: "#7C3AED",
      title: t("fz_opt_target", { b: formatBand(b) }),
      sub: t("fz_opt_target_sub", { h: clock(minutes) }),
      pick: () => props.onPickTarget(b),
    });
  }
  const avail = Math.max(1, fit.levelup_weeks_available ?? 1);
  return (
    <section className={`fz-card ${ok ? "fz-fit" : "fz-nofit"} stack`}>
      <h2 className="row">
        <Icon name={ok ? "check" : "alert"} color={ok ? "#0f6e5b" : "#C2410C"} />
        {ok ? t("fz_fits") : fit.impossible ? t("fz_impossible") : t("fz_no_fit")}
      </h2>
      {fit.min_daily_minutes !== null ? (
        <p>
          {t("fz_min")} <b dir="ltr">{clock(fit.min_daily_minutes)}</b> · {t("fz_yours")}{" "}
          <b dir="ltr">{clock(minutes)}</b>
        </p>
      ) : (
        <p>{t("fz_impossible_body", { prep: fit.prep_weeks })}</p>
      )}
      <div className="fz-stats">
        <div className="fz-stat">
          <span className="muted small">{t("fz_level_target")}</span>
          <b dir="ltr">
            {formatBand(level)} → {formatBand(target)}
          </b>
        </div>
        <div className="fz-stat">
          <span className="muted small">{t("fz_hours_needed")}</span>
          <b>{hours(fit.total_hours)}</b>
        </div>
        <div className="fz-stat">
          {ok ? (
            <>
              <span className="muted small">{t("fz_days_left")}</span>
              <b>{t("fz_days_n", { n: fit.study_days_left ?? 0 })}</b>
            </>
          ) : (
            <>
              <span className="muted small">{t("fz_hours_at", { h: clock(minutes) })}</span>
              <b>{hours(fit.hours_available)}</b>
            </>
          )}
        </div>
      </div>
      <div className="fz-bar" aria-hidden="true">
        {fit.ready ? (
          <span className="prep" style={{ flex: 1 }}>
            {t("fz_bar_ready")}
          </span>
        ) : ok ? (
          <span className="up" style={{ flex: avail }}>
            {t("fz_bar_up", { w: fit.levelup_weeks ?? 0 })}
          </span>
        ) : (
          <span className="over" style={{ flex: Math.max(avail, fit.levelup_weeks ?? avail) }}>
            {t("fz_bar_up_over", { w: fit.levelup_weeks ?? 0 })}
          </span>
        )}
        {!fit.ready && (
          <span className="prep" style={{ flex: fit.prep_weeks }}>
            {ok ? t("fz_bar_prep", { w: fit.prep_weeks }) : t("fz_bar_prep_short", { w: fit.prep_weeks })}
          </span>
        )}
        {ok && (
          <span className="tests" style={{ flex: 1 }}>
            {t("fz_bar_tests")}
          </span>
        )}
      </div>
      <p className="muted small">
        {fit.ready
          ? t("fz_note_ready", { h: Math.round(fit.total_hours ?? 0) })
          : ok
            ? t("fz_note_fits", {
                gate: formatBand(gate),
                up: Math.round(fit.levelup_hours ?? 0),
                prep: fit.prep_weeks,
              })
            : t("fz_note_nofit", { prep: fit.prep_weeks, avail: fit.levelup_weeks_available ?? 0 })}
      </p>
      {options.length > 0 && (
        <div className="fz-options">
          {options.map((o) => (
            <button key={o.title} className="fz-option" onClick={o.pick}>
              <Icon name={o.icon} color={o.color} />
              <b>{o.title}</b>
              {o.sub && <span className="muted small">{o.sub}</span>}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
