// v0.0.12 (D-026, D-042): the AI tutor through a prompt the app writes and copies; the
// owner pastes it into ChatGPT / Claude / Gemini himself (no typing into the site on his
// behalf) and pastes the reply back. The app keeps the context, so the tutor can be switched
// without losing anything. Marks in the reply are an opinion only (D-008): they are shown
// as such and never change the levels.

import type { SpeakingStep, WritingStep } from "./ladder";
import type {
  ExplanationLang,
  MistakeInput,
  SpeakTopic,
  TutorSite,
  WriteGenre,
} from "./types";

export const TUTOR_SITES: Record<TutorSite, { name: string; url: string }> = {
  chatgpt: { name: "ChatGPT", url: "https://chatgpt.com/" },
  claude: { name: "Claude", url: "https://claude.ai/new" },
  gemini: { name: "Gemini", url: "https://gemini.google.com/app" },
};

export const ERROR_CODES = [
  "GR-TENSE",
  "GR-ART",
  "GR-PREP",
  "GR-AGR",
  "GR-STRUCT",
  "VO-MEAN",
  "VO-COLL",
  "VO-FORM",
  "VO-SPELL",
  "WR-TASK",
  "WR-ORG",
  "WR-COH",
  "SP-HESIT",
  "SP-REPEAT",
  "SP-ORG",
  "WR-COPY", // v0.0.19: copied the question's words instead of paraphrasing
  "SP-SHORT", // v0.0.19: too short, or a part of ROM missing
] as const;

export interface TutorContext {
  studied: string[]; // videos finished this week
  tests: string[]; // tests done this week
  topMistakes: { code: string; count: number; example: string }[];
  recentMarks: number[];
}

export interface Learner {
  band: number | null; // the skill's current level, if known
  target: number; // v0.0.17: the skill's own target from the setup (target_writing / _speaking)
  explain: ExplanationLang;
  examFormat: string | null;
  words: string[]; // words he is learning (recent cards)
  context?: TutorContext; // v0.0.19: what the app knows and the tutor cannot see
}

function language(explain: ExplanationLang): string {
  if (explain === "ar_heavy") {
    return "Write every explanation in simple Egyptian Arabic; keep the English corrections and examples in English.";
  }
  if (explain === "en_heavy") return "Write everything in clear, simple English.";
  return "Explain in simple English and add a short note in Egyptian Arabic after each point.";
}

function whyLanguage(explain: ExplanationLang): string {
  return explain === "en_heavy" ? "in simple English" : "in short, simple Egyptian Arabic";
}

/** v0.0.19 (owner, 2026-11-28, D-050): the tutor outside the app knows only what this message
 *  tells it — level and target, the ladder's stage, this week's study, repeated mistakes. */
function aboutMe(l: Learner, skill: string, stage: string | null): string[] {
  const level = l.band !== null ? `about band ${l.band.toFixed(1)}` : "not measured yet";
  const c = l.context;
  return [
    `About me: my ${skill} level is ${level}; my target in ${skill} is band ${l.target.toFixed(1)}.${
      stage ? ` I am at stage ${stage} of a ladder that grows, step by step, from small pieces of the exam to the whole exam at its real time.` : ""
    }`,
    c && (c.studied.length || c.tests.length)
      ? `This week I studied: ${[...c.studied, ...c.tests].join("; ")}. Build on it where it fits.`
      : "",
    c && c.topMistakes.length
      ? `My most repeated mistakes so far: ${c.topMistakes
          .map((m) => `${m.code} (${m.count}×${m.example ? `, e.g. ${m.example}` : ""})`)
          .join("; ")}. Watch for them and tell me if I repeat them.`
      : "",
    c && c.recentMarks.length
      ? `My last marks here: ${c.recentMarks.map((m) => m.toFixed(1)).join(", ")}.`
      : "",
    l.words.length
      ? `Words I am learning (use some in the model answer where they fit naturally): ${l.words.join(", ")}.`
      : "",
  ].filter(Boolean);
}

const ONE_QUESTION =
  "Send ONE question only — just the question itself: no title, no tips, no reminders, no list of questions. Send the next question only when I write \"Next\".";

