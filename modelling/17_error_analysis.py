"""17_error_analysis.py - when the models are wrong: false alarms and misses at the operating rule (30 Nov).

RULES, FIXED BEFORE THE RUN (30 Nov, before any result of this script was seen):
- Test week: the confusion matrix of every score at the frozen operating share (top 2% of links per update) is worked
  out from the saved result file results/tables/10_test.json only: hits = recall x onsets, false alarms = false alarms
  per hour x 80 hours (5 days x 16 hours), and the saved precision must equal hits / (hits + false alarms). No
  test-week row or score is read.
- Validation week, training roads, the forest (M2) and the lasso (M1) at the top 2% of links per update:
  (a) What happened on the link after a false alarm, in exclusive classes, in this order:
      1. the link was unusually slow 5 to 15 min AFTER the target time (at t + 20, t + 25 or t + 30);
      2. it was unusually slow 5 or 10 min BEFORE the target time (at t + 5 or t + 10) and no longer at t + 15;
      3. it had one low reading (2 bands or more below normal) at t + 10 or t + 15, never two in a row (a dip);
      4. it was 1 to 1.5 bands below normal at t + 15;
      5. it was not slower than normal at t + 15.
      Besides, for every false alarm: was a link within 500 m along the road (either direction) unusually slow at
      t + 15?
  (b) Hits, false alarms and misses by hour of the day.
  (c) How many onsets there are per update, and the best precision and recall that ANY ranking could reach with the
      same list size (a list longer than the number of onsets must hold false alarms).
  (d) One threshold on the score for the whole week that gives the same number of alerts as the top-2% rule. This is
      a comparison only. OUR RULE STAYS the list of fixed size. Our proposal assesses "precision among the
      highest-ranked alerts", so that staff "can prioritise a limited number of alerts", and our plan made this a
      fixed share of the links at each update (docs/PROJECT_PLAN.md). Its size was set on the validation week and
      frozen on 25 Nov before the test week was opened, and nothing is changed after the test.
  (e) Links on both models' lists against links on one list only.
ADDED AFTER A REVIEW (30 Nov, after the results of (a) to (e) had been seen; the rule below was written before the
check was run):
  (f) In (d) the threshold is set and scored on the same four days, which can flatter it. So the threshold is also set
      on the first two validation days only (10 and 11 Nov: as many alerts there as the top-2% rule gives there) and
      both rules are then scored on the other two days (12 and 13 Nov).
Train and validation days only; the test week is not read.

Run (from modelling/, after 07 and 10; about 1 min):
    systemd-run --user --scope -q -p MemoryMax=14G nice -n 10 python 17_error_analysis.py

AI disclosure: drafted with Claude (Anthropic) on 30 Nov 2026; log in AI_USE.md.
"""
from __future__ import annotations

import json

import numpy as np
import polars as pl

import settings as S
from common import alerts_at_share, assert_closed, log, md_table, save_json, write_md
from plotstyle import INK2, MODEL_COLOR, MODEL_LABEL, MUTED, plt, save

FRZ = json.loads(S.FREEZE.read_text())
SHARE = FRZ["operating_share"]
TEST_HOURS = 5 * (16)                       # the test week: 5 days x 16 hours (06:00-22:00)
NAMES = {"B1": "b1", "B2": "b2", "Lasso": "lasso", "RF": "rf_raw"}
out: dict = {"operating_share": SHARE}
lines = ["# When the models are wrong: false alarms and misses (30 Nov)", "",
         "Rules fixed in the script header before the run. The test-week part uses the saved result file only; the "
         "validation-week part uses train and validation days only.", ""]


def rates(tp: int, fp: int, fn: int, tn: int) -> dict:
    n = tp + fp + fn + tn
    return {"TP": tp, "FP": fp, "FN": fn, "TN": tn, "alerts": tp + fp, "onsets": tp + fn, "rows": n,
            "precision": tp / max(1, tp + fp), "recall": tp / max(1, tp + fn), "false_positive_rate": fp / max(1, fp + tn),
            "specificity": tn / max(1, fp + tn), "accuracy": (tp + tn) / n, "accuracy_never_alert": (fp + tn) / n,
            "f1": 2 * tp / max(1, 2 * tp + fp + fn), "false_alarms_per_hit": fp / max(1, tp)}


