# When the models are wrong: false alarms and misses (30 Nov)

Rules fixed in the script header before the run. The test-week part uses the saved result file only; the validation-week part uses train and validation days only.

## 1. Test week (16-20 Nov), training roads: the confusion matrix at the top 2% of links per update

1,636,522 rows that are not unusual now, 20,499 onsets, 960 update times (5 days x 192). Worked out from `10_test.json` (hits = recall x onsets; false alarms = false alarms per hour x 80 hours); a rule that never alerts is 98.75% accurate.

| score | hits (TP) | false alarms (FP) | misses (FN) | rightly left alone (TN) | precision | recall | false positive rate | F1 | accuracy | false alarms per hit |
|---|---|---|---|---|---|---|---|---|---|---|
| B1 time-of-week rate | 2,776 | 30,398 | 17,723 | 1,585,625 | 0.084 | 0.135 | 1.88% | 0.103 | 97.06% | 11.0 |
| B2 last observation | 4,797 | 28,377 | 15,702 | 1,587,646 | 0.145 | 0.234 | 1.76% | 0.179 | 97.31% | 5.9 |
| band persistence (reference) | 5,812 | 27,362 | 14,687 | 1,588,661 | 0.175 | 0.284 | 1.69% | 0.217 | 97.43% | 4.7 |
| M1 lasso | 7,382 | 25,792 | 13,117 | 1,590,231 | 0.223 | 0.360 | 1.60% | 0.275 | 97.62% | 3.5 |
| M2 random forest | 7,804 | 25,370 | 12,695 | 1,590,653 | 0.235 | 0.381 | 1.57% | 0.291 | 97.67% | 3.3 |

Per update, the forest's list holds 34.6 links: 8.1 hits and 26.4 false alarms, while 13.2 onsets are missed. With the onset rate pi = 0.0125, recall 0.381 and false positive rate 0.0157, Bayes' rule gives the precision: recall x pi / (recall x pi + FPR x (1 - pi)) = 0.235.

## 2. Validation week (10-13 Nov), training roads: the same matrix

1,178,466 rows, 13,883 onsets, 756 updates with rows (the counts equal `16_classifiers_and_roc.md`).

| score | hits (TP) | false alarms (FP) | misses (FN) | rightly left alone (TN) | precision | recall | false positive rate | F1 | accuracy | false alarms per hit |
|---|---|---|---|---|---|---|---|---|---|---|
| B1 time-of-week rate | 1,902 | 22,042 | 11,981 | 1,142,541 | 0.079 | 0.137 | 1.89% | 0.101 | 97.11% | 11.6 |
| B2 last observation | 3,295 | 20,649 | 10,588 | 1,143,934 | 0.138 | 0.237 | 1.77% | 0.174 | 97.35% | 6.3 |
| M1 lasso | 5,266 | 18,678 | 8,617 | 1,145,905 | 0.220 | 0.379 | 1.60% | 0.278 | 97.68% | 3.5 |
| M2 random forest | 5,397 | 18,547 | 8,486 | 1,146,036 | 0.225 | 0.389 | 1.59% | 0.285 | 97.71% | 3.4 |

## 3. What happened after a false alarm (validation week, top 2%)

A false alarm is an alert for which the link was not unusually slow 15 min later. The classes are exclusive and in the order of the script header. We use two summary figures, each with one name:

- **some slowing on the link**: the first four classes together (the link itself was slower than normal at or near the target time);
- **an unusual slowdown close by**: the link itself was unusually slow within 15 min of the target time (the first two classes), or a link within 500 m was unusually slow at the target time.

| model | what happened on the link | false alarms | share |
|---|---|---|---|
| M2 random forest | unusually slow 5 to 15 min after the target time | 1,728 | 9.3% |
| M2 random forest | unusually slow 5 or 10 min before the target time, over by then | 2,229 | 12.0% |
| M2 random forest | one low reading at the target time or 5 min before (a dip) | 784 | 4.2% |
| M2 random forest | 1 to 1.5 bands below normal at the target time | 4,011 | 21.6% |
| M2 random forest | not slower than normal at the target time | 9,795 | 52.8% |
| M2 random forest | SOME SLOWING ON THE LINK (the first four classes together) | 8,752 | 47.2% |
| M2 random forest | (separately) a link within 500 m was unusually slow at the target time | 5,016 | 27.0% |
| M2 random forest | AN UNUSUAL SLOWDOWN CLOSE BY (the first two classes, or a link within 500 m) | 6,936 | 37.4% |
| M1 lasso | unusually slow 5 to 15 min after the target time | 1,629 | 8.7% |
| M1 lasso | unusually slow 5 or 10 min before the target time, over by then | 1,865 | 10.0% |
| M1 lasso | one low reading at the target time or 5 min before (a dip) | 767 | 4.1% |
| M1 lasso | 1 to 1.5 bands below normal at the target time | 3,598 | 19.3% |
| M1 lasso | not slower than normal at the target time | 10,819 | 57.9% |
| M1 lasso | SOME SLOWING ON THE LINK (the first four classes together) | 7,859 | 42.1% |
| M1 lasso | (separately) a link within 500 m was unusually slow at the target time | 5,384 | 28.8% |
| M1 lasso | AN UNUSUAL SLOWDOWN CLOSE BY (the first two classes, or a link within 500 m) | 6,930 | 37.1% |