/** v0.0.20 (owner, 2026-12-21): every tutor message says what the learner does next, and the
 *  chat goes in one order: «Understood» → Ready → one question → the answer → the marking and
 *  the model answer in one message. */
const NEXT_RULE =
  "End EVERY message you send me with one last line that starts with \"➜ Next:\" and says exactly what I should do now. Keep the order below; never skip a step or join two steps.";

function opening(what: string, next: string): string[] {
  return [
    `Step 0 — now: reply with one short message only. Start with "Understood.", say in one sentence that ${what}, and end with the line "➜ Next: ${next}". Then wait.`,
  ];
}

const REPLY_NEXT = "➜ Next: copy this whole reply into the app. Type Next for another question.";

const MISTAKE_LINE = `WRONG: <my exact words> || RIGHT: <the corrected words> || WHY: <a short reason> || CODE: <one of ${ERROR_CODES.join(", ")}>`;

const OPINION_NOTE =
  "Your marks are practice feedback and an opinion only, not an official IELTS score.";

const SHORT_NAME: Record<string, string> = {
  task: "TR", coherence: "CC", lexical: "LR", grammar: "GRA", fluency: "FC", pronunciation: "P",
};

/** The SCORES lines: all criteria for the exam, only the step's for a warm-up (approximate). */
function scoreLines(all: string[], step: { marks: string[] } | null, task1: boolean): string[] {
  const keys = step ? all.filter((k) => step.marks.includes(k)) : all;
  const lines = keys.map((k) => {
    const short = k === "task" && task1 ? "TA" : SHORT_NAME[k];
    return k === "pronunciation"
      ? 'P: <band — only if you really heard my voice; otherwise write "not assessed">'
      : `${short}: <band>`;
  });
  return [
    ...lines,
    "OVERALL: <band>",
    step
      ? "(this is a warm-up, not a whole answer: approximate half bands, only for the criteria above; do not mark what I was not asked to write)"
      : "(half bands only, one per line)",
  ];
}

/** v0.0.21 (owner, 2026-12-21): the model answer is written at the learner's target band —
 *  no higher, no lower — and says so in one line just before FULL ANSWER. */
function bandRule(l: Learner): string {
  const b = l.target.toFixed(1);
  return `Write the model answer at band ${b} exactly — not higher and not lower. Use the vocabulary, grammar and ideas a real band-${b} candidate uses; band ${b} is my target.`;
}

/** v0.0.21 (owner, 2026-12-21): the model answer is always complete and of the asked length,
 *  even when the learner sent one word, an unfinished or an off-topic answer. */
const SHORT_ANSWER_RULE =
  "Even if my answer is only one word, unfinished or off-topic, still mark it as it is, then write a complete model answer to the question at the length below: keep my ideas and examples where I had any, and add what is missing.";

/** Words in a spoken answer of about this many seconds (about 2.5 words a second). */
export function spokenWords(seconds: number): [number, number] {
  return [Math.round((seconds * 2.2) / 5) * 5, Math.round((seconds * 2.8) / 5) * 5];
}

/** v0.0.19: the writing model answer follows the book's paragraph plans, sentence by sentence.
 *  v0.0.21: `length` is the exact length asked (the level-up stage, the warm-up piece or the
 *  exam's minimum). */
function writingModelRules(l: Learner, length: string): string[] {
  const b = l.target.toFixed(1);
  return [
    "## MODEL ANSWER",
    bandRule(l),
    SHORT_ANSWER_RULE,
    `Length: ${length}. Count the words before you send it.`,
    `Rewrite MY answer at band ${b}. Keep my own ideas, examples, opinion and order; add new ideas only to complete a short answer. Go part by part (one or two of my sentences at a time), in this format:`,
    "[1]",
    "ROLE: <the job of this part in the paragraph plan: Background, Question, Opinion, Plan, Idea, Reason, Example, Result, Conclusion — or for Task 1: Paraphrase, Overview, Details, Comparison>",
    "MINE: <my exact words>",
    `BETTER: <the same idea at band ${b}>`,
    `WHY: <what changed and why, in one line ${whyLanguage(l.explain)}>`,
    "(then [2], [3]… until the whole answer is covered)",
    `Then one line exactly like this: TARGET BAND: ${b}`,
    "Then a line that says only FULL ANSWER, followed by the whole better answer, in paragraphs as in the exam.",
  ];
}