def cm_rows(d: dict[str, dict]) -> list[list]:
    return [[MODEL_LABEL.get(k, k), f"{r['TP']:,}", f"{r['FP']:,}", f"{r['FN']:,}", f"{r['TN']:,}", f"{r['precision']:.3f}",
             f"{r['recall']:.3f}", f"{100 * r['false_positive_rate']:.2f}%", f"{r['f1']:.3f}", f"{100 * r['accuracy']:.2f}%",
             f"{r['false_alarms_per_hit']:.1f}"] for k, r in d.items()]


CM_HEAD = ["score", "hits (TP)", "false alarms (FP)", "misses (FN)", "rightly left alone (TN)", "precision", "recall",
           "false positive rate", "F1", "accuracy", "false alarms per hit"]

# ------------------------------------------------------------------------------------------------ 1. test week
test = json.loads((S.TABLES / "10_test.json").read_text())
cm_test = {}
for part, hours_links in (("main", "training roads"),):
    for k in ("B1", "B2", "B2p", "Lasso", "RF"):
        r = test[f"{part}|{k}"]
        prec, rec = r["at_share"][str(SHARE)]
        tp = round(rec * r["onsets"])
        fp = round(r["event"]["false_alarms_per_hour"] * TEST_HOURS)
        assert abs(tp - rec * r["onsets"]) < 1e-6 and abs(fp - r["event"]["false_alarms_per_hour"] * TEST_HOURS) < 1e-6, k
        assert abs(tp / (tp + fp) - prec) < 1e-12, (k, tp, fp, prec)       # the saved precision confirms both counts
        cm_test[k] = rates(tp, fp, r["onsets"] - tp, r["rows"] - tp - fp - (r["onsets"] - tp))
out["test_week"] = {"rows": test["main|RF"]["rows"], "onsets": test["main|RF"]["onsets"], "hours": TEST_HOURS,
                    "updates": TEST_HOURS * 12, "confusion": cm_test}
n_up = TEST_HOURS * 12
lines += ["## 1. Test week (16-20 Nov), training roads: the confusion matrix at the top 2% of links per update", "",
          f"{test['main|RF']['rows']:,} rows that are not unusual now, {test['main|RF']['onsets']:,} onsets, {n_up} update times "
          f"(5 days x {n_up // 5}). "
          "Worked out from `10_test.json` (hits = recall x onsets; false alarms = false alarms per hour x 80 hours); "
          f"a rule that never alerts is {100 * cm_test['RF']['accuracy_never_alert']:.2f}% accurate.", ""]
lines += md_table(cm_rows(cm_test), CM_HEAD)
r = cm_test["RF"]
lines += ["", f"Per update, the forest's list holds {r['alerts'] / n_up:.1f} links: {r['TP'] / n_up:.1f} hits and "
          f"{r['FP'] / n_up:.1f} false alarms, while {r['FN'] / n_up:.1f} onsets are missed. With the onset rate "
          f"pi = {r['onsets'] / r['rows']:.4f}, recall {r['recall']:.3f} and false positive rate {r['false_positive_rate']:.4f}, "
          "Bayes' rule gives the precision: recall x pi / (recall x pi + FPR x (1 - pi)) = "
          f"{r['recall'] * r['onsets'] / r['rows'] / (r['recall'] * r['onsets'] / r['rows'] + r['false_positive_rate'] * (1 - r['onsets'] / r['rows'])):.3f}.", ""]

# ------------------------------------------------------------------------------------------------ 2. validation week
b = pl.read_parquet(S.PREDS / "val_baselines.parquet")
v = (b.join(pl.read_parquet(S.PREDS / "val_lasso.parquet").select("LinkID", "t", "lasso"), on=["LinkID", "t"])
      .join(pl.read_parquet(S.PREDS / "val_rf.parquet").select("LinkID", "t", "rf_raw"), on=["LinkID", "t"])
      .filter(~pl.col("heldout_road")).sort("LinkID", "t"))
