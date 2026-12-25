# Phase 3 eval report

Model: `openai/gpt-oss-120b` for every question; no fallback model answered. Per-question tables: [dev.md](dev.md), [heldout.md](heldout.md).

## Results

| | DEV before | DEV after | HELD-OUT `train.csv` | HELD-OUT Penguins | HELD-OUT total |
|---|---|---|---|---|---|
| **Accuracy** | **39/40 (98%)** | **40/40 (100%)** | **9/10 (90%)** | **8/8 (100%)** | **17/18 (94%)** |
| English | 27/28 | 28/28 | 6/7 | 6/6 | 12/13 |
| Hindi | 8/8 | 8/8 | 2/2 | 1/1 | 3/3 |
| Bengali | 4/4 | 4/4 | 1/1 | 1/1 | 2/2 |
| Average tries (questions with code) | 1.03 | 1.03 | 1.38 | 1.14 | 1.27 |
| Tokens per question | 3,035 | 3,140 | 3,324 | 2,274 | 2,858 |
| Seconds per question, without rate-limit waits | 1.9 | 2.2 | 2.0 | 1.1 | 1.6 |

## Order of work
1. All 58 questions and pandas references were committed (`06f5a5b`) before any run or prompt change.
2. Contact masking, label check and wording rule (`81ab9c5`), then DEV "before".
3. One change to the answer prompt, from DEV failures only (`3fb5892`), then DEV "after".
4. HELD-OUT, once, on the same code as DEV "after".
5. **After the HELD-OUT run:** the wording fix below. The scores above were measured without it.

## Failures by type

| Type | DEV before | DEV after | HELD-OUT |
|---|---|---|---|
| answer text | 1 (D21) | 0 | 0 |
| code failed | 0 | 0 | 1 (T02) |
| wrong filter, date logic, grouping, count, ratio, ranking | 0 | 0 | 0 |
| language, lock rejection, wrong or missed refusal | 0 | 0 | 0 |

- **D21, second-highest state:** the code was right (New York, 310,876.27), but the text said "There is no second-highest state". The answer prompt now says that a one-row result is the answer, already selected.
- **T02, best month of 2018:** caused by DataMate's sandbox, not by the model. `.strftime()` on a single date makes Python import `time` internally, and our import guard blocks it. The model's code was valid, and the same call failed on all three tries. **Fixed after the run** (start of Phase 4): Python's own import of `time` is allowed, `import time` in the generated code stays blocked, both with security tests. The three saved attempts now run and give the right month. The official HELD-OUT score stays 17/18.

## Self-correction
Three questions needed a second try and then passed: D24 (typo in a variable name), T05 (misspelled column) and P05 (indentation). T02 used all three tries.

## Wording fix (code only, after HELD-OUT)
The new answer prompt solved D21 but made two correct answers read badly. The grader checks facts, not style, so both had passed.

| | Before the fix | After the fix |
|---|---|---|
| D09 | Sales grew in Central by a fall of 0.22%, in East by 17.93%, ... | Sales fell in Central by 0.22%, grew in East by 17.93%, ... |
| D14 | The total profit ... fell to -125,006.78. | The total profit ... came to a loss of 125,006.78. |

- "fell to" stays when the question or the result compares periods. Margins, correlations and differences keep their minus sign.
- The code compares the digits before and after and drops the rewording if they differ.
- DEV was replayed from cached model replies, without an API client: results, tokens, digits and all 40 grades are identical. Four texts changed (D07, D09, D14, D31).
- HELD-OUT was not run again. The fix was applied to its 18 saved answers: no text changes.

## How far to trust this
- **Small sets:** one question is 2.5 points on DEV and 5.6 on HELD-OUT. For 17/18 the 95% interval (Wilson) is about 74% to 99%.
- **DEV is too easy** to measure improvement: 39 to 40 is one question.
- **"After" tests only the answer step again.** The code prompt did not change, so its cached replies were reused. Reused replies count with their original tokens and seconds.
- **The grader was corrected after the first DEV run**, before HELD-OUT. Reading all answers showed one false pass (D21) and one false fail (D11, "2015Q1" was not accepted). Both runs are graded with the corrected version; the first score was also 39/40.
- **HELD-OUT is not fully independent:** `train.csv` is the same shop with other dates, and the model has probably seen Penguins before. I also wrote all the questions and saw the held-out references while building the agent.
- One run per version. The model is not fully deterministic.
