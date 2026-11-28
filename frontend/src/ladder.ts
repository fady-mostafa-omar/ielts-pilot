// v0.0.19 (owner, 2026-11-05/28, D-050): the writing and speaking labs from the first day, on a
// ladder — A (first half of the development weeks), B (second half), C (the exam weeks) —
// each step a real piece of the exam, until the exam in full at its real time. The planner
// picks the step (W-STEP / S-STEP); this file says what each step asks for.

export type Stage = "A" | "B" | "C";
export type WritingStepId = "A-T1" | "A-T2" | "B-T1" | "B-T2" | "C-T1" | "C-T2";
export type SpeakingStepId = "A-P1" | "B-P1" | "B-P2" | "C-P23";
export type StepId = WritingStepId | SpeakingStepId;

/** The pieces of each task, in the order of the exam (the book's paragraph plans). */
export const T2_PIECES = ["intro", "body1", "body2", "conclusion"] as const;
export const T1_PIECES = ["intro", "overview", "details1", "details2"] as const;
export type Piece = (typeof T2_PIECES)[number] | (typeof T1_PIECES)[number];

/** The book's sentence roles, shown as a plan beside the answer (in our own words). */
export type Role =
  | "opinion"
  | "reason"
  | "compare"
  | "idea"
  | "example"
  | "result"
  | "paraphrase"
  | "overview"
  | "details"
  | "background"
  | "question"
  | "plan";

export type Criterion = "task" | "coherence" | "lexical" | "grammar" | "fluency" | "pronunciation";

export interface WritingStep {
  id: WritingStepId;
  stage: Stage;
  task: 1 | 2;
  pieces: Piece[];
  words: [number, number];
  minutes: number; // the writing clock (the rest of the task's time is for the marking)
  roles: Role[];
  marks: Criterion[]; // approximate marks only for these
  ask: string; // for the tutor, in English
}

export interface SpeakingStep {
  id: SpeakingStepId;
  stage: Stage;
  parts: (1 | 2 | 3)[];
  rounds: number; // questions, one at a time
  prepSeconds: number;
  limitSeconds: number; // the recording stops by itself
  marks: Criterion[];
  ask: string;
  tenses: boolean; // past, present and future in the answer
}

export const WRITING_STEPS: Record<WritingStepId, WritingStep> = {
  "A-T2": {
    id: "A-T2", stage: "A", task: 2, pieces: ["intro"], words: [25, 50], minutes: 4,
    roles: ["opinion", "reason"], marks: ["lexical", "grammar"],
    ask: "Today I write only my opinion on the question and one reason for it, in two or three sentences (in the exam this is part of the introduction).",
  },
  "A-T1": {
    id: "A-T1", stage: "A", task: 1, pieces: ["details1"], words: [25, 45], minutes: 4,
    roles: ["compare"], marks: ["lexical", "grammar"],
    ask: "Today I write only two sentences that compare two figures from the chart (in the exam this is one sentence of a details paragraph).",
  },
  "B-T2": {
    id: "B-T2", stage: "B", task: 2, pieces: ["body1"], words: [80, 110], minutes: 8,
    roles: ["idea", "reason", "example", "result"], marks: ["coherence", "lexical", "grammar"],
    ask: "Today I write only one body paragraph: an idea, the reason for it, an example and the result (in the exam the essay has two of these).",
  },
  "B-T1": {
    id: "B-T1", stage: "B", task: 1, pieces: ["intro", "overview"], words: [50, 70], minutes: 8,
    roles: ["paraphrase", "overview"], marks: ["coherence", "lexical", "grammar"],
    ask: "Today I write only the introduction (the question in my own words) and the overview (the main trends, without numbers).",
  },
  "C-T2": {
    id: "C-T2", stage: "C", task: 2, pieces: ["intro", "body1"], words: [130, 170], minutes: 12,
    roles: ["background", "question", "plan", "idea", "reason", "example", "result"],
    marks: ["task", "coherence", "lexical", "grammar"],
    ask: "Today I write the introduction and the first body paragraph, timed.",
  },
  "C-T1": {
    id: "C-T1", stage: "C", task: 1, pieces: ["intro", "overview", "details1"], words: [100, 130],
    minutes: 12, roles: ["paraphrase", "overview", "details"],
    marks: ["task", "coherence", "lexical", "grammar"],
    ask: "Today I write the introduction, the overview and the first details paragraph, timed.",
  },
};

export const SPEAKING_STEPS: Record<SpeakingStepId, SpeakingStep> = {
  "A-P1": {
    id: "A-P1", stage: "A", parts: [1], rounds: 1, prepSeconds: 0, limitSeconds: 45,
    marks: ["lexical", "grammar"], tenses: false,
    ask: "Ask me ONE Part 1 question about everyday life. I answer in about 30 seconds using ROM.",
  },
  "B-P1": {
    id: "B-P1", stage: "B", parts: [1], rounds: 2, prepSeconds: 0, limitSeconds: 45,
    marks: ["fluency", "lexical", "grammar"], tenses: false,
    ask: "Ask me ONE Part 1 question at a time, at the exam's pace; today we do two questions on one topic.",
  },
  "B-P2": {
    id: "B-P2", stage: "B", parts: [2], rounds: 1, prepSeconds: 30, limitSeconds: 75,
    marks: ["fluency", "lexical", "grammar"], tenses: true,
    ask: "Give me ONE short Part 2 cue card: I prepare for 30 seconds and speak for about one minute.",
  },
  "C-P23": {
    id: "C-P23", stage: "C", parts: [2, 3], rounds: 2, prepSeconds: 60, limitSeconds: 130,
    marks: ["fluency", "lexical", "grammar", "pronunciation"], tenses: true,
    ask: "Give me ONE Part 2 cue card (one minute to prepare, up to two minutes to speak). After you mark it, when I write next, ask me ONE Part 3 question on the same topic.",
  },
};

export function writingStep(id: string | null | undefined): WritingStep | null {
  return id && id in WRITING_STEPS ? WRITING_STEPS[id as WritingStepId] : null;
}

export function speakingStep(id: string | null | undefined): SpeakingStep | null {
  return id && id in SPEAKING_STEPS ? SPEAKING_STEPS[id as SpeakingStepId] : null;
}

/** The ladder's stage today from the plan's weeks: A, B in the development weeks, C after. */
export function stageOf(sequence: string[], current: number): Stage {
  const dev = sequence.filter((w) => w.startsWith("dev")).length;
  if (current >= dev) return "C";
  return current < Math.ceil(dev / 2) ? "A" : "B";
}
