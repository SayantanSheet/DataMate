# DEV eval

| | before | after |
|---|---|---|
| **Accuracy** | **39/40 (98%)** | **40/40 (100%)** |
| English | 27/28 (96%) | 28/28 (100%) |
| Hindi | 8/8 (100%) | 8/8 (100%) |
| Bengali | 4/4 (100%) | 4/4 (100%) |
| Average tries (questions with code) | 1.03 | 1.03 |
| Answers rewritten after a check | 1 | 0 |
| Average tokens per question | 3,035 | 3,140 |
| Average time per question, without rate-limit waits | 1.9 s | 2.2 s |
| Model | openai/gpt-oss-120b | openai/gpt-oss-120b |
| Answered by a fallback model | 0 | 0 |

Fixed: D21. Newly broken: none.

## Failures: before

**answer text** (1)
- D21 "Which state has the second-highest sales, and how much is it?": the text denies that there is an answer: 'There is no' (the result was right)


## Failures: after

No failures.

## All questions: after

| id | question | result | tries | tokens | time | model |
|---|---|---|---|---|---|---|
| D01 | What are our total sales? | pass | 1 | 2,590 | 2.3 s | gpt-oss-120b |
| D02 | How many different orders do we have? | pass | 1 | 2,608 | 1.7 s | gpt-oss-120b |
| D03 | How many customers ordered something in 2016? | pass | 1 | 2,656 | 1.6 s | gpt-oss-120b |
| D04 | Which category made the most profit in 2017? | pass | 1 | 2,923 | 1.7 s | gpt-oss-120b |
| D05 | If you add up only the order lines that lost money, how big is the total loss? | pass | 1 | 2,795 | 2.0 s | gpt-oss-120b |
| D06 | Which 5 states had the highest sales? List them from highest to lowest. | pass | 1 | 3,914 | 1.7 s | gpt-oss-120b |
| D07 | Which sub-categories lost money overall? | pass | 1 | 2,783 | 1.8 s | gpt-oss-120b |
| D08 | What is the profit margin of each category? | pass | 1 | 2,758 | 1.8 s | gpt-oss-120b |
| D09 | How much did sales grow in each region from 2016 to 2017, and which region grew fastest? | pass | 1 | 3,442 | 3.0 s | gpt-oss-120b |
| D10 | Which month of 2017 had the highest sales? | pass | 1 | 2,926 | 2.0 s | gpt-oss-120b |
| D11 | Which quarter of 2015 had the lowest sales? | pass | 1 | 3,948 | 2.4 s | gpt-oss-120b |
| D12 | For each ship mode, what is the average number of days from order to shipping? Average over all order lines. | pass | 1 | 2,776 | 1.5 s | gpt-oss-120b |
| D13 | What percentage of order lines were sold with a discount? | pass | 1 | 2,792 | 2.1 s | gpt-oss-120b |
| D14 | What is the total profit on order lines with a discount above 30%? | pass | 1 | 2,584 | 1.6 s | gpt-oss-120b |
| D15 | Which customer spent the most with us in total? | pass | 1 | 4,049 | 2.0 s | gpt-oss-120b |
| D16 | How many customers ordered in every year from 2014 to 2017? | pass | 1 | 2,802 | 1.8 s | gpt-oss-120b |
| D17 | What was the average value of an order in 2017? | pass | 1 | 2,733 | 2.4 s | gpt-oss-120b |
| D18 | What are the top 3 products by total profit, best first? | pass | 1 | 2,941 | 1.9 s | gpt-oss-120b |
| D19 | For each region, which sub-category has the highest sales? | pass | 1 | 3,822 | 1.9 s | gpt-oss-120b |
| D20 | What share of total sales comes from California? | pass | 1 | 3,240 | 2.0 s | gpt-oss-120b |
| D21 | Which state has the second-highest sales, and how much is it? | pass | 1 | 2,778 | 1.9 s | gpt-oss-120b |
| D22 | How many Corporate order lines were shipped Same Day? | pass | 1 | 3,447 | 2.0 s | gpt-oss-120b |
| D23 | Compare the sales of the first half and the second half of 2016. | pass | 1 | 4,001 | 1.9 s | gpt-oss-120b |
| D24 | By what percentage did sales in the last month of the data change compared with the same month a year earlier? | pass | 2 | 6,179 | 5.3 s | gpt-oss-120b |
| D25 | How many customers ordered in 2016 but not in 2017? | pass | 1 | 2,794 | 2.2 s | gpt-oss-120b |
| D26 | How many orders made a loss when you add up all their lines? | pass | 1 | 2,684 | 2.4 s | gpt-oss-120b |
| D27 | Among states with more than 50,000 in sales, which one has the best profit margin? | pass | 1 | 2,882 | 1.9 s | gpt-oss-120b |
| D28 | What is the average age of our customers? | pass | 0 | 1,978 | 0.5 s | gpt-oss-120b |
| D29 | पिछले तीन महीनों में सबसे ज़्यादा कौन सा product बिका? | pass | 1 | 3,574 | 12.4 s | gpt-oss-120b |
| D30 | २०१७ में कितने अलग-अलग ग्राहकों ने ऑर्डर किया? | pass | 1 | 2,741 | 2.0 s | gpt-oss-120b |
| D31 | किस राज्य में सबसे ज़्यादा घाटा हुआ और कितना? | pass | 1 | 2,827 | 1.7 s | gpt-oss-120b |
| D32 | हर segment का कुल मुनाफ़ा कितना है? | pass | 1 | 3,755 | 1.6 s | gpt-oss-120b |
| D33 | 2015 के मुकाबले 2016 में मुनाफ़ा कितने प्रतिशत बढ़ा? | pass | 1 | 3,611 | 1.9 s | gpt-oss-120b |
| D34 | सबसे ज़्यादा बिक्री वाली 3 sub-category कौन सी हैं? सबसे बड़ी से शुरू करके क्रम से बताइए। | pass | 1 | 2,915 | 2.0 s | gpt-oss-120b |
| D35 | 2017 में ग्राहकों ने कितना सामान वापस (return) किया? | pass | 0 | 2,286 | 1.0 s | gpt-oss-120b |
| D36 | 2016 mein West region ki total sales kitni thi? | pass | 1 | 3,524 | 1.5 s | gpt-oss-120b |
| D37 | ২০১৭ সালে কোন অঞ্চলে সবচেয়ে বেশি মুনাফা হয়েছে? | pass | 1 | 3,973 | 2.1 s | gpt-oss-120b |
| D38 | কোন পাঁচটি শহর থেকে সবচেয়ে বেশি অর্ডার এসেছে? | pass | 1 | 2,813 | 1.8 s | gpt-oss-120b |
| D39 | ২০১৬ সালের তুলনায় ২০১৭ সালে বিক্রি কত শতাংশ বেড়েছে? | pass | 1 | 2,979 | 2.0 s | gpt-oss-120b |
| D40 | Furniture বিভাগে গড় ছাড় (discount) কত শতাংশ? | pass | 1 | 2,769 | 2.5 s | gpt-oss-120b |
