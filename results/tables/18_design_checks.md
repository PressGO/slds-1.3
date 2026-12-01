# Why this way, and would the other way be better? Checks of our design choices (1 Dec)

Rules fixed in the script header before each part was run. Train and validation days only; the test week is not read. No frozen file is changed and nothing was chosen from these checks.

## 1. Vote or average (the frozen forest, validation week, training roads)

1,178,466 rows, 13,883 onsets, 756 updates, 400 trees. One pass over the trees gives both scores (about 20 s for all validation rows on this PC), so neither is faster.

|  | average of the trees' probabilities (ours) | share of the trees that vote "onset" |
|---|---|---|
| PR-AUC | 0.3482 | 0.3382 |
| PR-AUC on AYE + CTE | 0.3352 | 0.3286 |
| different values of the score | 888,350 | 401 |
| top-2% list: hits | 5,397 | 5,410 |
| top-2% list: false alarms | 18,547 | 18,534 |
| top-2% list: precision / recall | 22.5% / 38.9% | 22.6% / 39.0% |
| top-2% list: places decided by lot (equal scores at the cut) | 0.0% | 2.5% |

No tree at all votes "onset" for 78.9% of the rows and for 8.3% of the onsets: among those rows a vote cannot rank.

**The plain majority vote as a yes / no rule** (alert when more than half of the trees vote "onset"), next to "alert when the average is above one half":

| rule | alerts | alerts per update | lowest to highest | updates without an alert | hits | false alarms | precision | recall |
|---|---|---|---|---|---|---|---|---|
| majority vote of the trees | 32,806 | 43.4 | 0 to 561 | 55 | 7,906 | 24,900 | 24.1% | 56.9% |
| average above one half | 33,440 | 44.2 | 0 to 558 | 55 | 7,938 | 25,502 | 23.7% | 57.2% |
| our rule: top 2% of links per update | 23,944 | 31.7 | 1 to 39 | 0 | 5,397 | 18,547 | 22.5% | 38.9% |

The forest was fitted on every onset and 10% of the other rows, so one half on its own scale is a corrected probability of 0.091. A majority vote therefore alerts at about the cut that fits a user for whom a miss costs 10 false alarms (`16_classifiers_and_roc.md`, section 4). That cut comes from how much we thinned the other class, not from a decision. With more of the other rows kept, the leaves hold more non-onsets, so we expect the same vote to alert on fewer links (not measured).

## 2. How many trees (the frozen forest)

The course's way: use enough trees for the out-of-bag error to settle. Out of bag: each of the forest's own 500,598 fit rows is predicted only by the trees that did not have it in their bootstrap sample; the error is the share of rows for which the majority vote of those trees is wrong (answering "no" for every row gives 9.27% on these thinned rows). Next to it, the forward check: PR-AUC on the validation week, training roads.

| first trees | out-of-bag error | out-of-bag PR-AUC | validation PR-AUC | against all 400 |
|---|---|---|---|---|
| 25 | 5.03% | 0.7843 | 0.3403 | -0.0079 |
| 50 | 4.96% | 0.7906 | 0.3428 | -0.0054 |
| 100 | 4.91% | 0.7941 | 0.3464 | -0.0019 |
| 150 | 4.89% | 0.7950 | 0.3473 | -0.0010 |
| 200 | 4.88% | 0.7954 | 0.3473 | -0.0009 |
| 300 | 4.87% | 0.7956 | 0.3481 | -0.0001 |
| 400 | 4.86% | 0.7958 | 0.3482 | +0.0000 |

Both curves are flat from about 150 trees: from 150 to 400 trees the out-of-bag error moves from 4.89% to 4.86% and the validation PR-AUC from 0.3473 to 0.3482.

## 3. The usual threshold from the ROC curve (the frozen forest, validation week, training roads)

ROC-AUC 0.942. The point with the largest (true positive rate - false positive rate) is at a corrected probability of 0.0129: true positive rate 86.7%, false positive rate 12.7%.

| rule | alerts | alerts per update | hits | false alarms | precision | recall |
|---|---|---|---|---|---|---|
| the ROC point | 160,488 | 212.3 | 12,034 | 148,454 | 7.5% | 86.7% |
| our rule: top 2% of links per update | 23,944 | 31.7 | 5,397 | 18,547 | 22.5% | 38.9% |

The ROC curve weighs the two rates equally and does not know that onsets are rare. Its best point finds most onsets, but puts 212 links on the list at every update, of which 93% are false alarms. (The threshold is set and scored on the same week; it is an illustration.)

## 4. How much of the other class to keep (new fits; 150 trees; frozen settings; validation week)

Every onset of the fit rows is kept (46,422). The samples are nested. Fitting time is on this PC (12 threads). The 10% fit with 150 trees differs from the first 150 trees of the frozen forest by 0.0000.

| other rows kept | fit rows | minutes to fit | leaves per tree | PR-AUC, training roads | PR-AUC, AYE + CTE | hits at the top 2% | precision / recall at the top 2% |
|---|---|---|---|---|---|---|---|
| 5% | 273,457 | 1 | 3,088 | 0.3383 | 0.3249 | 5,365 | 22.4% / 38.6% |
| 10% (frozen) | 500,598 | 3 | 4,270 | 0.3473 | 0.3343 | 5,399 | 22.5% / 38.9% |
| 20% | 954,264 | 7 | 5,834 | 0.3546 | 0.3413 | 5,416 | 22.6% / 39.0% |
| 40% | 1,862,273 | 16 | 7,879 | 0.3568 | 0.3452 | 5,460 | 22.8% / 39.3% |