/** v0.0.19 (owner, 2026-11-28): the speaking model answer in ROM — Response, Opinion, More. */
function speakingModelRules(l: Learner, tenses: boolean, length: string): string[] {
  const b = l.target.toFixed(1);
  return [
    "## MODEL ANSWER",
    bandRule(l),
    SHORT_ANSWER_RULE,
    `Length: the full answer must take ${length} when spoken — not shorter, not longer.`,
    `Rewrite MY answer at band ${b} using ROM, keeping my own ideas and examples. For each question:`,
    "Q: <the question>",
    "MINE: <what I said>",
    "R: <Response: a direct answer in a full sentence that reframes the question, not just yes or no>",
    "O: <Opinion: my opinion or details, in my own ideas>",
    "M: <More: an example or an experience — mine, if I gave one>",
    `WHY: <what changed and why, in one line ${whyLanguage(l.explain)}>`,
    tenses
      ? "In this long answer use the three tenses — the past, the present and the future — and say in WHY where each one is."
      : "",
    "Just before FULL ANSWER, one line telling me to press Read aloud, listen to the full answer, then say it myself.",
    `Then one line exactly like this: TARGET BAND: ${b}`,
    "Then a line that says only FULL ANSWER, followed by the whole better answer as natural spoken English that I can read aloud.",
  ].filter(Boolean);
}

function tidy(lines: string[]): string {
  return lines.filter((line, i, all) => line !== "" || (all[i - 1] ?? "") !== "").join("\n");
}

/** v0.0.17 (owner, 2026-11-05): one message opens the chat and sets the steps for all of it —
 *  a question, wait, mark it like the exam, then a model answer at my target band, always
 *  under the same headings so the app can split the reply. No API: the learner pastes this
 *  himself and pastes the reply back (D-026). v0.0.19: one question at a time, the ladder's
 *  step, the book's paragraph plans, and what the app knows about him. */
export function writingSessionPrompt(
  task: 1 | 2,
  l: Learner,
  testTitle: string | null,
  step: WritingStep | null = null,
): string {
  const question = testTitle
    ? `Step 1 — the question: when I write Ready, I will send you the question myself, from "${testTitle}"${task === 1 ? ", with a screenshot of the chart, table, map or process" : ""}. Do not send a question.`
    : `Step 1 — the question: when I write Ready, send me a real IELTS Academic Writing Task ${task} question. ${ONE_QUESTION}`;
  return tidy([
    "You are my IELTS Writing examiner and coach for this whole chat. Work step by step and wait for me after each step.",
    ...aboutMe(l, "writing", step?.stage ?? null),
    language(l.explain),
    NEXT_RULE,
    "",
    ...opening(
      `we will practise IELTS Writing Task ${task}${step ? " one piece at a time" : ""}`,
      testTitle ? "type Ready, then paste the question from the app." : "type Ready and I will send your question.",
    ),
    "",
    question,
    !testTitle && task === 1
      ? "Describe the chart, table, map or process fully in text (give the numbers in a table), as I cannot see pictures here."
      : "",
    step ? step.ask : "",
    'End it with "➜ Next: write your answer in the app, then paste it here."',
    "",
    step
      ? `Step 2 — my answer: wait for it. I write it on my computer in about ${step.minutes} minutes and paste it here.`
      : "Step 2 — my answer: wait for it. I write it on my computer with the exam's time limit and paste it here.",
    "",
    `Step 3 — your reply: ONE message in two parts. Mark my answer exactly as an IELTS examiner would, then rewrite it. ${OPINION_NOTE} Use these headings, written exactly like this and in this order:`,
    "## YOUR MARKING",
    "### SCORES",
    ...scoreLines(["task", "coherence", "lexical", "grammar"], step, task === 1),
    task === 2
      ? "TYPE: <the essay type: Opinion, Discussion, Advantages and disadvantages, Problems and solutions, or Two-part question>"
      : "",
    "### MISTAKES",
    `One line per mistake, the most important first, at most 12, exactly like this: ${MISTAKE_LINE}`,
    "If I copied words from the question instead of putting them in my own words, add it as a mistake with the code WR-COPY.",
    ...writingModelRules(
      l,
      step
        ? `${step.words[0]}–${step.words[1]} words, the same piece I was asked to write — not the whole essay`
        : task === 1
          ? "between 150 and 190 words (the exam asks for at least 150)"
          : "between 250 and 290 words (the exam asks for at least 250)",
    ),
    `End the message with: "${REPLY_NEXT}"`,
    "",
    "Step 4 — then wait. When I write Next, start again from Step 1, with the same headings every time.",
  ]);
}

