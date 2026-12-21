# Fixes after 0.0.20 — the owner's list while testing (2026-12-21)

Collected one by one while the owner tests 0.0.20. Nothing here is built until he says «ابدأ».
Each fix gets its image first (owner's working method).

| # | What the owner saw | The fix | Image | Status |
|---|---|---|---|---|
| 1 | The setup asked for the target, hours and exam date before the level, so it could not say whether the plan fits | Setup order: welcome → «اعرف امتحانك» → placement (Dalilk's two tests) → target → time and exam date, which says at once "the plan fits / it does not" and the **minimum daily time** (the larger of: level-up to target − 0.5 before the last 5 weeks, and all the hours before the exam; rounded up to half an hour), with three ways out when it does not fit (more time, a later exam, a lower target) or "go on anyway" → result and decision | fix-a, fix-b, fix-c | Image approved, waiting for «ابدأ» |
| 2 | A Dalilk test opened small, inside the placement page, with «عايز نتيجة أدق؟» and «بصراحة» still on the left | The test opens on its own screen at full width; only a narrow column on the right with the result (level, approximate score, "save — next test"). Same in setup, the placement page and the checkpoint | fix-d | Image approved, waiting for «ابدأ» |
| 3 | The result page said "about 9 weeks" of level-up for 5.5 → 7.0 | Level-up time to the gate (target − 0.5), not the whole target: about 6 weeks with the same numbers | — | Waiting for «ابدأ» |
| 4 | The daily-phrases video task: the right side shows the video, the left asks "record a minute" — two tasks at once | The phrase video opens at once on the left like any video lesson, no recording first. Check every task of both phases so the left and right always match | — | Waiting for «ابدأ» |
| 5 | The words task showed all 350 words; not clear whether to finish them in one sitting | The task says it plainly: reviews first, then **15 new words a day**, about 24 study days for the 350; counters (new today, reviews today, done of 350, day n of ~24). When the app cannot read Dalilk's page into cards (the yellow message), it says exactly which words today ("from 46 to 60 only, tomorrow from 61") on Dalilk's own page. To bring the real cards back the app's reader must follow Dalilk's new page (it is now flip cards, the reader expects a table): **waiting for a saved copy of the page from the owner** (dalilk.com cannot be opened from Claude's side) | fix-e | Image shown, waiting for «ابدأ» and the page copy |
| 6 | "Copy the starter message" opens the computer's default browser by itself, which breaks things | Choose where the tutor opens: Google Chrome, or ask every time which browser; plus "copy only" without opening anything | needs an image | Waiting for the image |
| 7 | Level-up writing asked for 80–100 words on the first day; far too much for a beginner | Writing in level-up starts at **30 words at most** and grows step by step. Proposed ladder (every two weeks of level-up): 20–30 → 40–50 → 60–80 → 80–100 → 120–150 words; speaking the same way, 15 → 30 → 45 → 60 seconds | — | Proposal sent, waiting for the owner's OK |

## To check on the owner's computer
- BBC 6 Minute English: does the audio play? (could not be tried from Claude's side: the network there is closed)