assert_closed(v)
assert v.height == 1_178_466, v.height
t, y = v["t"].to_numpy(), v["y"].to_numpy()
alert = {k: alerts_at_share(t, v[c].to_numpy(), SHARE) for k, c in NAMES.items()}
cm_val = {k: rates(int((a & y).sum()), int((a & ~y).sum()), int((~a & y).sum()), int((~a & ~y).sum())) for k, a in alert.items()}
assert (cm_val["RF"]["TP"], cm_val["RF"]["FP"]) == (5397, 18547), cm_val["RF"]          # 16_classifiers_and_roc.md
assert (cm_val["Lasso"]["TP"], cm_val["Lasso"]["FP"]) == (5266, 18678), cm_val["Lasso"]
out["validation_week"] = {"rows": v.height, "onsets": int(y.sum()), "updates": int(v["t"].n_unique()), "confusion": cm_val}
n_upv = v["t"].n_unique()
lines += ["## 2. Validation week (10-13 Nov), training roads: the same matrix", "",
          f"{v.height:,} rows, {int(y.sum()):,} onsets, {n_upv} updates with rows (the counts equal `16_classifiers_and_roc.md`).", ""]
lines += md_table(cm_rows(cm_val), CM_HEAD) + [""]

# what happened later on each link (the full table also has the rows that are not scored)
full = (pl.scan_parquet(S.FULL).filter((pl.col("split") == "validate") & pl.col("in_population"))
          .select("LinkID", "t", "date", "U", pl.col("info_low").alias("low"), pl.col("info_deficit").alias("deficit"))
          .collect().sort("LinkID", "t"))