export function speakingSessionPrompt(
  part: 1 | 2 | 3,
  l: Learner,
  testTitle: string | null,
  step: SpeakingStep | null = null,
): string {
  const ask =
    part === 1
      ? "ask me ONE IELTS Speaking Part 1 question about everyday life"
      : part === 2
        ? "give me ONE IELTS Speaking Part 2 cue card (the topic and the 3–4 points to talk about)"
        : "ask me ONE IELTS Speaking Part 3 discussion question";
  const length = step
    ? step.parts.includes(2)
      ? step.stage === "B"
        ? "about one minute (about 130–170 words)"
        : "about two minutes for Part 2 (about 260–330 words) and 40–60 seconds for a Part 3 question (about 90–160 words)"
      : "about 30 seconds (about 65–85 words)"
    : part === 1
      ? "about 20–30 seconds (about 45–85 words)"
      : part === 2
        ? "about 2 minutes (about 260–330 words)"
        : "about 40–60 seconds (about 90–160 words)";
  const tenses = step ? step.tenses : part === 2;
  return tidy([
    "You are my IELTS Speaking examiner and coach for this whole chat. Work step by step and wait for me after each step.",
    ...aboutMe(l, "speaking", step?.stage ?? null),
    language(l.explain),
    NEXT_RULE,
    "",
    ...opening(
      `we will practise IELTS Speaking Part ${part}`,
      testTitle ? "type Ready, then paste the questions from the app." : "type Ready and I will send your question.",
    ),
    "",
    testTitle
      ? `Step 1 — the questions: when I write Ready, I will send you the Part ${part} questions myself, from "${testTitle}", one at a time. Do not send questions.`
      : `Step 1 — the question: when I write Ready, ${step ? step.ask : `${ask}.`} ${ONE_QUESTION}`,
    'End it with "➜ Next: record your answer in the app, then send me the audio file."',
    "I answer with ROM: R — a direct answer in a full sentence that reframes the question; O — my opinion or details; M — an example or an experience.",
    "",
    "Step 2 — my answer: I record it on my computer and send it to you as an audio file. If you cannot hear the file, I will type what I said.",
    "",
    `Step 3 — your reply: ONE message in two parts. Mark my answer exactly as an IELTS examiner would, then rewrite it. ${OPINION_NOTE} Use these headings, written exactly like this and in this order:`,
    "## YOUR MARKING",
    "### MY ANSWER",
    "Exactly what I said, word for word, without correcting it. If you could not hear the audio file, say so in one line and wait for me to type my answer.",
    "### SCORES",
    ...scoreLines(["fluency", "lexical", "grammar", "pronunciation"], step, false),
    "ROM: R=<yes or no> O=<yes or no> M=<yes or no> (one line for each answer: which parts of ROM it had)",
    "### MISTAKES",
    `One line per mistake, the most important first, at most 12, exactly like this: ${MISTAKE_LINE}`,
    "If an answer was too short or missed a part of ROM, add it as a mistake with the code SP-SHORT.",
    ...speakingModelRules(l, tenses, length),
    `End the message with: "${REPLY_NEXT}"`,
    "",
    "Step 4 — then wait. When I write Next, ask the next question (one only), with the same headings every time.",
  ]);
}

