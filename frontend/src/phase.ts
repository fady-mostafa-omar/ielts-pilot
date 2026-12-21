// v0.0.20 (owner, 2026-12-21, D-051): the two phases — level-up (language only) and exam
// prep — with the gate between them, and the level-up's reading sources by band. Every
// story opens on its own site; nothing is copied into the app (D-036).

import type { StoryBucket, StorySource } from "./types";

/** IELTS ↔ CEFR, approximate, as ielts.org gives it: 4–5 ≈ B1, 5.5–6.5 ≈ B2, 7–8 ≈ C1. */
export const BUCKETS: { id: StoryBucket; from: number; to: number; cefr: string }[] = [
  { id: "b1", from: 4, to: 5, cefr: "B1" },
  { id: "b2", from: 5.5, to: 6.5, cefr: "B2" },
  { id: "c1", from: 7, to: 8, cefr: "C1" },
];

export function bucketOf(level: number | null): StoryBucket {
  if (level === null || level < 5.5) return "b1";
  return level < 7 ? "b2" : "c1";
}

export const STORY_SOURCES: Record<StorySource, { name: string; url: string }> = {
  bc_story: {
    name: "British Council · Story zone",
    url: "https://learnenglish.britishcouncil.org/free-resources/general/story-zone",
  },
  linguapress_inter: { name: "Linguapress", url: "https://linguapress.com/inter" },
  linguapress_stories: { name: "Linguapress", url: "https://linguapress.com/short-stories" },
  linguapress_advanced: { name: "Linguapress", url: "https://linguapress.com/advanced" },
  nation_readers: {
    name: "Paul Nation · mid-frequency readers",
    url: "https://www.wgtn.ac.nz/lals/resources/readers",
  },
};

/** What each band reads (in the order of the Library page): Dalilk's novels first. */
export const BUCKET_SOURCES: Record<StoryBucket, StorySource[]> = {
  b1: ["bc_story", "linguapress_inter"],
  b2: ["bc_story", "linguapress_stories"],
  c1: ["nation_readers", "linguapress_advanced"],
};

/** Dalilk's two quick tests at a checkpoint: about a quarter of an hour. */
export const CHECK_MINUTES = 15;