assert_closed(full)
ahead = lambda c, k: pl.col(c).shift(-(k // 5)).over("LinkID", "date")      # the value k minutes later, same link and day
full = full.with_columns([ahead("U", k).alias(f"U{k}") for k in (5, 10, 15, 20, 25, 30)]
                         + [ahead("low", k).alias(f"low{k}") for k in (10, 15)] + [ahead("deficit", 15).alias("def15")])
j = v.join(full.drop("date", "U", "low", "deficit"), on=["LinkID", "t"], how="left", maintain_order="left")
# the table's rows end at 21:55, so a value "k minutes later" is unknown for the last updates of a day (kept as no)
known15 = j["U15"].is_not_null().to_numpy()
assert j.height == v.height and (j["U15"].fill_null(False).to_numpy()[known15] == y[known15]).all(), "y must be U 15 minutes later"
log(f"outcome 15 min later known from the day's own rows for {known15.mean():.1%} of the scored rows")
T = lambda c: j[c].fill_null(False).to_numpy()
later, earlier = T("U20") | T("U25") | T("U30"), T("U5") | T("U10")
dip = T("low10") | T("low15")
slower = (j["def15"].fill_null(0.0) >= 1).to_numpy()
CLASSES = ["unusually slow 5 to 15 min after the target time", "unusually slow 5 or 10 min before the target time, over by then",
           "one low reading at the target time or 5 min before (a dip)", "1 to 1.5 bands below normal at the target time",
           "not slower than normal at the target time"]
cls = np.select([later, earlier, dip, slower], [0, 1, 2, 3], default=4)
pairs = (pl.read_parquet(S.WORK / "hop_pairs.parquet").filter(pl.col("dist") <= 500.0).select("LinkID", "other").unique())
u15 = full.select(pl.col("LinkID").alias("other"), "t", pl.col("U15").fill_null(False).alias("oU"))

fa_tab, fa_out = [], {}
for k in ("RF", "Lasso"):
    fa = alert[k] & ~y
    n_fa = int(fa.sum())
    counts = np.bincount(cls[fa], minlength=5)
    rows_fa = j.filter(pl.Series(fa)).select("LinkID", "t")
    near = (rows_fa.join(pairs, on="LinkID", how="inner").join(u15, on=["other", "t"], how="left")
                   .group_by("LinkID", "t").agg(pl.col("oU").fill_null(False).any().alias("near")))
    near = rows_fa.join(near, on=["LinkID", "t"], how="left").with_columns(pl.col("near").fill_null(False))["near"].to_numpy()
    in_time = (cls[fa] <= 1)
    fa_out[k] = {"false_alarms": n_fa, "classes": {c: int(n) for c, n in zip(CLASSES, counts)},
                 "some_slowing_on_the_link": int((cls[fa] <= 3).sum()),                    # classes 1 to 4
                 "neighbour_within_500m_unusual_at_target": int(near.sum()),
                 "unusual_within_15min_or_500m": int((in_time | near).sum()),              # classes 1 and 2, or a neighbour
                 "no_unusual_within_15min_or_500m": int((~in_time & ~near).sum())}
    for c, n in zip(CLASSES, counts):
        fa_tab.append([MODEL_LABEL[k], c, f"{n:,}", f"{n / n_fa:.1%}"])
    some = int((cls[fa] <= 3).sum())
    fa_tab.append([MODEL_LABEL[k], "SOME SLOWING ON THE LINK (the first four classes together)", f"{some:,}", f"{some / n_fa:.1%}"])
    fa_tab.append([MODEL_LABEL[k], "(separately) a link within 500 m was unusually slow at the target time", f"{int(near.sum()):,}", f"{near.mean():.1%}"])
    fa_tab.append([MODEL_LABEL[k], "AN UNUSUAL SLOWDOWN CLOSE BY (the first two classes, or a link within 500 m)", f"{int((in_time | near).sum()):,}", f"{(in_time | near).mean():.1%}"])
out["false_alarms_validation"] = fa_out
lines += ["## 3. What happened after a false alarm (validation week, top 2%)", "",
          "A false alarm is an alert for which the link was not unusually slow 15 min later. The classes are exclusive and "
          "in the order of the script header. We use two summary figures, each with one name:", "",
          "- **some slowing on the link**: the first four classes together (the link itself was slower than normal at or "
          "near the target time);",
          "- **an unusual slowdown close by**: the link itself was unusually slow within 15 min of the target time (the "
          "first two classes), or a link within 500 m was unusually slow at the target time.", ""]
lines += md_table(fa_tab, ["model", "what happened on the link", "false alarms", "share"])
lines += ["", "Notes. (1) In the third class the low reading is never followed or led by a second one. This follows from the "
          "label rule: two low readings in a row make the link unusually slow, and that is a hit or one of the first two "
          f"classes. (2) The table of rows ends at 21:55, so for {1 - known15.mean():.1%} of the scored rows (the last three "
          "updates of a day) the readings after the target time are not in it. There they count as \"no\", so the first "
          "class can only be a little too small. (3) `11_diagnostics.md` (section B) sorts the same "
          f"{fa_out['RF']['false_alarms']:,} false alarms of the forest by the situation at the time of the alert (what the "
          "model saw); this table sorts them by what happened afterwards.", ""]

# by hour of the day (forest and lasso)
hour = v["t"].dt.hour().to_numpy()
by_hour, hrows = {}, []
upd_h = v.group_by(pl.col("t").dt.hour().alias("h")).agg(pl.col("t").n_unique().alias("u")).sort("h")
upd_h = dict(upd_h.iter_rows())
for h in range(6, 22):
    k_ = hour == h
    rec = {"updates": upd_h[h], "rows": int(k_.sum()), "onsets": int(y[k_].sum())}
    for k in ("RF", "Lasso"):
        a = alert[k][k_]
        tp, fp = int((a & y[k_]).sum()), int((a & ~y[k_]).sum())
        rec[k] = {"alerts": tp + fp, "TP": tp, "FP": fp, "precision": tp / max(1, tp + fp), "recall": tp / max(1, rec["onsets"])}
    by_hour[h] = rec
    hrows.append([f"{h:02d}:00", f"{rec['onsets'] / rec['updates']:.1f}", f"{100 * rec['onsets'] / rec['rows']:.2f}%",
                  f"{rec['RF']['alerts'] / rec['updates']:.1f}", f"{rec['RF']['TP'] / rec['updates']:.1f}", f"{rec['RF']['FP'] / rec['updates']:.1f}",
                  f"{rec['RF']['precision']:.1%}", f"{rec['RF']['recall']:.1%}", f"{rec['Lasso']['precision']:.1%}", f"{rec['Lasso']['recall']:.1%}"])
out["by_hour_validation"] = by_hour
lines += ["## 4. By hour of the day (validation week)", "",
          "The hour is the hour of the alert (the update time t); the target time is 15 min later.", ""]
lines += md_table(hrows, ["hour", "onsets per update", "onset rate", "forest: alerts per update", "hits per update", "false alarms per update",
                          "forest precision", "forest recall", "lasso precision", "lasso recall"]) + [""]

# onsets per update, and the limit of any ranking with the same list size
pu = (v.with_columns(pl.Series("a", alert["RF"])).group_by("t")
       .agg(pl.len().alias("n"), pl.col("y").sum().alias("on"), pl.col("a").sum().alias("al"), (pl.col("a") & pl.col("y")).sum().alias("tp")).sort("t"))
on, al = pu["on"].to_numpy(), pu["al"].to_numpy()
best_tp = int(np.minimum(on, al).sum())
lim = {"updates": pu.height, "mean_scored_links": float(pu["n"].mean()), "mean_alerts": float(al.mean()), "mean_onsets": float(on.mean()),
       "median_onsets": float(np.median(on)), "updates_with_no_onset": int((on == 0).sum()),
       "updates_with_fewer_onsets_than_alerts": int((on < al).sum()),
       "updates_with_no_hit": int((pu["tp"] == 0).sum()),
       "best_possible_precision": best_tp / int(al.sum()), "best_possible_recall": best_tp / int(on.sum()),
       "onsets_quantiles": {q: float(np.quantile(on, q)) for q in (0.1, 0.25, 0.5, 0.75, 0.9)}}
out["per_update_validation"] = lim
lines += ["## 5. Onsets per update, and the limit of any list of this size (validation week)", "",
          f"{lim['updates']} updates. Scored links per update: {lim['mean_scored_links']:.0f} on average; the list holds {lim['mean_alerts']:.1f}; "
          f"onsets per update: mean {lim['mean_onsets']:.1f}, median {lim['median_onsets']:.0f} "
          f"(10th to 90th percentile {lim['onsets_quantiles'][0.1]:.0f} to {lim['onsets_quantiles'][0.9]:.0f}).",
          f"- Updates with no onset at all: {lim['updates_with_no_onset']} ({lim['updates_with_no_onset'] / lim['updates']:.1%}).",
          f"- Updates with fewer onsets than list places: {lim['updates_with_fewer_onsets_than_alerts']} ({lim['updates_with_fewer_onsets_than_alerts'] / lim['updates']:.1%}): "
          "there, even a perfect ranking has false alarms.",
          f"- Updates in which the forest's list had no hit: {lim['updates_with_no_hit']} ({lim['updates_with_no_hit'] / lim['updates']:.1%}).",
          f"- The best precision any ranking could reach with this list size: {lim['best_possible_precision']:.1%} "
          f"(recall {lim['best_possible_recall']:.1%}). The forest reaches {cm_val['RF']['precision']:.1%} and {cm_val['RF']['recall']:.1%}.", ""]

# one threshold for the whole week with the same number of alerts
thr_out, trow = {}, []
for k in ("RF", "Lasso"):
    s = v[NAMES[k]].to_numpy()
    n_al = int(alert[k].sum())
    tau = np.sort(s)[::-1][n_al - 1]
    a = s >= tau
    r_ = rates(int((a & y).sum()), int((a & ~y).sum()), int((~a & y).sum()), int((~a & ~y).sum()))
    per = v.with_columns(pl.Series("a", a)).group_by("t").agg(pl.col("a").sum())["a"].to_numpy()
    r_["alerts_per_update"] = {"min": int(per.min()), "median": float(np.median(per)), "p90": float(np.quantile(per, 0.9)), "max": int(per.max()),
                               "updates_without_alert": int((per == 0).sum())}
    thr_out[k] = r_
    for name, rr in (("top 2% of links per update (frozen rule)", cm_val[k]), ("one threshold for the whole week, same number of alerts", r_)):
        trow.append([MODEL_LABEL[k], name, f"{rr['alerts']:,}", f"{rr['TP']:,}", f"{rr['FP']:,}", f"{rr['FN']:,}", f"{rr['precision']:.1%}", f"{rr['recall']:.1%}"])
out["one_threshold_validation"] = thr_out
p_ = thr_out["RF"]["alerts_per_update"]
lines += ["## 6. One threshold instead of a list of fixed size (validation week; not applied to the test week)", ""]
lines += md_table(trow, ["model", "rule", "alerts", "hits", "false alarms", "misses", "precision", "recall"])
gain_hits = thr_out["RF"]["TP"] / cm_val["RF"]["TP"] - 1
cut_fa = 1 - thr_out["RF"]["FP"] / cm_val["RF"]["FP"]
out["one_threshold_validation"]["RF_gain_in_hits"] = gain_hits
out["one_threshold_validation"]["RF_cut_in_false_alarms"] = cut_fa
lines += ["", f"With one threshold the forest's alerts per update range from {p_['min']} to {p_['max']} (median {p_['median']:.0f}, 90th percentile {p_['p90']:.0f}); "
          f"{p_['updates_without_alert']} updates have none. The frozen rule keeps the workload constant; the threshold follows the traffic. "
          f"For the forest the threshold gives {gain_hits:.0%} more hits and {cut_fa:.0%} fewer false alarms.", "",
          "In this table the threshold is set and scored on the same four days, so its gain may be a little optimistic. "
          "The check below sets it on two days and scores it on the other two.", ""]

# (f) the threshold set on 10-11 Nov and scored on 12-13 Nov (added after a review; rule in the header)
day = v["t"].dt.date().to_numpy()
days = [d.astype(object) for d in np.unique(day)]                           # the four validation days, as dates
assert len(days) == 4, days
first, second = np.isin(day, np.unique(day)[:2]), np.isin(day, np.unique(day)[2:])
split_out, srow = {"set_on": [str(d) for d in days[:2]], "scored_on": [str(d) for d in days[2:]]}, []
for k in ("RF", "Lasso"):
    s = v[NAMES[k]].to_numpy()
    tau = np.sort(s[first])[::-1][int(alert[k][first].sum()) - 1]           # as many alerts on days 1-2 as the frozen rule
    cm2 = lambda a: rates(int((a & y & second).sum()), int((a & ~y & second).sum()), int((~a & y & second).sum()), int((~a & ~y & second).sum()))
    split_out[k] = {"top_share": cm2(alert[k]), "threshold": cm2(s >= tau)}
    for name, rr in (("top 2% of links per update (frozen rule)", split_out[k]["top_share"]),
                     (f"one threshold, set on {days[0]:%d} and {days[1]:%d %b}", split_out[k]["threshold"])):
        srow.append([MODEL_LABEL[k], name, f"{rr['alerts']:,}", f"{rr['TP']:,}", f"{rr['FP']:,}", f"{rr['FN']:,}", f"{rr['precision']:.1%}", f"{rr['recall']:.1%}"])
out["one_threshold_split_days_validation"] = split_out
a_, b_ = split_out["RF"]["top_share"], split_out["RF"]["threshold"]
lines += [f"**The same comparison out of sample** (threshold set on {days[0]:%d} and {days[1]:%d %b}, both rules scored on "
          f"{days[2]:%d} and {days[3]:%d %b}):", ""]
lines += md_table(srow, ["model", "rule", "alerts", "hits", "false alarms", "misses", "precision", "recall"])
rate1, rate2 = float(y[first].mean()), float(y[second].mean())
split_out["onset_rate_set_days"], split_out["onset_rate_scored_days"] = rate1, rate2
lines += ["", f"On the two later days the forest's threshold gives {b_['alerts']:,} alerts against {a_['alerts']:,} for the list "
          f"({b_['alerts'] / a_['alerts'] - 1:+.0%}), {b_['TP']:,} hits against {a_['TP']:,} ({b_['TP'] / a_['TP'] - 1:+.0%}) and "
          f"{b_['FP']:,} false alarms against {a_['FP']:,} ({b_['FP'] / a_['FP'] - 1:+.0%}). So out of sample the threshold still "
          f"finds more onsets, with a slightly higher precision ({b_['precision']:.1%} against {a_['precision']:.1%}), but it does "
          f"NOT cut the number of false alarms. The two later days had more onsets ({rate2:.2%} of the rows against {rate1:.2%}), "
          "and a threshold then sends more alerts: it does not fix the workload. (The two later days also have fewer rows, "
          f"{int(second.sum()):,} against {int(first.sum()):,}: our second collector was down from 12 Nov 10:12, see `DATA.md`, "
          "section 6.)", ""]
lines += [
          "**Our choice, and why.** We keep the list of fixed size (the top 2% of the scored links at each update), and we report the "
          "threshold as a comparison only.", "",
          "1. *It follows our proposal and our plan.* The proposal assesses \"precision among the highest-ranked alerts\", so that staff "
          "\"can prioritise a limited number of alerts\". Our plan made this a fixed share of the links at each update "
          "(`docs/PROJECT_PLAN.md`). The proposal does not rule a threshold out.",
          "2. *It was fixed before the test.* The size of the list was set on the validation week and frozen on 25 November "
          "(`results/freeze.json`), before the test week was opened. This comparison was made after the freeze. Changing the rule "
          "after the test week has been scored would not be an honest test, so the test-week results use the frozen rule only.",
          f"3. *It gives a steady workload.* The list holds about the same number of links at every update. A threshold set by a weekly "
          f"number of alerts lets the workload swing between {p_['min']} and {p_['max']} alerts per update.",
          "4. *The other way to set a threshold needs costs.* A threshold can also be set by what a miss and a false alarm cost the "
          "operator (section 4 of `16_classifiers_and_roc.md`). We do not know those costs.", "",
          "What the comparison shows is the price of that choice: in quiet minutes the list holds weak cases, and in busy minutes it "
          "leaves out strong ones. A probability threshold, or a list whose size follows the traffic, is our first recommendation for "
          "a next version.", ""]

# both lists against one list
both = alert["RF"] & alert["Lasso"]
grp = {"on both lists": both, "forest only": alert["RF"] & ~alert["Lasso"], "lasso only": alert["Lasso"] & ~alert["RF"]}
both_out = {n_: {"alerts": int(g.sum()), "hits": int((g & y).sum()), "precision": float((g & y).sum() / max(1, g.sum()))} for n_, g in grp.items()}
both_out["onsets_on_either_list"] = float(((alert["RF"] | alert["Lasso"]) & y).sum() / y.sum())
out["both_lists_validation"] = both_out
lines += ["## 7. Links on both lists (validation week)", ""]
lines += md_table([[n_, f"{g['alerts']:,}", f"{g['hits']:,}", f"{g['precision']:.1%}"] for n_, g in both_out.items() if isinstance(g, dict)],
                  ["alerts", "number", "hits", "precision"])
lines += ["", f"The two lists together find {both_out['onsets_on_either_list']:.1%} of the onsets.", ""]

# ------------------------------------------------------------------------------------------------ figure
fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.2, 3.9), gridspec_kw={"width_ratios": [1.15, 1]})
shares = [fa_out["RF"]["classes"][c] / fa_out["RF"]["false_alarms"] for c in CLASSES]
short = ["unusually slow 5-15 min\nafter the target time", "unusually slow just before,\nover by the target time", "one low reading\n(a short dip)",
         "1 to 1.5 bands\nbelow normal", "not slower\nthan normal"]
