// v0.0.21 (owner, 2026-12-21; images fix-f, fix-g): the Library's listening and reading
// shelves. Listening: Dalilk's two podcasts and BBC's 6 Minute English, the same player and
// four stages, an episode heard never comes back. Reading: Dalilk's novels and short stories
// (British Council, Linguapress) by band, one at a time, a story read never comes back. The
// plan's tasks take the next item from the same lists, so extra practice here carries on.

import { useEffect, useState } from "react";
import { api } from "../api";
import { useI18n } from "../i18n";
import { Icon } from "../icons";
import { BUCKETS, bucketOf } from "../phase";
import type { ContentItem, Episode, NovelLevel, PodcastFeed, StoryBucket, StoryProvider } from "../types";
import { STORY_SITES } from "./ContentQueue";
import type { StudyTarget } from "./Study";

const PODCASTS: { feed: PodcastFeed; name: string; sub: string; color: string; bg: string }[] = [
  { feed: "dalilk_ielts", name: "shelf_dalilk_ielts", sub: "shelf_dalilk_ielts_sub", color: "#2563eb", bg: "#e8eefc" },
  { feed: "dalilk_english", name: "shelf_dalilk_english", sub: "shelf_dalilk_english_sub", color: "#0e7490", bg: "#dff3f7" },
  { feed: "bbc_6min", name: "shelf_bbc", sub: "shelf_bbc_sub", color: "#1d4ed8", bg: "#e8eefc" },
];

type Shelf = { total: number; listened: number; next: Episode | null };

function useShelf(feed: PodcastFeed): Shelf | null {
  const [shelf, setShelf] = useState<Shelf | null>(null);
  useEffect(() => {
    let live = true;
    void Promise.all([
      api.podcastList(feed).catch(() => null),
      api.podcastNext(feed).catch(() => null),
    ]).then(([list, next]) => {
      if (live) setShelf({ total: list?.total ?? 0, listened: list?.listened ?? 0, next });
    });
    return () => {
      live = false;
    };
  }, [feed]);
  return shelf;
}

function PodcastCard(props: (typeof PODCASTS)[number] & { onStudy: (s: StudyTarget) => void }) {
  const { t } = useI18n();
  const shelf = useShelf(props.feed);
  const name = t(props.name as "shelf_bbc");
  const started = !!shelf?.next && (shelf.next.stage > 1 || shelf.next.position_seconds > 0);
  const going = (shelf?.listened ?? 0) > 0 || started;
  const pct = shelf && shelf.total ? Math.min(100, (shelf.listened / shelf.total) * 100) : 0;
  return (
    <article className="shelf-card">
      <div className="shelf-top">
        <span className="shelf-ic" style={{ background: props.bg }}>
          <Icon name="headphones" color={props.color} size={22} />
        </span>
        <div className="stack-xs">
          <b dir="auto">{name}</b>
          <span className="muted small">{t(props.sub as "shelf_bbc_sub")}</span>
        </div>
      </div>
      <div className="meter" aria-hidden="true">
        <span style={{ width: `${pct}%` }} />
      </div>
      <span className="muted small">
        {shelf === null
          ? "…"
          : shelf.total
            ? t("shelf_heard", { n: shelf.listened, m: shelf.total })
            : t("shelf_not_loaded")}
      </span>
      {shelf?.next && (
        <div className="shelf-next small">
          {t("shelf_next_episode")}{" "}
          <b dir="auto">{shelf.next.number !== null ? `#${shelf.next.number}` : shelf.next.title}</b>
          {shelf.next.stage > 1 && <> · {t("shelf_stage", { n: shelf.next.stage })}</>}
        </div>
      )}
      <button
        className={`btn${going ? " primary" : ""} self-stretch`}
        onClick={() =>
          props.onStudy({
            title: name,
            target: null,
            resource: null,
            skill: "listening",
            activityCode: "L-EXT",
            timer: true,
            podcast: props.feed,
          })
        }
      >
        <Icon name="play" size={12} /> {going ? t("shelf_continue") : t("shelf_start")}
      </button>
    </article>
  );
}

export function ListeningShelf(props: { onStudy: (s: StudyTarget) => void }) {
  const { t } = useI18n();
  return (
    <section className="stack">
      <div className="stack-xs">
        <h2>{t("shelf_listen_title")}</h2>
        <p className="muted small">{t("shelf_listen_sub")}</p>
      </div>
      <div className="shelf-grid">
        {PODCASTS.map((p) => (
          <PodcastCard key={p.feed} {...p} onStudy={props.onStudy} />
        ))}
      </div>
    </section>
  );
}

/* ---------- reading: novels and stories by band ---------- */

const NOVEL_OF: Record<StoryBucket, NovelLevel> = { b1: "beginner", b2: "intermediate", c1: "upper" };
const SITES: StoryProvider[] = ["bc", "linguapress"];

function useCount(kind: string, level: string, providers?: string) {
  const [count, setCount] = useState<{ total: number; done: number } | null>(null);
  useEffect(() => {
    let live = true;
    void api
      .contentCount({ kind, level, providers })
      .then((c) => live && setCount(c))
      .catch(() => live && setCount(null));
    return () => {
      live = false;
    };
  }, [kind, level, providers]);
  return count;
}