/* ---------- v0.0.20 (D-051): level-up — language at your level, not the exam ---------- */

const GENRE_ASK: Record<WriteGenre, string> = {
  opinion: "asks for my opinion on an everyday topic, with one reason and one example",
  describe: "asks me to describe a place, a person or a thing I know",
  compare: "asks me to compare two everyday things (for example two ways of doing something)",
  story: "asks me to tell a short story about something that happened to me",
};

const GENRE_NAME: Record<WriteGenre, string> = {
  opinion: "opinion", describe: "description", compare: "comparison", story: "short story",
};

const TOPIC_ASK: Record<SpeakTopic, string> = {
  you: "me and my everyday life",
  place: "a place I know (my home, my town, a place I like)",
  person: "a person I know",
  work: "my work or my studies",
  travel: "travel and trips",
  memory: "a memory from my past",
  hobbies: "my hobbies and free time",
  food: "food and eating",
};

/** Level-up writing: one paragraph at my level, no time limit, practice marks only. */
export function languageWritingPrompt(genre: WriteGenre, words: [number, number], l: Learner): string {
  const [a, b] = words;
  return tidy([
    "You are my English writing teacher for this whole chat. This is language practice at my level, not the IELTS exam yet. Work step by step and wait for me after each step.",
    ...aboutMe(l, "writing", null),
    language(l.explain),
    NEXT_RULE,
    "",
    ...opening(
      `today I will write one ${GENRE_NAME[genre]} paragraph (${a}–${b} words) and that there is no time limit`,
      "type Ready and I will send your question.",
    ),
    "",
    `Step 1 — the question: when I write Ready, send me ONE simple, general question that ${GENRE_ASK[genre]} — something anyone can answer from their own life, at my level. ${ONE_QUESTION}`,
    'End it with "➜ Next: write your paragraph in the app, then paste it here."',
    "",
    `Step 2 — my paragraph: wait for it. I write it on my computer (${a}–${b} words, no time limit) and paste it here.`,
    "",
    "Step 3 — your reply: ONE message in two parts, under these headings, written exactly like this and in this order:",
    "## YOUR MARKING",
    "### SCORES",
    "LR: <band>",
    "GRA: <band>",
    "OVERALL: <band>",
    "(practice only: approximate half bands for my vocabulary and grammar, not an IELTS score)",
    "### MISTAKES",
    `One line per mistake, the most important first, at most 10, exactly like this: ${MISTAKE_LINE}`,
    ...writingModelRules(l, `one paragraph of ${a}–${b} words — not fewer than ${a}, not more than ${b}`),
    `End the message with: "${REPLY_NEXT}"`,
    "",
    "Step 4 — then wait. When I write Next, send another question of the same kind (one only), with the same headings every time.",
  ]);
}

/** Level-up speaking: one question about my life, a short answer, practice marks only. */
export function languageSpeakingPrompt(topic: SpeakTopic, seconds: number, l: Learner): string {
  return tidy([
    "You are my English speaking teacher for this whole chat. This is language practice at my level, not the IELTS exam yet. Work step by step and wait for me after each step.",
    ...aboutMe(l, "speaking", null),
    language(l.explain),
    NEXT_RULE,
    "",
    ...opening(
      `today I will answer one question about ${TOPIC_ASK[topic]} for about ${seconds} seconds, with no exam timing`,
      "type Ready and I will send your question.",
    ),
    "",
    `Step 1 — the question: when I write Ready, ask me ONE simple question about ${TOPIC_ASK[topic]}, at my level. ${ONE_QUESTION}`,
    'End it with "➜ Next: record your answer in the app, then send me the audio file."',
    "I answer with ROM: R — a direct answer in a full sentence that reframes the question; O — my opinion or details; M — an example or an experience.",
    "",
    "Step 2 — my answer: I record it on my computer and send it to you as an audio file. If you cannot hear the file, I will type what I said.",
    "",
    "Step 3 — your reply: ONE message in two parts, under these headings, written exactly like this and in this order:",
    "## YOUR MARKING",
    "### MY ANSWER",
    "Exactly what I said, word for word, without correcting it. If you could not hear the audio file, say so in one line and wait for me to type my answer.",
    "### SCORES",
    "FC: <band>",
    "LR: <band>",
    "GRA: <band>",
    'P: <band — only if you really heard my voice; otherwise write "not assessed">',
    "OVERALL: <band>",
    "(practice only: approximate half bands, not an IELTS score)",
    "### MISTAKES",
    `One line per mistake, the most important first, at most 10, exactly like this: ${MISTAKE_LINE}`,
    ...speakingModelRules(
      l,
      false,
      `about ${seconds} seconds (about ${spokenWords(seconds)[0]}–${spokenWords(seconds)[1]} words)`,
    ),
    `End the message with: "${REPLY_NEXT}"`,
    "",
    "Step 4 — then wait. When I write Next, ask another question about the same topic (one only), with the same headings every time.",
  ]);
}