Notes. (1) In the third class the low reading is never followed or led by a second one. This follows from the label rule: two low readings in a row make the link unusually slow, and that is a hit or one of the first two classes. (2) The table of rows ends at 21:55, so for 1.6% of the scored rows (the last three updates of a day) the readings after the target time are not in it. There they count as "no", so the first class can only be a little too small. (3) `11_diagnostics.md` (section B) sorts the same 18,547 false alarms of the forest by the situation at the time of the alert (what the model saw); this table sorts them by what happened afterwards.

## 4. By hour of the day (validation week)

The hour is the hour of the alert (the update time t); the target time is 15 min later.

| hour | onsets per update | onset rate | forest: alerts per update | hits per update | false alarms per update | forest precision | forest recall | lasso precision | lasso recall |
|---|---|---|---|---|---|---|---|---|---|
| 06:00 | 0.9 | 0.05% | 35.1 | 0.4 | 34.7 | 1.2% | 51.2% | 1.0% | 41.5% |
| 07:00 | 15.9 | 1.06% | 30.6 | 7.4 | 23.3 | 24.1% | 46.3% | 22.8% | 44.0% |
| 08:00 | 26.4 | 1.80% | 29.9 | 11.2 | 18.6 | 37.6% | 42.5% | 37.8% | 42.8% |
| 09:00 | 18.4 | 1.53% | 24.5 | 10.5 | 14.0 | 43.0% | 57.3% | 42.2% | 56.3% |
| 10:00 | 9.7 | 0.68% | 29.0 | 6.8 | 22.3 | 23.3% | 69.6% | 22.0% | 65.5% |
| 11:00 | 6.4 | 0.36% | 35.6 | 4.5 | 31.1 | 12.7% | 71.2% | 11.5% | 64.4% |
| 12:00 | 8.4 | 0.49% | 34.9 | 3.4 | 31.5 | 9.9% | 41.0% | 9.1% | 38.1% |
| 13:00 | 15.2 | 0.94% | 32.7 | 6.7 | 26.0 | 20.6% | 44.3% | 19.5% | 42.0% |
| 14:00 | 17.2 | 1.16% | 30.1 | 7.7 | 22.4 | 25.6% | 44.8% | 26.6% | 46.5% |
| 15:00 | 15.8 | 0.96% | 33.2 | 5.2 | 28.0 | 15.7% | 33.2% | 14.9% | 31.3% |
| 16:00 | 28.6 | 1.81% | 32.1 | 8.2 | 23.9 | 25.6% | 28.7% | 25.5% | 28.6% |
| 17:00 | 43.8 | 2.80% | 31.6 | 13.5 | 18.1 | 42.7% | 30.9% | 42.3% | 30.6% |
| 18:00 | 42.7 | 2.72% | 31.9 | 14.5 | 17.4 | 45.4% | 33.9% | 44.5% | 33.2% |
| 19:00 | 25.6 | 1.85% | 28.2 | 9.4 | 18.8 | 33.2% | 36.5% | 32.8% | 36.1% |
| 20:00 | 10.3 | 0.62% | 33.7 | 2.2 | 31.5 | 6.5% | 21.3% | 6.6% | 21.7% |
| 21:00 | 8.5 | 0.52% | 33.1 | 2.7 | 30.4 | 8.1% | 31.6% | 7.4% | 28.9% |

## 5. Onsets per update, and the limit of any list of this size (validation week)