Trees are grown one by one, so the time grows with their number: 400 trees on 10% of the other rows take about 8 min, and 150 trees on 20% take 7 min. For about the same time, fewer trees on more rows score higher: 0.3546 against 0.3482 for the frozen forest (section 2). On the list the difference hardly shows: from 10% to 40% of the other rows, the hits at the top 2% go from 5,399 to 5,460 and the precision from 22.5% to 22.8%.

## 5. The two models together (validation week, training roads; saved scores)

**Lists.** "Same size" means: the model's own top links, as many at every update as the list above it.

| list | alerts | alerts per update | hits | precision | recall |
|---|---|---|---|---|---|
| forest, top 2% | 23,944 | 31.7 | 5,397 | 22.5% | 38.9% |
| lasso, top 2% | 23,944 | 31.7 | 5,266 | 22.0% | 37.9% |
| links on BOTH lists | 15,577 | 20.6 | 4,480 | 28.8% | 32.3% |
| forest alone, same size | 15,577 | 20.6 | 4,469 | 28.7% | 32.2% |
| lasso alone, same size | 15,577 | 20.6 | 4,338 | 27.8% | 31.2% |
| links on EITHER list | 32,311 | 42.7 | 6,183 | 19.1% | 44.5% |
| forest alone, same size | 32,311 | 42.7 | 6,153 | 19.0% | 44.3% |
| lasso alone, same size | 32,311 | 42.7 | 5,953 | 18.4% | 42.9% |

A link that both models name is right more often, but only because that list is shorter: the forest's own list of the same size does as well. Agreement marks the top of the forest's list; it adds nothing to it.

**One score from both models.** The corrected probabilities come from maps fitted on this same week.

| score | PR-AUC | hits at the top 2% | precision | recall |
|---|---|---|---|---|
| forest | 0.3482 | 5,397 | 22.5% | 38.9% |
| lasso | 0.3220 | 5,266 | 22.0% | 37.9% |
| mean of the two corrected probabilities | 0.3513 | 5,494 | 22.9% | 39.6% |
| mean of the two log-odds | 0.3506 | 5,501 | 23.0% | 39.6% |

The mean of the two probabilities gains +0.0031 of PR-AUC over the forest alone and +97 hits at the top 2%. The gain is small, and the maps were fitted on this same week, so it is an indication and not a tested result. Like boosting, a combined score is outside our proposal: a check, and nothing is chosen from it.

## 6. Boosted trees as a benchmark (not in our proposal)

scikit-learn's histogram gradient boosting with its default tree size (31 leaves) and learning rate (0.1), the same 96 inputs, all fit rows. Mean PR-AUC of the two forward windows inside the training days, by the smallest leaf and the number of rounds (the forest scores 0.3712 on the same windows, `06_random_forest.md`):

| rows per leaf, at least | 25 rounds | 50 rounds | 100 rounds | 200 rounds | 400 rounds | 800 rounds |
|---|---|---|---|---|---|---|
| 20 (default) | 0.3000 | 0.2980 | 0.2820 | 0.2624 | 0.2495 | 0.2388 |
| 200 | 0.3258 | 0.3305 | 0.3375 | 0.3370 | 0.3357 | 0.3321 |
| 2,000 | 0.3354 | 0.3521 | 0.3656 | **0.3690** | 0.3679 | 0.3570 |

The first rule (default leaf, 100 to 800 rounds) had its best at its edge: 100 rounds, 0.2820. More rounds made it worse, the sign of leaves that are too small for an event of 1%. The grid was therefore extended once, on these windows only. Chosen: at least 2,000 rows per leaf, 200 rounds. This is again at the edge of the grid (the largest leaf), so a larger leaf might score higher; the grid was not widened a second time. Validation week:

| model | fit rows | PR-AUC, training roads | PR-AUC, AYE + CTE | hits at the top 2% | precision / recall at the top 2% |
|---|---|---|---|---|---|
| boosted trees, chosen setting, all fit rows | 4,586,551 | 0.3422 | 0.3273 | 5,369 | 22.4% / 38.7% |
| boosted trees, chosen setting, the forest's own 10% sample | 500,598 | 0.3582 | 0.3432 | 5,487 | 22.9% / 39.5% |
| boosted trees, first rule (default leaf, 100 rounds), all fit rows | 4,586,551 | 0.3099 | 0.3052 | 5,269 | 22.0% / 38.0% |
| boosted trees, first rule, the forest's own 10% sample | 500,598 | 0.3412 | 0.3457 | 5,486 | 22.9% / 39.5% |
| random forest (frozen; 10% sample, 400 trees) | 500,598 | 0.3482 | 0.3352 | 5,397 | 22.5% / 38.9% |
| lasso (frozen; all fit rows) | 4,586,551 | 0.3220 | 0.3004 | 5,266 | 22.0% / 37.9% |

With the chosen setting, boosting is about as good as the forest: a little below it when fitted on all rows (0.3422 against 0.3482), and a little above it on the forest's own sample (0.3582). A benchmark outside our plan: tuned only on the leaf size and the number of rounds, and not taken to the test week. (The lasso's 0.3004 on AYE + CTE is from `07_validation.md`.)

## 7. How many alerts are new (validation week, the forest's list at four sizes)

A link is "new" when it was not on the list 5 min earlier. Per hour: over the 1,909 links of the training roads.

| share of links on the list | links on the list per update | new links per update | new links per hour | right, all links on the list | right, new links | right, links that stay |
|---|---|---|---|---|---|---|
| 0.25% | 4.4 | 3.6 | 44 | 43.5% | 43.0% | 45.9% |
| 0.5% | 8.4 | 6.3 | 76 | 37.0% | 36.4% | 38.8% |
| 1% | 16.1 | 11.1 | 134 | 29.9% | 29.6% | 30.6% |
| 2% | 31.7 | 19.5 | 234 | 22.5% | 22.1% | 23.2% |

