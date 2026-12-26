# DEV eval

| | phase4-final | phase4-filters |
|---|---|---|
| **Single questions** | **40/40 (100%)** | **40/40 (100%)** |
| **Follow-up conversations, every turn right** | **4/6 (67%)** | **6/6 (100%)** |
| Follow-up turns | 14/16 (88%) | 16/16 (100%) |
| English | 39/39 (100%) | 39/39 (100%) |
| Hindi | 10/11 (91%) | 11/11 (100%) |
| Bengali | 5/6 (83%) | 6/6 (100%) |
| Average tries (questions with code) | 1.04 | 1.04 |
| Answers rewritten after a check | 1 | 1 |
| Average tokens per question | 3,344 | 3,346 |
| Average time per question, without rate-limit waits | 2.0 s | 2.0 s |
| Answers with a chart | 9 | 9 |
| Model | openai/gpt-oss-120b | openai/gpt-oss-120b |
| Answered by a fallback model | 0 | 0 |

Fixed: F04.3, F05.2. Newly broken: none.

## Failures: phase4-final

**wrong filter** (2)
- F04.3 "अब सिर्फ़ Technology category के लिए बताइए।": East is right, but its value 72,497.44 is nowhere
- F05.2 "শুধু Consumer segment-এর জন্য কত?": expected 331,904.70


## Failures: phase4-filters

No failures.

## All questions: phase4-filters