756 updates. Scored links per update: 1559 on average; the list holds 31.7; onsets per update: mean 18.4, median 11 (10th to 90th percentile 0 to 48).
- Updates with no onset at all: 105 (13.9%).
- Updates with fewer onsets than list places: 578 (76.5%): there, even a perfect ranking has false alarms.
- Updates in which the forest's list had no hit: 149 (19.7%).
- The best precision any ranking could reach with this list size: 45.6% (recall 78.6%). The forest reaches 22.5% and 38.9%.

## 6. One threshold instead of a list of fixed size (validation week; not applied to the test week)

| model | rule | alerts | hits | false alarms | misses | precision | recall |
|---|---|---|---|---|---|---|---|
| M2 random forest | top 2% of links per update (frozen rule) | 23,944 | 5,397 | 18,547 | 8,486 | 22.5% | 38.9% |
| M2 random forest | one threshold for the whole week, same number of alerts | 23,944 | 6,983 | 16,961 | 6,900 | 29.2% | 50.3% |
| M1 lasso | top 2% of links per update (frozen rule) | 23,944 | 5,266 | 18,678 | 8,617 | 22.0% | 37.9% |
| M1 lasso | one threshold for the whole week, same number of alerts | 23,944 | 6,660 | 17,284 | 7,223 | 27.8% | 48.0% |

With one threshold the forest's alerts per update range from 0 to 408 (median 17, 90th percentile 78); 80 updates have none. The frozen rule keeps the workload constant; the threshold follows the traffic. For the forest the threshold gives 29% more hits and 9% fewer false alarms.

In this table the threshold is set and scored on the same four days, so its gain may be a little optimistic. The check below sets it on two days and scores it on the other two.

**The same comparison out of sample** (threshold set on 10 and 11 Nov, both rules scored on 12 and 13 Nov):

| model | rule | alerts | hits | false alarms | misses | precision | recall |
|---|---|---|---|---|---|---|---|
| M2 random forest | top 2% of links per update (frozen rule) | 11,077 | 2,342 | 8,735 | 4,736 | 21.1% | 33.1% |
| M2 random forest | one threshold, set on 10 and 11 Nov | 13,907 | 3,259 | 10,648 | 3,819 | 23.4% | 46.0% |
| M1 lasso | top 2% of links per update (frozen rule) | 11,077 | 2,286 | 8,791 | 4,792 | 20.6% | 32.3% |
| M1 lasso | one threshold, set on 10 and 11 Nov | 12,652 | 2,969 | 9,683 | 4,109 | 23.5% | 41.9% |

On the two later days the forest's threshold gives 13,907 alerts against 11,077 for the list (+26%), 3,259 hits against 2,342 (+39%) and 10,648 false alarms against 8,735 (+22%). So out of sample the threshold still finds more onsets, with a slightly higher precision (23.4% against 21.1%), but it does NOT cut the number of false alarms. The two later days had more onsets (1.30% of the rows against 1.07%), and a threshold then sends more alerts: it does not fix the workload. (The two later days also have fewer rows, 544,337 against 634,129: our second collector was down from 12 Nov 10:12, see `DATA.md`, section 6.)

**Our choice, and why.** We keep the list of fixed size (the top 2% of the scored links at each update), and we report the threshold as a comparison only.

1. *It follows our proposal and our plan.* The proposal assesses "precision among the highest-ranked alerts", so that staff "can prioritise a limited number of alerts". Our plan made this a fixed share of the links at each update (`docs/PROJECT_PLAN.md`). The proposal does not rule a threshold out.
2. *It was fixed before the test.* The size of the list was set on the validation week and frozen on 25 November (`results/freeze.json`), before the test week was opened. This comparison was made after the freeze. Changing the rule after the test week has been scored would not be an honest test, so the test-week results use the frozen rule only.
3. *It gives a steady workload.* The list holds about the same number of links at every update. A threshold set by a weekly number of alerts lets the workload swing between 0 and 408 alerts per update.
4. *The other way to set a threshold needs costs.* A threshold can also be set by what a miss and a false alarm cost the operator (section 4 of `16_classifiers_and_roc.md`). We do not know those costs.

What the comparison shows is the price of that choice: in quiet minutes the list holds weak cases, and in busy minutes it leaves out strong ones. A probability threshold, or a list whose size follows the traffic, is our first recommendation for a next version.

## 7. Links on both lists (validation week)

| alerts | number | hits | precision |
|---|---|---|---|
| on both lists | 15,577 | 4,480 | 28.8% |
| forest only | 8,367 | 917 | 11.0% |
| lasso only | 8,367 | 786 | 9.4% |

The two lists together find 44.5% of the onsets.

