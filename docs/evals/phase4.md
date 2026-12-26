# Phase 4 eval report

Model: `openai/gpt-oss-120b` for every question; no fallback model answered. Per-question table: [phase4-dev.md](phase4-dev.md). HELD-OUT was not run again and v2 has not been run.

## DEV results

| | Before the filter fix | After the filter fix |
|---|---|---|
| **All questions** | **54/56 (96%)** | **56/56 (100%)** |
| Single questions | 40/40 | 40/40 |
| Follow-up turns | 14/16 | 16/16 |
| Conversations with every turn right | 4/6 | 6/6 |

**The honest score of the Phase 4 agent on follow-ups it had not been fixed for is 14/16.** The 16/16 is measured on the same questions the fix was made for. The first fair test of the fix is HELD-OUT v2 in Phase 6.

## The two failures
In both, the model forgot the year of the question before and used all years, although the prompt says to keep every filter.

| | Conversation | Before | After (correct) |
|---|---|---|---|
| F04.3, Hindi | Region with the highest sales in 2017, "and in 2016?", "now only for Technology" | East, 264,973.98 (all years) | East, 72,497.44 (2016) |
| F05.2, Bengali | Total sales in 2017, "only for the Consumer segment" | 1,161,401.35 (all years) | 331,904.70 (2017) |

**The user was not warned.** In F04.3 the chat showed no "understood as" line, because the model gave the question back unchanged. In F05.2 the line was there ("total sales only for the Consumer segment?", in Bengali) but did not say that the year was gone.

## The fix, in code
- Code now reads the filters of the previous and the new program and puts a missing one back as a visible line, `df = df[...]`. It works for any column, for years, months and date ranges, and for "top N".
- A new value replaces the old one. A filter is dropped if the user removes it, groups by that column or starts a new topic, and the answer then says so.
- The chat now also shows "filters used: Order Date: 2016; Category: Technology", read from the code that ran.
- The follow-up prompt did not change. In this run the model made the same two mistakes again (saved replies) and the code repaired both.
- Tests: carry forward, replace and remove in English, Hindi and Bengali, and both failures with the real sandbox (`backend/tests/test_carry.py`).

**F03.2** ("Now by profit instead" after a top 3) had passed because the table was right, but the sentence named only Copiers. The "top 3" is now carried over too, and the sentence names Copiers, Phones and Accessories. Single questions are not affected.

## How the second run was made
- Replies are cached by exact prompt. The 40 single questions have the same prompts as before, so their answers are identical. The run needed 3 new requests: the answers of F03.2, F04.3 and F05.2.
- So this run shows that the fix repairs the two failures and breaks nothing on DEV. It is not a second independent measurement of the model.

## Charts
Checked by the project owner on the two example charts:
- Months are in calendar order.
- Hindi text in the chart shows correctly.
- The bar values match the real Superstore totals.

There is no automatic score for charts. Code checks each proposal against the result table, with its own tests.

## Note on HELD-OUT (Phase 3)
The official score stays **17/18**. The one failure (T02) was caused by our sandbox: `.strftime()` makes Python import `time` internally, and our guard blocked it. This was fixed after that run: Python's own import is allowed, `import time` in the generated code stays blocked, and both have security tests. The saved code of T02 now gives the right month, but the score was not changed.

## How far to trust this
- **DEV is small and was used for development.** One question is 1.8 points. For 16 of 16 turns the 95% interval (Wilson) still starts at about 81%.
- **New v2 conversations** (5 conversations, 15 turns) were committed (`2905190`) before the filter code was written. But the same author wrote them and the fix on the same day, so they are not fully independent. The agent has not been run on them.
- **Known limits of the fix:** follow-up and removal wording are word lists in three languages, so unusual phrasing can be missed. The "filters used" line is there so that the user can see it.
