// v0.0.18 (owner, 2026-11-28, D-049): two pieces in the look of the owner's reference —
// «خريطة رحلتك» (the personal path: development, exam weeks, final full tests, the exam,
// with "you are here") and «إيه اللي في البرنامج» (what the app holds, in three columns,
// with our own numbers from the library).

import { useEffect, useState } from "react";
import { api } from "../api";
import { useI18n } from "../i18n";
import { Icon, type IconName } from "../icons";
import { stageOf } from "../ladder";
import { todayIso } from "../plan";
import type { LibrarySummary, PlanSummary } from "../types";

type Station = "dev" | "exam_weeks" | "final" | "exam";

const STATION_ICON: Record<Station, IconName> = {
  dev: "trend",
  exam_weeks: "target",
  final: "flag",
  exam: "check",
};

export function JourneyMap(props: { summary: PlanSummary }) {
  const { t, formatShortDate } = useI18n();
  const s = props.summary;
  const seq = s.week_plan?.sequence ?? [];
  const devWeeks = seq.filter((w) => w.startsWith("dev")).length;
  const examWeeks = seq.length - devWeeks;
  const today = todayIso();
  const current = s.week_plan?.current ?? 0;
  let here: Station = current < devWeeks ? "dev" : "exam_weeks";
  if (s.goal_date && today >= s.goal_date) here = "final";
  if (s.exam_date && today >= s.exam_date) here = "exam";
  const order: Station[] = ["dev", "exam_weeks", "final", "exam"];
  const stage = stageOf(seq, current); // v0.0.19: the labs' ladder (D-050)
  const at = order.indexOf(here);

  const sub: Record<Station, string> = {
    dev: t("jr_weeks", { n: devWeeks }),
    exam_weeks: t("jr_weeks", { n: examWeeks }),
    final: s.goal_date ? formatShortDate(s.goal_date) : t("jr_end"),
    exam: s.exam_date ? formatShortDate(s.exam_date) : t("jr_no_date"),
  };

  return (
    <section className="card stack journey">
      <h2 className="row">
        <Icon name="route" color="#12806A" /> {t("jr_title")}
      </h2>
      <ol className="journey-track">
        {order.map((st, i) => (
          <li key={st} className={`jr-station${i < at ? " done" : i === at ? " now" : ""}`}>
            <span className="jr-icon">
              <Icon name={i < at ? "check" : STATION_ICON[st]} size={18} />
            </span>
            <span className="jr-name">{t(`jr_${st}`)}</span>
            <span className="jr-sub small">{sub[st]}</span>
            {st === "dev" && devWeeks > 0 && (
              <span className="jr-stages small">
                {(["A", "B"] as const).map((x) => (
                  <span key={x} className={stage === x && here === "dev" ? "on" : ""}>
                    {t(`stage_${x}`)}
                  </span>
                ))}
              </span>
            )}
            {st === "exam_weeks" && (
              <span className="jr-stages small">
                <span className={here === "exam_weeks" ? "on" : ""}>{t("stage_C")}</span>
              </span>
            )}
            {i === at && <span className="jr-here small">{t("jr_here")}</span>}
          </li>
        ))}
      </ol>
      {here === "dev" || here === "exam_weeks" ? (
        <p className="muted small">
          {t("jr_week_of", { n: Math.min(current + 1, seq.length || 1), m: seq.length || 1 })}
        </p>
      ) : null}
    </section>
  );
}

const CONTENT_ICON: Record<string, IconName> = {
  podcast: "headphones",
  novels: "book",
  words: "cards",
  phrases: "cards",
  technique_videos: "play",
  practice_videos: "target",
  phrase_videos: "volume",
  samples: "check",
  lr_tests: "flag",
  mocks: "flag",
  writing_questions: "pen",
  speaking_questions: "mic",
};

export function ContentsCard() {
  const { t } = useI18n();
  const [data, setData] = useState<LibrarySummary | null>(null);
  useEffect(() => {
    void api
      .librarySummary()
      .then(setData)
      .catch(() => setData(null));
  }, []);
  if (!data) return null;
  const columns: [keyof LibrarySummary, IconName][] = [
    ["practice", "trend"],
    ["techniques", "target"],
    ["tests", "flag"],
  ];
  return (
    <section className="card stack contents-card">
      <h2>
        {t("ct_title_a")} <span className="hl">{t("ct_title_b")}</span>
      </h2>
      <div className="contents-cols">
        {columns.map(([col, icon]) => (
          <div key={col} className="contents-col">
            <div className="contents-head">
              <Icon name={icon} size={16} /> {t(`ct_${col}`)}
            </div>
            <p className="muted small">{t(`ct_${col}_sub`)}</p>
            <ul>
              {data[col].map((row) => (
                <li key={row.key}>
                  <strong className="contents-n">{row.n > 0 ? row.n : "—"}</strong>
                  <span>
                    <Icon name={CONTENT_ICON[row.key] ?? "check"} size={14} />{" "}
                    {t(`ct_${row.key}` as "ct_podcast")}
                  </span>
                </li>
              ))}
              {col === "tests" && (
                <li>
                  <strong className="contents-n">∞</strong>
                  <span>
                    <Icon name="pen" size={14} /> {t("ct_labs")}
                  </span>
                </li>
              )}
            </ul>
          </div>
        ))}
      </div>
      <p className="muted small">{t("ct_note")}</p>
    </section>
  );
}