/** Step 2 in writing: the answer, with the question when it comes from a named test. */
export function writingAnswerMessage(
  answer: string,
  words: number,
  minutes: number,
  named: { title: string; question: string; task: number } | null,
): string {
  const head = named
    ? [
        `The question (from "${named.title}"):`,
        named.question.trim() || "(I did not paste the question.)",
        named.task === 1 ? "I attached a screenshot of the chart, table, map or process." : "",
        "",
      ]
    : [];
  return [
    ...head,
    `My answer (${words} words, written in about ${minutes} minute${minutes === 1 ? "" : "s"}):`,
    "<<<",
    answer.trim(),
    ">>>",
    "Please mark it as agreed, under the same headings.",
  ]
    .filter((line, i) => line !== "" || i === head.length - 1)
    .join("\n");
}

/** Step 2 in speaking: the recording goes as a file the learner attaches himself. */
export function speakingAnswerMessage(
  seconds: number,
  named: { title: string; question: string; part: number } | null,
): string {
  const head = named
    ? [
        `The Part ${named.part} questions (from "${named.title}"):`,
        named.question.trim() || "(I did not paste the questions.)",
        "",
      ]
    : [];
  return [
    ...head,
    `My answer is in the audio file I attached (about ${Math.max(1, Math.round(seconds))} seconds).`,
    "Please write it down under MY ANSWER and mark it as agreed, under the same headings.",
  ].join("\n");
}

/** "rtl" when the text has Arabic letters (a note like "people جمع لوحدها"), else "ltr". */
export function textDir(text: string): "rtl" | "ltr" {
  return /[\u0600-\u06FF]/.test(text) ? "rtl" : "ltr";
}

/* ---------- reading the reply back ---------- */

export type ReplySection = "my_answer" | "scores" | "mistakes" | "model_answer";

const HEADINGS: Record<string, ReplySection> = {
  "MY ANSWER": "my_answer",
  SCORES: "scores",
  SCORE: "scores",
  MISTAKES: "mistakes",
  "MODEL ANSWER": "model_answer",
};

/** v0.0.17: the reply's parts under the agreed headings ("### SCORES", "**SCORES**",
 *  "SCORES:"…). A heading met again starts its part again (the last one counts). */