| id | question | result | tries | tokens | time | model |
|---|---|---|---|---|---|---|
| D01 | What are our total sales? | pass | 1 | 2,735 | 2.4 s | gpt-oss-120b |
| D02 | How many different orders do we have? | pass | 1 | 2,739 | 1.6 s | gpt-oss-120b |
| D03 | How many customers ordered something in 2016? | pass | 1 | 2,786 | 1.6 s | gpt-oss-120b |
| D04 | Which category made the most profit in 2017? | pass | 1 | 3,036 | 1.6 s | gpt-oss-120b |
| D05 | If you add up only the order lines that lost money, how big is the total loss? | pass | 1 | 2,914 | 2.0 s | gpt-oss-120b |
| D06 | Which 5 states had the highest sales? List them from highest to lowest. | pass | 1 | 4,036 | 1.9 s | gpt-oss-120b |
| D07 | Which sub-categories lost money overall? | pass | 1 | 2,871 | 1.8 s | gpt-oss-120b |
| D08 | What is the profit margin of each category? | pass | 1 | 2,942 | 1.8 s | gpt-oss-120b |
| D09 | How much did sales grow in each region from 2016 to 2017, and which region grew fastest? | pass | 1 | 3,612 | 2.6 s | gpt-oss-120b |
| D10 | Which month of 2017 had the highest sales? | pass | 1 | 3,044 | 1.8 s | gpt-oss-120b |
| D11 | Which quarter of 2015 had the lowest sales? | pass | 1 | 4,105 | 2.1 s | gpt-oss-120b |
| D12 | For each ship mode, what is the average number of days from order to shipping? Average over all order lines. | pass | 1 | 2,902 | 1.5 s | gpt-oss-120b |
| D13 | What percentage of order lines were sold with a discount? | pass | 1 | 2,938 | 2.2 s | gpt-oss-120b |
| D14 | What is the total profit on order lines with a discount above 30%? | pass | 1 | 2,733 | 1.7 s | gpt-oss-120b |
| D15 | Which customer spent the most with us in total? | pass | 1 | 4,174 | 1.9 s | gpt-oss-120b |
| D16 | How many customers ordered in every year from 2014 to 2017? | pass | 1 | 2,924 | 1.7 s | gpt-oss-120b |
| D17 | What was the average value of an order in 2017? | pass | 1 | 2,876 | 2.3 s | gpt-oss-120b |
| D18 | What are the top 3 products by total profit, best first? | pass | 1 | 3,094 | 1.9 s | gpt-oss-120b |
| D19 | For each region, which sub-category has the highest sales? | pass | 1 | 4,050 | 2.0 s | gpt-oss-120b |
| D20 | What share of total sales comes from California? | pass | 1 | 2,846 | 1.9 s | gpt-oss-120b |
| D21 | Which state has the second-highest sales, and how much is it? | pass | 1 | 2,895 | 1.6 s | gpt-oss-120b |
| D22 | How many Corporate order lines were shipped Same Day? | pass | 1 | 3,573 | 1.9 s | gpt-oss-120b |
| D23 | Compare the sales of the first half and the second half of 2016. | pass | 1 | 4,171 | 1.9 s | gpt-oss-120b |
| D24 | By what percentage did sales in the last month of the data change compared with the same month a year earlier? | pass | 2 | 6,332 | 5.6 s | gpt-oss-120b |
| D25 | How many customers ordered in 2016 but not in 2017? | pass | 1 | 2,913 | 2.0 s | gpt-oss-120b |
| D26 | How many orders made a loss when you add up all their lines? | pass | 1 | 2,808 | 2.2 s | gpt-oss-120b |
| D27 | Among states with more than 50,000 in sales, which one has the best profit margin? | pass | 1 | 3,026 | 2.1 s | gpt-oss-120b |
| D28 | What is the average age of our customers? | pass | 0 | 1,978 | 0.5 s | gpt-oss-120b |
| D29 | पिछले तीन महीनों में सबसे ज़्यादा कौन सा product बिका? | pass | 1 | 3,736 | 2.5 s | gpt-oss-120b |
| D30 | २०१७ में कितने अलग-अलग ग्राहकों ने ऑर्डर किया? | pass | 1 | 2,868 | 1.6 s | gpt-oss-120b |
| D31 | किस राज्य में सबसे ज़्यादा घाटा हुआ और कितना? | pass | 1 | 3,815 | 2.8 s | gpt-oss-120b |
| D32 | हर segment का कुल मुनाफ़ा कितना है? | pass | 1 | 3,936 | 1.8 s | gpt-oss-120b |
| D33 | 2015 के मुकाबले 2016 में मुनाफ़ा कितने प्रतिशत बढ़ा? | pass | 1 | 3,721 | 2.0 s | gpt-oss-120b |
| D34 | सबसे ज़्यादा बिक्री वाली 3 sub-category कौन सी हैं? सबसे बड़ी से शुरू करके क्रम से बताइए। | pass | 1 | 3,025 | 2.3 s | gpt-oss-120b |
| D35 | 2017 में ग्राहकों ने कितना सामान वापस (return) किया? | pass | 0 | 2,286 | 1.0 s | gpt-oss-120b |
| D36 | 2016 mein West region ki total sales kitni thi? | pass | 1 | 3,622 | 1.4 s | gpt-oss-120b |
| D37 | ২০১৭ সালে কোন অঞ্চলে সবচেয়ে বেশি মুনাফা হয়েছে? | pass | 1 | 4,130 | 1.7 s | gpt-oss-120b |
| D38 | কোন পাঁচটি শহর থেকে সবচেয়ে বেশি অর্ডার এসেছে? | pass | 1 | 2,969 | 1.7 s | gpt-oss-120b |
| D39 | ২০১৬ সালের তুলনায় ২০১৭ সালে বিক্রি কত শতাংশ বেড়েছে? | pass | 1 | 3,092 | 2.2 s | gpt-oss-120b |
| D40 | Furniture বিভাগে গড় ছাড় (discount) কত শতাংশ? | pass | 1 | 2,918 | 1.9 s | gpt-oss-120b |
| F01.1 | Which category made the most profit in 2017? | pass | 1 | 3,036 | 1.6 s | gpt-oss-120b |
| F01.2 | Now only for the West region. | pass | 1 | 3,509 | 2.4 s | gpt-oss-120b |
| F01.3 | And in 2016? | pass | 1 | 3,840 | 2.6 s | gpt-oss-120b |
| F02.1 | What were the total sales in 2016? | pass | 1 | 2,748 | 1.9 s | gpt-oss-120b |
| F02.2 | And in 2017? | pass | 1 | 3,002 | 1.4 s | gpt-oss-120b |
| F02.3 | By how many percent did they change between those two years? | pass | 1 | 3,263 | 2.1 s | gpt-oss-120b |
| F03.1 | What are the top 3 sub-categories by sales, best first? | pass | 1 | 2,925 | 2.1 s | gpt-oss-120b |
| F03.2 | Now by profit instead. | pass | 2 | 6,627 | 3.8 s | gpt-oss-120b |
| F04.1 | 2017 में किस region में सबसे ज़्यादा बिक्री हुई? | pass | 1 | 2,947 | 2.0 s | gpt-oss-120b |
| F04.2 | और 2016 में? | pass | 1 | 3,848 | 2.5 s | gpt-oss-120b |
| F04.3 | अब सिर्फ़ Technology category के लिए बताइए। | pass | 1 | 3,625 | 2.1 s | gpt-oss-120b |
| F05.1 | ২০১৭ সালে মোট বিক্রি কত? | pass | 1 | 2,908 | 1.9 s | gpt-oss-120b |
| F05.2 | শুধু Consumer segment-এর জন্য কত? | pass | 1 | 3,145 | 1.8 s | gpt-oss-120b |
| F06.1 | How many customers from the South region ordered in 2016? | pass | 1 | 4,089 | 1.7 s | gpt-oss-120b |
| F06.2 | What are the total sales of the Phones sub-category? | pass | 1 | 3,160 | 1.6 s | gpt-oss-120b |
| F06.3 | Only in 2015, please. | pass | 1 | 3,507 | 1.9 s | gpt-oss-120b |