function NovelsCard(props: { bucket: StoryBucket; onStudy: (s: StudyTarget) => void }) {
  const { t } = useI18n();
  const level = NOVEL_OF[props.bucket];
  const count = useCount("novel", level);
  return (
    <article className="shelf-card">
      <div className="shelf-top">
        <span className="shelf-ic" style={{ background: "#ddf3ef" }}>
          <Icon name="book" color="#0f766e" size={22} />
        </span>
        <div className="stack-xs">
          <b>{t("shelf_novels")}</b>
          <span className="muted small">
            {t(`q_lvl_${level}`)} · {t("shelf_novels_sub")}
          </span>
        </div>
      </div>
      <Progress count={count} unit="shelf_read_novels" />
      <button
        className="btn primary self-stretch"
        disabled={!!count && count.done >= count.total}
        onClick={() =>
          props.onStudy({
            title: t("shelf_novels"),
            target: null,
            resource: null,
            skill: "reading",
            activityCode: "R-EXT",
            timer: true,
            queue: { kind: "novel", level, endless: true },
          })
        }
      >
        <Icon name="play" size={12} /> {t("shelf_next_novel")}
      </button>
    </article>
  );
}

function Progress(props: { count: { total: number; done: number } | null; unit: "shelf_read_novels" | "shelf_read_stories" }) {
  const { t } = useI18n();
  const c = props.count;
  return (
    <>
      <div className="meter" aria-hidden="true">
        <span style={{ width: `${c && c.total ? (c.done / c.total) * 100 : 0}%` }} />
      </div>
      <span className="muted small">{c ? t(props.unit, { n: c.done, m: c.total }) : "…"}</span>
    </>
  );
}

function StoriesCard(props: { bucket: StoryBucket; site: StoryProvider; onStudy: (s: StudyTarget) => void }) {
  const { t } = useI18n();
  const count = useCount("story", props.bucket, props.site);
  const [list, setList] = useState<ContentItem[] | null>(null);
  useEffect(() => {
    let live = true;
    void api
      .contentQueue({ kind: "story", level: props.bucket, providers: props.site, limit: 50, review: true })
      .then((l) => live && setList(l.filter((x) => x.level === props.bucket)))
      .catch(() => live && setList([]));
    return () => {
      live = false;
    };
  }, [props.bucket, props.site]);
  const nextIndex = (list ?? []).findIndex((x) => !x.completed_at);
  // the last two read, the next one, and a few after it
  const shown = (list ?? []).filter(
    (_, i) => (nextIndex === -1 ? i >= (list?.length ?? 0) - 3 : i >= nextIndex - 2 && i <= nextIndex + 3),
  );
  const cefr = list?.[0]?.meta?.cefr;
  const name = STORY_SITES[props.site];
  return (
    <article className="shelf-card">
      <div className="shelf-top">
        <span className="shelf-ic" style={{ background: "#ddf3ef" }}>
          <Icon name="book" color="#0f766e" size={22} />
        </span>
        <div className="stack-xs">
          <b dir="ltr">{name}</b>
          <span className="muted small">
            {cefr && <bdi dir="ltr">{cefr}</bdi>} · {t(`shelf_${props.site}_sub` as "shelf_bc_sub")}
          </span>
        </div>
      </div>
      <Progress count={count} unit="shelf_read_stories" />
      {shown.length > 0 && (
        <ol className="shelf-list">
          {shown.map((x) => {
            const i = (list ?? []).indexOf(x);
            const state = x.completed_at ? "done" : i === nextIndex ? "next" : "";
            return (
              <li key={x.id} className={state}>
                <span className="n">{state === "done" ? <Icon name="check" size={13} color="#fff" /> : i + 1}</span>
                <span className="grow" dir="ltr">
                  {x.title}
                </span>
                {state === "done" && <span className="small">{t("shelf_read")}</span>}
                {state === "next" && <span className="ph-chip here">{t("shelf_next")}</span>}
              </li>
            );
          })}
        </ol>
      )}
      <button
        className="btn primary self-stretch"
        disabled={nextIndex === -1}
        onClick={() =>
          props.onStudy({
            title: name,
            target: null,
            resource: null,
            skill: "reading",
            activityCode: "R-STORY",
            timer: true,
            queue: { kind: "stories", bucket: props.bucket, count: 1, providers: [props.site], endless: true },
          })
        }
      >
        <Icon name="play" size={12} /> {nextIndex === -1 ? t("shelf_all_read") : t("shelf_next_story")}
      </button>
    </article>
  );
}

export function ReadingShelf(props: { level: number | null; onStudy: (s: StudyTarget) => void }) {
  const { t, formatBand } = useI18n();
  const mine = bucketOf(props.level);
  const [bucket, setBucket] = useState<StoryBucket>(mine);
  useEffect(() => setBucket(mine), [mine]);
  return (
    <section className="stack">
      <div className="stack-xs">
        <h2>{t("shelf_read_title")}</h2>
        <p className="muted small">{t("shelf_read_sub")}</p>
      </div>
      <div className="chips" role="tablist">
        {BUCKETS.map((b) => (
          <button
            key={b.id}
            role="tab"
            aria-selected={bucket === b.id}
            className={`chip-btn${bucket === b.id ? " active" : ""}`}
            onClick={() => setBucket(b.id)}
          >
            {t("st_range", { a: formatBand(b.from), b: formatBand(b.to) })} · {b.cefr}
            {b.id === mine && props.level !== null && <> · {t("shelf_you_here")}</>}
          </button>
        ))}
      </div>
      <div className="shelf-grid">
        <NovelsCard bucket={bucket} onStudy={props.onStudy} />
        {SITES.map((site) => (
          <StoriesCard key={`${bucket}-${site}`} bucket={bucket} site={site} onStudy={props.onStudy} />
        ))}
      </div>
      <p className="muted small">{t("shelf_read_note")}</p>
    </section>
  );
}
