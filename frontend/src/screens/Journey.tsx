// v0.0.18 (owner, 2026-11-28, D-049): «إيه اللي في البرنامج» (what the app holds, in three
// columns, with our own numbers from the library). The journey map moved to Phase.tsx in
// v0.0.20 (D-051): level-up → checkpoint → exam prep → the exam.

import { useEffect, useState } from "react";
import { api } from "../api";
import { useI18n } from "../i18n";
import { Icon, type IconName } from "../icons";
import type { LibrarySummary } from "../types";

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