export function splitTutorReply(reply: string): Partial<Record<ReplySection, string>> {
  const parts: Partial<Record<ReplySection, string[]>> = {};
  let current: ReplySection | null = null;
  for (const raw of reply.split(/\r?\n/)) {
    // v0.0.20: the "➜ Next:" line says what to do; it is not part of the reply
    if (/^\s*(?:[*_>]+\s*)?(?:➜|→|->|=>)?\s*\**\s*next\s*\**\s*:/i.test(raw)) continue;
    const bare = raw
      .replace(/[#*_`:]/g, "")
      .replace(/\s+/g, " ")
      .trim()
      .replace(/^\d+[.)]\s*/, "")
      .toUpperCase();
    // "MODEL ANSWER (band 7.0)" or "SCORES — opinion only" count too
    const m = /^(MY ANSWER|SCORES?|MISTAKES|MODEL ANSWER)(?:\s*[(\-—–].{0,40})?$/.exec(bare);
    const heading = m ? HEADINGS[m[1]] : undefined;
    if (/^YOUR MARKING(?:\s*[(\-—–].{0,40})?$/.test(bare)) continue; // the first part's frame
    if (heading) {
      current = heading;
      parts[heading] = [];
      continue;
    }
    if (current) parts[current]!.push(raw);
  }
  const out: Partial<Record<ReplySection, string>> = {};
  for (const [key, lines] of Object.entries(parts) as [ReplySection, string[]][]) {
    const text = lines.join("\n").trim();
    if (text) out[key] = text;
  }
  return out;
}

export interface ModelPart {
  mine: string;
  better: string;
  why: string;
  role?: string; // v0.0.19: writing — the sentence's job in the paragraph plan
  q?: string; // v0.0.19: speaking — the question
  r?: string; // ROM: Response, Opinion, More
  o?: string;
  m?: string;
}

/** The model answer part by part (ROLE / MINE / BETTER / WHY, or Q / MINE / R / O / M / WHY in
 *  speaking) and the full answer after it. */
export function readModelAnswer(text: string): { parts: ModelPart[]; full: string; band: number | null } {
  const parts: ModelPart[] = [];
  const fullLines: string[] = [];
  let band: number | null = null;
  type Field = "mine" | "better" | "why" | "role" | "q" | "r" | "o" | "m";
  let field: Field | "full" | null = null;
  let fresh = true; // the next labelled line starts a new part
  const current = () => {
    if (fresh || parts.length === 0) {
      parts.push({ mine: "", better: "", why: "" });
      fresh = false;
    }
    return parts[parts.length - 1];
  };
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.replace(/\*\*|__|`/g, "").trim();
    if (field === "full") {
      fullLines.push(raw.replace(/\*\*|__/g, "").trimEnd());
      continue;
    }
    // v0.0.21: "TARGET BAND: 7.0" — the band the model answer is written at
    const bandLine = /^(?:[-*•]\s*)?(?:TARGET\s+)?BAND\s*:\s*(\d(?:\.\d)?)\b/i.exec(line);
    if (bandLine) {
      const v = Number(bandLine[1]);
      if (v >= 0 && v <= 9) band = v;
      continue;
    }
    const full = /^#*\s*FULL ANSWER\s*:?\s*(.*)$/i.exec(line);
    if (full) {
      field = "full";
      if (full[1]) fullLines.push(full[1]);
      continue;
    }
    if (/^\[\d+\]$/.test(line)) {
      fresh = true;
      continue;
    }
    const m = /^(?:[-*•]\s*)?(MINE|BETTER|WHY|ROLE|Q|R|O|M)\s*:\s*(.*)$/i.exec(line);
    if (m) {
      const key = m[1].toLowerCase() as Field;
      const last = parts[parts.length - 1];
      // a new part: an explicit [n], a ROLE or Q line, or a MINE after a finished one
      if (key === "role" || key === "q" || (key === "mine" && last && last.mine)) fresh = true;
      if (key === "mine" && last && !last.mine && (last.role || last.q) && !fresh) fresh = false;
      const part = current();
      part[key] = m[2].trim();
      field = key;
      continue;
    }
    if (!line || /^\(then \[2\]/i.test(line)) continue;
    if (/read aloud/i.test(line)) continue; // the reminder to listen, not part of the answer
    if (field && parts.length) {
      const last = parts[parts.length - 1];
      last[field] = `${last[field] ?? ""} ${line}`.trim();
    }
  }
  for (const p of parts) {
    if (!p.better && (p.r || p.o || p.m)) p.better = [p.r, p.o, p.m].filter(Boolean).join(" ");
  }
  return {
    parts: parts.filter((p) => p.mine || p.better),
    full: fullLines.join("\n").trim(),
    band,
  };
}

/** v0.0.19: the essay type (TYPE:) and which parts of ROM each spoken answer had. */
export function readTutorExtras(scores: string): {
  type: string | null;
  rom: { r: boolean; o: boolean; m: boolean }[];
} {
  const type = /(?:^|\n)\s*[*_]*TYPE[*_]*\s*:\s*([^\n]+)/i.exec(scores)?.[1]?.trim() ?? null;
  const rom: { r: boolean; o: boolean; m: boolean }[] = [];
  const yes = (v: string | undefined) => !!v && /^(yes|y|✓|✔|true)/i.test(v.trim());
  for (const line of scores.split(/\r?\n/)) {
    if (!/\bROM\b/i.test(line)) continue;
    const get = (k: string) => new RegExp(`\\b${k}\\s*[=:]\\s*([^\\s,;]+)`, "i").exec(line)?.[1];
    const r = get("R"), o = get("O"), m = get("M");
    if (r || o || m) rom.push({ r: yes(r), o: yes(o), m: yes(m) });
  }
  return { type, rom };
}

/** Copies a message for the chat that is already open (no new tab). */
export async function copyOnly(text: string): Promise<boolean> {
  try {
    const bridge = window.ipBridge;
    if (bridge?.copyText && (await bridge.copyText(text))) return true;
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}


/** What the app can read back from the tutor's reply: the overall opinion and the
 *  mistakes in the agreed format. Anything else stays as text. */
export function readTutorReply(reply: string): {
  overall: number | null;
  mistakes: MistakeInput[];
} {
  const plain = reply.replace(/\*\*|__|`/g, "");
  const m = /OVERALL\D{0,12}(\d(?:\.5)?)/i.exec(plain);
  let overall: number | null = m ? Number(m[1]) : null;
  if (overall !== null && (overall < 0 || overall > 9)) overall = null;
  const mistakes: MistakeInput[] = [];
  for (const raw of plain.split(/\r?\n/)) {
    const line = raw.replace(/^\s*(?:[-*•]|\d+[.)])\s*/, "");
    const wrong = /WRONG\s*:\s*(.*?)\s*(?:\|\||$)/i.exec(line);
    const right = /RIGHT\s*:\s*(.*?)\s*(?:\|\||$)/i.exec(line);
    if (!wrong || !right || !wrong[1] || !right[1]) continue;
    // the format line itself, if the tutor repeats it
    if (/^<.*>$/.test(wrong[1].trim()) || /^<.*>$/.test(right[1].trim())) continue;
    const why = /WHY\s*:\s*(.*?)\s*(?:\|\||$)/i.exec(line)?.[1] ?? "";
    const codeRaw = (/CODE\s*:\s*([A-Z]{2}-[A-Z]{2,8})/i.exec(line)?.[1] ?? "").toUpperCase();
    mistakes.push({
      wrong: wrong[1].replace(/^["“]|["”]$/g, "").slice(0, 300),
      right: right[1].replace(/^["“]|["”]$/g, "").slice(0, 500),
      why: why.slice(0, 500),
      code: /^[A-Z]{2}-[A-Z]{2,8}$/.test(codeRaw) ? codeRaw : "",
    });
    if (mistakes.length >= 50) break;
  }
  return { overall, mistakes };
}

/** The marks per criterion in a pasted reply ("TR: 6.0", "CC 5.5"…), to fill the boxes. */
export function readTutorScores(reply: string): Record<string, number> {
  const plain = reply.replace(/\*\*|__|`/g, "");
  const out: Record<string, number> = {};
  const map: [RegExp, string][] = [
    [/\b(?:TR|TA)\b\s*[:=]?\s*(\d(?:\.5)?)/i, "task"],
    [/\bCC\b\s*[:=]?\s*(\d(?:\.5)?)/i, "coherence"],
    [/\bLR\b\s*[:=]?\s*(\d(?:\.5)?)/i, "lexical"],
    [/\bGRA\b\s*[:=]?\s*(\d(?:\.5)?)/i, "grammar"],
    [/\bFC\b\s*[:=]?\s*(\d(?:\.5)?)/i, "fluency"],
    [/(?:^|\n)\s*(?:P|PR|Pronunciation)\s*[:=]\s*(\d(?:\.5)?)/i, "pronunciation"],
  ];
  for (const [re, key] of map) {
    const m = re.exec(plain);
    if (m) {
      const v = Number(m[1]);
      if (v >= 0 && v <= 9) out[key] = v;
    }
  }
  return out;
}
