// First-run setup wizard (PRD F1): name → target → exam date and time → review. v0.0.20
// (owner, 2026-12-21, D-051): the level comes after, from «اعرف امتحانك» and Dalilk's two
// quick tests, so it is asked once, in one place.

import { useState } from "react";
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
import { BrandMark, Icon } from "../icons";
import { todayIso } from "../plan";

const HOURS_PER_BAND = 100; // owner, 2026-11-03: fixed
import {
  SKILLS,
  type ExamFormat,
  type Lang,
  type Profile,
} from "../types";

const STEPS = ["welcome", "goals", "time", "review"] as const;

export function SetupScreen(props: {
  lang: Lang;
  onLangChange: (lang: Lang) => void;
  onDone: (profile: Profile) => void;
}) {
  const { t, formatBand, formatDate, formatDays, formatHours } = useI18n();
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [goals, setGoals] = useState<GoalsDraft>(goalsDefault);
  const [time, setTime] = useState<TimeDraft>(timeDefault);
  const [showErrors, setShowErrors] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [keepSignIn, setKeepSignIn] = useState(false);
  const hoursPerBand = HOURS_PER_BAND; // owner, 2026-11-03: fixed, 100 hours per band
  const [examFormat, setExamFormat] = useState<ExamFormat | null>(null);
  const goalErrors = validateGoals(goals, t);
  const current = STEPS[step];
  const stepValid =
    current === "goals"
      ? Object.keys(goalErrors).filter((k) => k !== "exam_date").length === 0
      : current === "time"
        ? !goalErrors.exam_date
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
    setSaving(true);
    setError(null);
    try {
      const profile = await api.saveProfile(
        toProfileInput({ display_name: name, interface_language: props.lang }, goals, time),
      );
      await api.saveSettings({
        web_keep_signin: keepSignIn,
        hours_per_band: hoursPerBand,
        study_weekdays: time.weekdays,
        plan_start: todayIso(),
        ...(examFormat ? { exam_format: examFormat } : {}),
      });
      props.onDone(profile);
    } catch (e) {
      setError(t("err_generic", { msg: e instanceof ApiError ? e.message : String(e) }));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="setup">
      <div className="setup-card">
        <div className="progress" aria-hidden="true">
          {STEPS.map((s, i) => (
            <span key={s} className={i <= step ? "done" : ""} />
          ))}
        </div>
        <p className="muted small">{t("step_of", { n: step + 1, total: STEPS.length })}</p>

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

        {current === "goals" && (
          <section className="stack">
            <h1>{t("goals_title")}</h1>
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
          </section>
        )}

        {current === "review" && (
          <section className="stack">
            <h1>{t("review_title")}</h1>
            <dl className="summary">
              <dt>{t("field_target_overall")}</dt>
              <dd>{formatBand(goals.target_overall)}</dd>
              {goals.custom &&
                SKILLS.map((s) => (
                  <div key={s} className="summary-pair">
                    <dt>{t(`skill_${s}`)}</dt>
                    <dd>{formatBand(goals.targets[s])}</dd>
                  </div>
                ))}
              <dt>{t("field_minimum")}</dt>
              <dd>{formatBand(goals.minimum_per_skill)}</dd>
              <dt>{t("field_exam_date")}</dt>
              <dd>{goals.exam_date ? formatDate(goals.exam_date) : t("not_set")}</dd>
              <dt>{t("time_title")}</dt>
              <dd>
                {t("home_week_plan", {
                  days: formatDays(time.weekdays.length),
                  hours: formatHours(time.study_minutes_per_day),
                })}
              </dd>
              <dt>{t("consent_short")}</dt>
              <dd>{keepSignIn ? t("yes") : t("no")}</dd>
            </dl>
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
          {current !== "review" ? (
            <button className="btn primary" onClick={next}>
              {t("next")}
            </button>
          ) : (
            <button className="btn primary" disabled={saving} onClick={() => void finish()}>
              {saving ? t("saving") : t("finish")}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