ypos = np.arange(len(CLASSES))[::-1]
a1.barh(ypos, [100 * s_ for s_ in shares], height=0.55, color=MODEL_COLOR["RF"])
for yy, s_ in zip(ypos, shares):
    a1.text(100 * s_ + 0.8, yy, f"{100 * s_:.0f}%", va="center", color=INK2)
a1.set_yticks(ypos)
a1.set_yticklabels(short)
a1.set_xlabel("share of the forest's false alarms (%)")
a1.set_title("(a) What happened after a false alarm")
a1.grid(axis="y", visible=False)
hrs = list(range(6, 22))
tp_h = [by_hour[h]["RF"]["TP"] / by_hour[h]["updates"] for h in hrs]
fp_h = [by_hour[h]["RF"]["FP"] / by_hour[h]["updates"] for h in hrs]
a2.bar(hrs, tp_h, width=0.62, color=MODEL_COLOR["RF"], label="hits")
a2.bar(hrs, fp_h, width=0.62, bottom=[x + 0.25 for x in tp_h], color=MUTED, label="false alarms")
a2.set_xticks(hrs[::2])
a2.set_xticklabels([f"{h:02d}:00" for h in hrs[::2]])
a2.set_ylabel("links on the forest's list, per update")
a2.set_title("(b) Hits and false alarms by hour of the day")
a2.legend(loc="upper center", ncol=2, bbox_to_anchor=(0.5, -0.13))
a2.grid(axis="x", visible=False)
fig.tight_layout()
save(fig, "17_false_alarms.png")

save_json("17_error_analysis.json", out)
write_md("17_error_analysis.md", lines)
log("done")
