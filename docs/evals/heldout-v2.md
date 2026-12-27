# HELDOUT-V2 eval

| | v2-official |
|---|---|
| **Single questions** | **19/20 (95%)** |
| **Follow-up conversations, every turn right** | **4/5 (80%)** |
| Follow-up turns | 12/15 (80%) |
| English | 23/24 (96%) |
| Hindi | 3/6 (50%) |
| Bengali | 5/5 (100%) |
| Average tries (questions with code) | 1.12 |
| Answers rewritten after a check | 1 |
| Average tokens per question | 3,219 |
| Average time per question, without rate-limit waits | 1.9 s |
| Answers with a chart | 4 |
| Model | openai/gpt-oss-120b |
| Answered by a fallback model | 0 |

## Failures: v2-official

**wrong filter** (2)
- W03.2 "सिर्फ़ E-bike के लिए?": Oakhaven is right, but its value 11,003.71 is nowhere
- W03.3 "और सभी सालों को मिलाकर?": Oakhaven is right, but its value 22,987.39 is nowhere

**wrong ratio** (1)
- V14 "How much of our fee income comes from the ten members who pay the most, in percent?": expected 31.26

**wrong grouping** (1)
- W03.1 "2024 में की गई bookings में किस town की कुल fee सबसे ज़्यादा थी?": Oakhaven is right, but its value 22,361.52 is nowhere


## All questions: v2-official

| id | question | result | tries | tokens | time | model |
|---|---|---|---|---|---|---|
| V01 | How many bookings do we really have? Some rows were exported twice. | pass | 1 | 2,489 | 1.9 s | gpt-oss-120b |
| V02 | What are our total fees if every booking is counted only once? | pass | 1 | 2,426 | 1.6 s | gpt-oss-120b |
| V03 | How many bookings appear more than once in the file? | pass | 1 | 2,466 | 1.6 s | gpt-oss-120b |
| V04 | What is the average rating in each town? The desk did not always type the town names the same way. | pass | 1 | 2,674 | 1.5 s | gpt-oss-120b |
| V05 | For what share of bookings did the rider leave no rating? Ignore repeated rows. | pass | 1 | 2,581 | 1.7 s | gpt-oss-120b |
| V06 | Which bike type brings in the most money after refunds? An empty refund means nothing was refunded. | pass | 1 | 2,562 | 1.6 s | gpt-oss-120b |
| V07 | Of the bookings made in 2024, which bike type had the highest cancellation rate, and how high was it? | pass | 1 | 2,720 | 1.9 s | gpt-oss-120b |
| V08 | How many members booked more than 20 times, not counting repeated rows? | pass | 1 | 2,572 | 1.7 s | gpt-oss-120b |
| V09 | Two different members share the same name. Which of the two member numbers has paid more in fees? | pass | 1 | 3,841 | 2.4 s | gpt-oss-120b |
| V10 | By how many percent did the average fee per booking change from the first half of 2024 to the first half of 2025? Use the booking date. | pass | 2 | 7,377 | 4.1 s | gpt-oss-120b |
| V11 | By booking date, in which month did the number of bookings fall the most compared with the month before? | pass | 1 | 4,735 | 3.3 s | gpt-oss-120b |
| V12 | Our records start in April 2023. Comparing bookings made from April to December of both years, which bike type grew fastest from 2023 to 2024? | pass | 1 | 3,067 | 2.1 s | gpt-oss-120b |
| V13 | What is the favourite bike type in each town, by number of bookings? | pass | 1 | 2,945 | 2.2 s | gpt-oss-120b |
| V14 | How much of our fee income comes from the ten members who pay the most, in percent? | FAIL: wrong ratio | 2 | 4,633 | 2.8 s | gpt-oss-120b |
| V15 | Who is our best customer? | pass | 1 | 2,745 | 1.9 s | gpt-oss-120b |
| V16 | booking की तारीख़ (booked_on) के हिसाब से डेटा की आख़िरी तिमाही में कुल fee कितनी थी? | pass | 1 | 3,057 | 2.2 s | gpt-oss-120b |
| V17 | कितनी Returned bookings में वापसी की तारीख़ (hire_end) दर्ज नहीं है? हर booking एक ही बार गिनें। | pass | 1 | 2,578 | 1.4 s | gpt-oss-120b |
| V18 | किस कर्मचारी ने सबसे ज़्यादा bookings दर्ज कीं? | pass | 0 | 1,686 | 0.6 s | gpt-oss-120b |
| V19 | কোন ধরনের সাইকেল গড়ে সবচেয়ে বেশি দিনের জন্য ভাড়া নেওয়া হয়? | pass | 1 | 2,773 | 1.7 s | gpt-oss-120b |
| V20 | ২০২৪ সালে বুক করা কতগুলো booking বাতিল (Cancelled) হয়েছে? একই booking একবারই গুনবেন। | pass | 1 | 2,629 | 1.5 s | gpt-oss-120b |
| W01.1 | What were the total fees of the bookings made from June to August 2024? | pass | 1 | 2,496 | 1.1 s | gpt-oss-120b |
| W01.2 | Only for Oakhaven. | pass | 1 | 3,089 | 1.7 s | gpt-oss-120b |
| W01.3 | Now for all years, not only those months. | pass | 1 | 3,339 | 1.9 s | gpt-oss-120b |
| W02.1 | How many bookings were made in Pellbrook? | pass | 1 | 2,501 | 1.4 s | gpt-oss-120b |
| W02.2 | Just the ones made by members, so with a member number. | pass | 1 | 2,824 | 1.7 s | gpt-oss-120b |
| W02.3 | And in Tinsford? | pass | 1 | 3,228 | 2.0 s | gpt-oss-120b |
| W03.1 | 2024 में की गई bookings में किस town की कुल fee सबसे ज़्यादा थी? | FAIL: wrong grouping | 1 | 2,872 | 2.0 s | gpt-oss-120b |
| W03.2 | सिर्फ़ E-bike के लिए? | FAIL: wrong filter | 1 | 3,246 | 2.1 s | gpt-oss-120b |
| W03.3 | और सभी सालों को मिलाकर? | FAIL: wrong filter | 3 | 8,384 | 2.7 s | gpt-oss-120b |
| W04.1 | ২০২৫ সালের জানুয়ারি থেকে মার্চ পর্যন্ত কতগুলো booking করা হয়েছে? | pass | 1 | 2,556 | 1.6 s | gpt-oss-120b |
| W04.2 | শুধু Marrowdale শহরে? | pass | 1 | 3,022 | 1.6 s | gpt-oss-120b |
| W04.3 | আর এপ্রিল থেকে জুন পর্যন্ত? | pass | 1 | 3,274 | 1.7 s | gpt-oss-120b |
| W05.1 | Which 3 bike types had the highest total fees in Quillport, best first? | pass | 1 | 2,655 | 1.5 s | gpt-oss-120b |
| W05.2 | Only bookings made in 2024, please. | pass | 1 | 3,238 | 1.6 s | gpt-oss-120b |
| W05.3 | And overall, not just in Quillport? | pass | 1 | 3,371 | 1.6 s | gpt-oss-120b |
