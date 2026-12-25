# HELD-OUT eval

| | final |
|---|---|
| **Accuracy** | **17/18 (94%)** |
| English | 12/13 (92%) |
| Hindi | 3/3 (100%) |
| Bengali | 2/2 (100%) |
| train | 9/10 (90%) |
| penguins | 8/8 (100%) |
| Average tries (questions with code) | 1.27 |
| Answers rewritten after a check | 0 |
| Average tokens per question | 2,858 |
| Average time per question, without rate-limit waits | 1.6 s |
| Model | openai/gpt-oss-120b |
| Answered by a fallback model | 0 |

## Failures: final

**code failed** (1)
- T02 "Which month of 2018 had the highest sales?": error: line 20: ImportError: import of 'time' is not allowed


## All questions: final

| id | question | result | tries | tokens | time | model |
|---|---|---|---|---|---|---|
| T01 | What were the total sales in 2018? | pass | 1 | 2,571 | 2.3 s | gpt-oss-120b |
| T02 | Which month of 2018 had the highest sales? | FAIL: code failed | 3 | 7,455 | 5.0 s | gpt-oss-120b |
| T03 | Which category made the most profit in 2018? | pass | 0 | 1,873 | 0.8 s | gpt-oss-120b |
| T04 | Who are the top 5 customers by total sales? Start with the biggest. | pass | 1 | 2,765 | 1.7 s | gpt-oss-120b |
| T05 | How much did the sales of each category grow from 2017 to 2018, in percent? | pass | 2 | 5,322 | 2.8 s | gpt-oss-120b |
| T06 | How many orders were shipped more than 5 days after the order date? | pass | 1 | 2,644 | 1.5 s | gpt-oss-120b |
| T07 | Which sub-category had the highest sales in the last quarter of the data? | pass | 1 | 3,117 | 2.2 s | gpt-oss-120b |
| T08 | पिछले छह महीनों में किस शहर में सबसे ज़्यादा बिक्री हुई? | pass | 1 | 2,989 | 1.8 s | gpt-oss-120b |
| T09 | 2018 में कुल कितनी यूनिट (quantity) बिकीं? | pass | 0 | 1,947 | 0.4 s | gpt-oss-120b |
| T10 | ২০১৮ সালে কতজন আলাদা গ্রাহক অর্ডার করেছেন? | pass | 1 | 2,559 | 1.4 s | gpt-oss-120b |
| P01 | Which species is the heaviest on average, and what is its average weight? | pass | 1 | 2,135 | 1.2 s | gpt-oss-120b |
| P02 | How many penguins were recorded on each island? | pass | 1 | 2,033 | 0.8 s | gpt-oss-120b |
| P03 | What is the correlation between flipper length and body mass? | pass | 1 | 2,008 | 1.1 s | gpt-oss-120b |
| P04 | For how many penguins is the sex not recorded? | pass | 1 | 2,079 | 1.0 s | gpt-oss-120b |
| P05 | On average, how many grams heavier are male Gentoo penguins than female ones? | pass | 2 | 4,131 | 2.1 s | gpt-oss-120b |
| P06 | What was the average bill length of Adelie penguins in 2009? | pass | 1 | 2,101 | 1.0 s | gpt-oss-120b |
| P07 | किस species के flipper औसतन सबसे लंबे हैं, और कितने? | pass | 1 | 2,278 | 1.2 s | gpt-oss-120b |
| P08 | সবচেয়ে বেশি বয়সী পেঙ্গুইনের বয়স কত? | pass | 0 | 1,430 | 0.8 s | gpt-oss-120b |
