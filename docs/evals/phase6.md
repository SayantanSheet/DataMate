# Phase 6: held-out v2, run once

Model `openai/gpt-oss-120b` for every question, no fallback. Code: commit `c5e6f05`. Per-question table: [heldout-v2.md](heldout-v2.md).

## Official result

| | v2 |
|---|---|
| Single questions | **19/20** |
| Follow-up conversations, every turn right | **4/5** (12 of 15 turns) |

The run used 76 new Groq requests and was not interrupted. Prompts, code and grader were not changed after the results were seen.

The data is fictional: a bike-hire company with rows exported twice and town names typed in different ways. The 20 questions were written before the Phase 4 prompts. The 5 conversations were written before the filter fix.

## The failures, checked by hand

**W03, all three turns: a real mistake.** "Which town had the highest total fees in 2024?" (Hindi), then only E-bikes, then all years. The town column has "Oakhaven", "oakhaven" and "OAKHAVEN". The model grouped by the raw text, so only one spelling was counted.

| | Answer | Right value (repeated rows counted / removed) |
|---|---|---|
| W03.1 | Oakhaven, 21,130.47 | Oakhaven, 23,344.69 / 22,361.52 |
| W03.2 | Oakhaven, 10,702.06 | Oakhaven, 11,615.74 / 11,003.71 |
| W03.3 | Oakhaven, 22,215.08 | Oakhaven, 23,917.33 / 22,987.39 |

The town is right, the total is too low, and the answer gives no warning. The number lock can't see this: the number did come from code. The filters were carried over correctly.

**V14: counted as a failure, but the reference is too strict.** "How much of our fee income comes from the ten members who pay the most, in percent?" DataMate said 31.07%. That is right for the file as it is. The reference accepts only the values without the repeated rows (31.26%, or 37.59% of member fees). The question doesn't mention repeated rows, and in such cases the other questions accept both readings. This is a mistake in the reference. **The official score stays 19/20.**

## The passes, checked too
All 31 passed answers were read. Numbers that the grader does not compare (V09, V11, V13, V15) were computed again with separate pandas code and are right. Two things a user should know:
- Unless the question mentions repeated rows, DataMate counts them and does not say so. The profile shows how many there are.
- "Filters used" is incomplete for some date ranges. In W04 the code filtered January to March 2025 correctly, but the line showed only "2025", and in the last turn "none".

## DEV before this run
56/56 (40/40 single questions, 16/16 follow-up turns), replayed on the same code with 0 new requests: [phase6-dev.md](phase6-dev.md). The changes since Phase 4 work after the model's reply, so the saved replies still fit.

## How far to trust this
- **Small sets.** The 95% interval (Wilson) is about 76% to 99% for 19/20, and 38% to 96% for 4/5.
- **Not independent.** The questions were drafted with the AI coding assistant that also helped to build DataMate. The conversations were written on the same day as the filter fix.
- One run, one model. The model is not fully deterministic.

## After v2 (not part of the score)
The official result above stays **19/20 and 4/5**. Two things were fixed later:
- **Spellings.** The profile finds names that differ only by case or spaces. Code combines them on the copy in the sandbox, and a note under the answer says so. Exact copies of rows are still counted, now with a note.
- **"Filters used".** Date ranges are read from more kinds of code, also when rows are only counted (W04).

W03 was asked once more after the fix, with 6 Groq requests: Oakhaven with 23,344.69, 11,615.74 and 23,917.33. All three turns are right (repeated rows counted). This shows that the fix works on a known question. It says nothing about new ones; that would need a new question set.

DEV after the fix: 56/56 with 0 new requests, because files without these problems get exactly the same prompts: [after-v2-dev.md](after-v2-dev.md).
