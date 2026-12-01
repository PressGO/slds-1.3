"""18_design_checks.py - why this way, and would the other way be better? Checks of our design choices (1 Dec).

RULES, FIXED BEFORE THE RUN (1 Dec, before any result of this script was seen):
- Train and validation days only; the test week is not read. No frozen file is changed and nothing is chosen from
  these checks. They answer the questions a reader will ask about choices that were made before the test.
(a) VOTE OR AVERAGE. The course gives two ways to combine the trees of a classification forest: a majority vote of
    the trees' classes, or the average of the trees' class probabilities with a threshold applied afterwards (course
    notes, section 9.4.3). Our forest uses the average. From ONE pass over the 400 trees of the frozen forest we
    compute, for every validation row, the average probability and the share of trees that vote "onset" (a tree votes
    "onset" when more than half of the fit rows in the row's leaf are onsets). Compared on the training roads:
    PR-AUC, the number of different values, the top-2% list, and the plain majority vote used as a yes / no rule.
(b) HOW MANY TREES. PR-AUC of the average of the first 25, 50, 100, 150, 200, 300 and 400 trees of the frozen forest
    (the trees are grown independently, so the first k trees are a forest of k trees).
(c) HOW MUCH OF THE OTHER CLASS. The forest is fitted on every onset and 10% of the other fit rows. The same forest
    (frozen settings, same seed, 150 trees as in tuning) is fitted with 5%, 10%, 20% and 40% of the other rows;
    validation PR-AUC and the time to fit. The four samples are nested (the same random numbers).
(d) THE USUAL THRESHOLD FROM THE ROC CURVE. On the forest's score: the point of the ROC curve with the largest
    (true positive rate - false positive rate), and what it would mean as a list. The threshold 0.5 on the corrected
    probability is the row r = 1 of 16_classifiers_and_roc.md, section 4.

ADDED ON 1 DEC, AFTER THE RESULTS OF (a) TO (d) HAD BEEN SEEN (each rule was written before its part was run):
(e) THE COURSE'S WAY TO SET THE NUMBER OF TREES: use enough trees for the out-of-bag error to settle (notes, 9.4.4 to
    9.4.6). The out-of-bag error of the frozen forest on its own fit rows, by number of trees: a row is predicted
    only by the trees whose bootstrap sample left it out, and the error is the share of rows for which the majority
    vote of those trees is wrong. Each tree's bootstrap sample is drawn again from the tree's seed and checked
    against the tree itself (this uses an internal function of scikit-learn, so it needs the version of
    requirements.lock.txt).
(f) THE TWO MODELS TOGETHER (validation week, saved scores). The links on both top-2% lists, and on either list, each
    against the forest's own list with as many links at every update; and one combined score: the mean of the two
    corrected probabilities, and the mean of their log-odds.
(g) BOOSTED TREES, as a benchmark outside our proposal (like the other course tools in 16). scikit-learn's histogram
    gradient boosting with its default tree size (31 leaves) and learning rate (0.1), on all fit rows. First rule: the
    default leaf (at least 20 rows) and the number of rounds among 100, 200, 400 and 800, by the mean PR-AUC of the
    two forward windows; then fitted on all training rows and scored on the validation week, and once more on the
    forest's own 10% sample, to separate the method from the rows.
    EXTENDED ONCE, after that first result was seen: its best was at the edge of the grid (the fewest rounds) and far
    below the forest, the sign of leaves that are too small for an event of 1%. So, as for the forest's grid in 06,
    the grid was widened on the training-day windows only: leaves of at least 20, 200 or 2,000 rows, and 25 to 800
    rounds. A tie goes to the larger leaf, then to fewer rounds. Both results are reported. Not tuned further; not
    taken to the test week.
(h) HOW MANY ALERTS ARE NEW (validation week, the forest's top-2% list): the links on the list that were not on it
    5 min earlier.

Run (from modelling/, after 07; about 55 min for a first run; the refits of (c) and (g) are kept in
results/tables/18_design_cache.json, and a later run reuses them and takes 2 min):
    systemd-run --user --scope -q -p MemoryMax=14G nice -n 10 python 18_design_checks.py

AI disclosure: drafted with Claude (Anthropic) on 1 Dec 2026; log in AI_USE.md.
"""
from __future__ import annotations

import json
import pickle
import time

import numpy as np
import polars as pl
import sklearn
from joblib import Parallel, delayed
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.ensemble._forest import _generate_sample_indices
from threadpoolctl import threadpool_limits

import settings as S
from common import alerts_at_share, ap, assert_closed, f4, log, md_table, save_json, write_md
from modeldata import fold_frames, forest_score, load_rows, neg_subsample, tree_matrix, with_hist

FRZ = json.loads(S.FREEZE.read_text())
SHARE = FRZ["operating_share"]
PLATT = FRZ["calibration_platt_logit"]
TREE_STEPS = (25, 50, 100, 150, 200, 300, 400)
KEEPS = (0.05, 0.10, 0.20, 0.40)
BOOST = dict(learning_rate=0.1, max_leaf_nodes=31, early_stopping=False, random_state=S.SEED)
LEAVES = (20, 200, 2000)                    # rows per leaf, at least; 20 is scikit-learn's default
ROUNDS = (25, 50, 100, 200, 400, 800)
FIRST = (20, 100)                           # the result of the first rule: default leaf, rounds among 100 to 800
CACHE_P = S.TABLES / "18_design_cache.json"
META = {"sklearn": sklearn.__version__, "seed": S.SEED, "trees_refit": S.RF_TREES_TUNE, "boost": dict(BOOST)}
cache = json.loads(CACHE_P.read_text()) if CACHE_P.exists() else {}
if cache.get("meta") != META:
    cache = {"meta": META, "refits": {}, "boost": {"windows": {}, "final": {}}}
out: dict = {"operating_share": SHARE, "sklearn": sklearn.__version__}
sec: dict[int, list[str]] = {}


def corrected(p_raw, model: str = "RF"):
    """The frozen Platt map: a raw score -> the corrected probability (a number or an array)."""
    a, b = PLATT[model]
    p = np.clip(np.asarray(p_raw, dtype=float), 1e-12, 1 - 1e-12)
    return 1 / (1 + np.exp(-(a + b * np.log(p / (1 - p)))))


def cm(a: np.ndarray, y: np.ndarray) -> dict:
    tp, fp, fn = int((a & y).sum()), int((a & ~y).sum()), int((~a & y).sum())
    return {"alerts": tp + fp, "TP": tp, "FP": fp, "FN": fn, "precision": tp / max(1, tp + fp), "recall": tp / max(1, tp + fn)}


def per_update(a: np.ndarray, t: np.ndarray) -> dict:
    n = pl.DataFrame({"t": t, "a": a}).group_by("t").agg(pl.col("a").sum())["a"].to_numpy()
    return {"mean": float(n.mean()), "min": int(n.min()), "median": float(np.median(n)), "p90": float(np.quantile(n, 0.9)),
            "max": int(n.max()), "updates_without_alert": int((n == 0).sum()), "updates": int(len(n))}


def by_lot(s: np.ndarray, a: np.ndarray, t: np.ndarray) -> float:
    """Share of the list's places that were decided by lot: the lowest score on the list is shared with rows off it."""
    d = pl.DataFrame({"t": t, "s": s, "a": a})
    cut = d.filter(pl.col("a")).group_by("t").agg(pl.col("s").min().alias("cut"))
    g = (d.join(cut, on="t").filter(pl.col("s") == pl.col("cut")).group_by("t")
          .agg(pl.col("a").sum().alias("on"), pl.len().alias("all")))
    return float(g.filter(pl.col("all") > pl.col("on"))["on"].sum() / max(1, int(a.sum())))


def same_size_list(t: np.ndarray, s: np.ndarray, like: np.ndarray) -> np.ndarray:
    """The top links by score s at each update, as many as the list `like` holds at that update (ties by lot, fixed seed)."""
    d = pl.DataFrame({"t": t, "s": s, "tie": np.random.default_rng(S.TIE_SEED).random(len(t)), "i": np.arange(len(t)), "like": like})
    d = (d.with_columns(pl.col("like").sum().over("t").alias("n")).sort(["t", "s", "tie"], descending=[False, True, True])
          .with_columns(pl.int_range(pl.len()).over("t").alias("rank")))
    a = np.zeros(len(t), dtype=bool)
    a[d.filter(pl.col("rank") < pl.col("n"))["i"].to_numpy()] = True
    return a


# ------------------------------------------------------------------------------------------------ rows and model
with open(S.MODELS / "rf.pkl", "rb") as fh:
    saved = pickle.load(fh)
rf, cols, params = saved["model"], saved["cols"], saved["params"]
assert params == FRZ["rf"]["params"] and len(rf.estimators_) == FRZ["rf"]["trees"] == TREE_STEPS[-1]
df = load_rows(h=S.HORIZON)
fit_all = df.filter((pl.col("split") == "train") & ~pl.col("heldout_road"))
val = df.filter(pl.col("split") == "validate")
del df
fit_all, val = with_hist(fit_all, fit_all, lodo=True), with_hist(val, fit_all, lodo=False)
assert_closed(val)
assert_closed(fit_all)
Xv = tree_matrix(val, cols)
main = ~val["heldout_road"].to_numpy()
yv, tv = val["y"].to_numpy(), val["t"].to_numpy()
old = pl.read_parquet(S.PREDS / "val_rf.parquet")
assert old.height == val.height and (old["LinkID"] == val["LinkID"]).all() and (old["t"] == val["t"]).all()
y_m, t_m = yv[main], tv[main]
assert int(main.sum()) == 1_178_466 and int(y_m.sum()) == 13_883
n_upd = int(np.unique(t_m).size)
log(f"validation rows {len(yv):,} (training roads {int(main.sum()):,}); fit rows {fit_all.height:,}")

# ------------------------------------------------------------------------------------------------ (a) and (b)
n_trees = len(rf.estimators_)
sum_p, votes, curve = np.zeros(len(yv)), np.zeros(len(yv), dtype=np.int32), {}
for b0 in range(0, n_trees, 25):
    ps = Parallel(n_jobs=S.RF_JOBS, prefer="threads")(delayed(lambda tr: tr.predict_proba(Xv)[:, 1])(tr)
                                                      for tr in rf.estimators_[b0:b0 + 25])
    for p in ps:
        sum_p += p
        votes += p > 0.5                    # a tie (exactly one half) is "no", as in scikit-learn's own class rule
    k = b0 + 25
    if k in TREE_STEPS:
        curve[k] = ap(y_m, (sum_p / k)[main])
        log(f"   first {k:3d} trees: PR-AUC {curve[k]:.4f}")
avg, vote_share = sum_p / n_trees, votes / n_trees
assert np.abs(avg - old["rf_raw"].to_numpy()).max() < 1e-6, "the average of the trees must be the saved score"
saved_ap = ap(y_m, old["rf_raw"].to_numpy()[main])
assert abs(curve[n_trees] - saved_ap) < 1e-9 and f4(saved_ap) == "0.3482", (curve[n_trees], saved_ap)    # 07_validation.md

a_avg, a_vote = alerts_at_share(t_m, avg[main], SHARE), alerts_at_share(t_m, vote_share[main], SHARE)
c_avg, c_vote = cm(a_avg, y_m), cm(a_vote, y_m)
assert (c_avg["TP"], c_avg["FP"]) == (5397, 18547), c_avg
ours = dict(c_avg, per_update=per_update(a_avg, t_m))
maj, half = votes[main] > n_trees / 2, avg[main] > 0.5
res_a = {
    "trees": n_trees, "rows": int(main.sum()), "onsets": int(y_m.sum()), "updates": n_upd,
    "pr_auc": {"average": curve[n_trees], "vote_share": ap(y_m, vote_share[main])},
    "pr_auc_heldout": {"average": ap(yv[~main], avg[~main]), "vote_share": ap(yv[~main], vote_share[~main])},
    "different_values": {"average": int(np.unique(avg[main]).size), "vote_share": int(np.unique(votes[main]).size)},
    "rows_with_no_vote_at_all": float((votes[main] == 0).mean()), "onsets_with_no_vote_at_all": float((votes[main][y_m] == 0).mean()),
    "top_share_list": {"average": dict(c_avg, places_decided_by_lot=by_lot(avg[main], a_avg, t_m)),
                       "vote_share": dict(c_vote, places_decided_by_lot=by_lot(vote_share[main], a_vote, t_m))},
    "yes_no_rule": {"majority_vote": dict(cm(maj, y_m), per_update=per_update(maj, t_m)),
                    "average_above_half": dict(cm(half, y_m), per_update=per_update(half, t_m))},
    "raw_half_as_corrected_probability": float(corrected(0.5)),
}
out["vote_or_average"] = res_a
v_, w_ = res_a["top_share_list"]["average"], res_a["top_share_list"]["vote_share"]
m_, h_ = res_a["yes_no_rule"]["majority_vote"], res_a["yes_no_rule"]["average_above_half"]
sec[1] = ["## 1. Vote or average (the frozen forest, validation week, training roads)", "",
          f"{res_a['rows']:,} rows, {res_a['onsets']:,} onsets, {n_upd} updates, {n_trees} trees. One pass over the trees gives both "
          "scores (about 20 s for all validation rows on this PC), so neither is faster.", ""]
sec[1] += md_table([
    ["PR-AUC", f4(res_a["pr_auc"]["average"]), f4(res_a["pr_auc"]["vote_share"])],
    ["PR-AUC on AYE + CTE", f4(res_a["pr_auc_heldout"]["average"]), f4(res_a["pr_auc_heldout"]["vote_share"])],
    ["different values of the score", f"{res_a['different_values']['average']:,}", f"{res_a['different_values']['vote_share']:,}"],
    ["top-2% list: hits", f"{v_['TP']:,}", f"{w_['TP']:,}"],
    ["top-2% list: false alarms", f"{v_['FP']:,}", f"{w_['FP']:,}"],
    ["top-2% list: precision / recall", f"{v_['precision']:.1%} / {v_['recall']:.1%}", f"{w_['precision']:.1%} / {w_['recall']:.1%}"],
    ["top-2% list: places decided by lot (equal scores at the cut)", f"{v_['places_decided_by_lot']:.1%}", f"{w_['places_decided_by_lot']:.1%}"],
], ["", "average of the trees' probabilities (ours)", "share of the trees that vote \"onset\""])
sec[1] += ["", f"No tree at all votes \"onset\" for {res_a['rows_with_no_vote_at_all']:.1%} of the rows and for "
           f"{res_a['onsets_with_no_vote_at_all']:.1%} of the onsets: among those rows a vote cannot rank.", "",
           "**The plain majority vote as a yes / no rule** (alert when more than half of the trees vote \"onset\"), next to "
           "\"alert when the average is above one half\":", ""]
sec[1] += md_table([[name, f"{r['alerts']:,}", f"{r['per_update']['mean']:.1f}", f"{r['per_update']['min']} to {r['per_update']['max']}",
                     f"{r['per_update']['updates_without_alert']}", f"{r['TP']:,}", f"{r['FP']:,}", f"{r['precision']:.1%}", f"{r['recall']:.1%}"]
                    for name, r in (("majority vote of the trees", m_), ("average above one half", h_), ("our rule: top 2% of links per update", ours))],
                   ["rule", "alerts", "alerts per update", "lowest to highest", "updates without an alert", "hits", "false alarms", "precision", "recall"])
sec[1] += ["", f"The forest was fitted on every onset and 10% of the other rows, so one half on its own scale is a corrected "
           f"probability of {res_a['raw_half_as_corrected_probability']:.3f}. A majority vote therefore alerts at about the cut that fits a "
           "user for whom a miss costs 10 false alarms (`16_classifiers_and_roc.md`, section 4). That cut comes from how much "
           "we thinned the other class, not from a decision. With more of the other rows kept, the leaves hold more non-onsets, "
           "so we expect the same vote to alert on fewer links (not measured).", ""]

# ------------------------------------------------------------------------------------------------ (d) the ROC point
s_m = avg[main]
order = np.argsort(-s_m, kind="stable")
ys, ss = y_m[order], s_m[order]
tp, fp = np.cumsum(ys), np.cumsum(~ys)
tpr, fpr = tp / tp[-1], fp / fp[-1]
last = np.r_[ss[1:] != ss[:-1], True]                       # a cut can only lie between two different scores
k = int(np.argmax(np.where(last, tpr - fpr, -1.0)))
a_roc = s_m >= ss[k]
roc = dict(cm(a_roc, y_m), per_update=per_update(a_roc, t_m), threshold_raw=float(ss[k]), threshold_corrected=float(corrected(float(ss[k]))),
           true_positive_rate=float(tpr[k]), false_positive_rate=float(fpr[k]), youden_j=float(tpr[k] - fpr[k]))
auc = float(np.trapezoid(np.r_[0, tpr[last]], np.r_[0, fpr[last]]))
out["roc_point"] = dict(roc, roc_auc=auc)
sec[3] = ["## 3. The usual threshold from the ROC curve (the frozen forest, validation week, training roads)", "",
          f"ROC-AUC {auc:.3f}. The point with the largest (true positive rate - false positive rate) is at a corrected probability of "
          f"{roc['threshold_corrected']:.4f}: true positive rate {roc['true_positive_rate']:.1%}, false positive rate {roc['false_positive_rate']:.1%}.", ""]
sec[3] += md_table([[name, f"{r['alerts']:,}", f"{r['per_update']['mean']:.1f}", f"{r['TP']:,}", f"{r['FP']:,}", f"{r['precision']:.1%}", f"{r['recall']:.1%}"]
                    for name, r in (("the ROC point", roc), ("our rule: top 2% of links per update", ours))],
                   ["rule", "alerts", "alerts per update", "hits", "false alarms", "precision", "recall"])
sec[3] += ["", "The ROC curve weighs the two rates equally and does not know that onsets are rare. Its best point finds most onsets, "
           f"but puts {roc['per_update']['mean']:.0f} links on the list at every update, of which {1 - roc['precision']:.0%} are false alarms. "
           "(The threshold is set and scored on the same week; it is an illustration.)", ""]
del a_roc, order, tp, fp, tpr, fpr

# ------------------------------------------------------------------------------------------------ (f) the two models together
la = val.select("LinkID", "t").join(pl.read_parquet(S.PREDS / "val_lasso.parquet").select("LinkID", "t", "lasso"),
                                    on=["LinkID", "t"], how="left", maintain_order="left")
assert la["lasso"].null_count() == 0
s_la = la["lasso"].to_numpy()[main]
a_la = alerts_at_share(t_m, s_la, SHARE)
c_la = cm(a_la, y_m)
assert (c_la["TP"], c_la["FP"]) == (5266, 18678), c_la                       # 16_classifiers_and_roc.md
both, either = a_avg & a_la, a_avg | a_la
p_rf, p_la = corrected(s_m, "RF"), corrected(s_la, "Lasso")
combos = {"mean of the two corrected probabilities": (p_rf + p_la) / 2,
          "mean of the two log-odds": (np.log(p_rf / (1 - p_rf)) + np.log(p_la / (1 - p_la))) / 2}
tog = {"lists": {"forest": c_avg, "lasso": c_la,
                 "both": cm(both, y_m), "forest_alone_same_size_as_both": cm(same_size_list(t_m, s_m, both), y_m),
                 "lasso_alone_same_size_as_both": cm(same_size_list(t_m, s_la, both), y_m),
                 "either": cm(either, y_m), "forest_alone_same_size_as_either": cm(same_size_list(t_m, s_m, either), y_m),
                 "lasso_alone_same_size_as_either": cm(same_size_list(t_m, s_la, either), y_m)},
       "one_score": {"forest": {"pr_auc": curve[n_trees], "top_share_list": c_avg}, "lasso": {"pr_auc": ap(y_m, s_la), "top_share_list": c_la}}}
for name, s in combos.items():
    tog["one_score"][name] = {"pr_auc": ap(y_m, s), "top_share_list": cm(alerts_at_share(t_m, s, SHARE), y_m)}
out["two_models_together"] = tog
L_ = tog["lists"]
sec[5] = ["## 5. The two models together (validation week, training roads; saved scores)", "",
          "**Lists.** \"Same size\" means: the model's own top links, as many at every update as the list above it.", ""]
sec[5] += md_table([[name, f"{r['alerts']:,}", f"{r['alerts'] / n_upd:.1f}", f"{r['TP']:,}", f"{r['precision']:.1%}", f"{r['recall']:.1%}"] for name, r in (
    ("forest, top 2%", L_["forest"]), ("lasso, top 2%", L_["lasso"]),
    ("links on BOTH lists", L_["both"]), ("forest alone, same size", L_["forest_alone_same_size_as_both"]), ("lasso alone, same size", L_["lasso_alone_same_size_as_both"]),
    ("links on EITHER list", L_["either"]), ("forest alone, same size", L_["forest_alone_same_size_as_either"]), ("lasso alone, same size", L_["lasso_alone_same_size_as_either"]))],
    ["list", "alerts", "alerts per update", "hits", "precision", "recall"])
sec[5] += ["", "A link that both models name is right more often, but only because that list is shorter: the forest's own list of the same "
           "size does as well. Agreement marks the top of the forest's list; it adds nothing to it.", "",
           "**One score from both models.** The corrected probabilities come from maps fitted on this same week.", ""]
sec[5] += md_table([[name, f4(r["pr_auc"]), f"{r['top_share_list']['TP']:,}", f"{r['top_share_list']['precision']:.1%}", f"{r['top_share_list']['recall']:.1%}"]
                    for name, r in tog["one_score"].items()], ["score", "PR-AUC", "hits at the top 2%", "precision", "recall"])
mean_p = tog["one_score"]["mean of the two corrected probabilities"]
sec[5] += ["", f"The mean of the two probabilities gains {mean_p['pr_auc'] - curve[n_trees]:+.4f} of PR-AUC over the forest alone and "
           f"{mean_p['top_share_list']['TP'] - c_avg['TP']:+,} hits at the top 2%. The gain is small, and the maps were fitted on this same week, "
           "so it is an indication and not a tested result. Like boosting, a combined score is outside our proposal: a check, and nothing is chosen from it.", ""]

# ------------------------------------------------------------------------------------------------ (h) how many alerts are new
link_m = val["LinkID"].to_numpy()[main]


def new_alerts(a: np.ndarray) -> dict:
    d = pl.DataFrame({"LinkID": link_m, "t": t_m, "a": a, "y": y_m}).filter(pl.col("a"))
    before = d.select("LinkID", (pl.col("t") + pl.duration(minutes=5)).alias("t"), pl.lit(True).alias("before"))
    d = d.join(before, on=["LinkID", "t"], how="left").with_columns(pl.col("before").fill_null(False))
    new, rep = d.filter(~pl.col("before")), d.filter(pl.col("before"))
    return {"alerts": d.height, "links_on_the_list_per_update": d.height / n_upd, "already_on_the_list_5_min_before": rep.height,
            "new": new.height, "new_per_update": new.height / n_upd, "new_per_hour": new.height / (n_upd / 12),
            "precision": float(d["y"].mean()), "precision_new": float(new["y"].mean()), "precision_repeated": float(rep["y"].mean())}


fresh = {f"{sh:g}": new_alerts(a_avg if sh == SHARE else alerts_at_share(t_m, s_m, sh)) for sh in (0.0025, 0.005, 0.01, SHARE)}
assert fresh[f"{SHARE:g}"]["alerts"] == c_avg["alerts"]
out["new_alerts"] = fresh
sec[7] = ["## 7. How many alerts are new (validation week, the forest's list at four sizes)", "",
          "A link is \"new\" when it was not on the list 5 min earlier. Per hour: over the 1,909 links of the training roads.", ""]
sec[7] += md_table([[f"{100 * float(sh):g}%", f"{r['links_on_the_list_per_update']:.1f}", f"{r['new_per_update']:.1f}",
                     f"{r['new_per_hour']:.0f}", f"{r['precision']:.1%}", f"{r['precision_new']:.1%}", f"{r['precision_repeated']:.1%}"] for sh, r in fresh.items()],
                   ["share of links on the list", "links on the list per update", "new links per update", "new links per hour",
                    "right, all links on the list", "right, new links", "right, links that stay"]) + [""]

# ------------------------------------------------------------------------------------------------ (g) boosted trees: the grid
todo = [leaf for leaf in LEAVES if str(leaf) not in cache["boost"]["windows"]]
if todo:
    frames = []
    for fit, chk in fold_frames(fit_all):
        fit, chk = with_hist(fit, fit, lodo=True), with_hist(chk, fit, lodo=False)        # HIST again inside the window
        frames.append((tree_matrix(fit, cols), fit["y"].to_numpy(), tree_matrix(chk, cols), chk["y"].to_numpy()))
    for leaf in todo:
        wins = []
        for X1, y1, X2, y2 in frames:
            t0 = time.perf_counter()
            with threadpool_limits(limits=S.RF_JOBS, user_api="openmp"):
                gb = HistGradientBoostingClassifier(max_iter=ROUNDS[-1], min_samples_leaf=leaf, **BOOST).fit(X1, y1)
                aps = {i: ap(y2, p[:, 1]) for i, p in enumerate(gb.staged_predict_proba(X2), 1) if i in ROUNDS}
            wins.append({"fit_rows": len(y1), "check_rows": len(y2), "seconds": time.perf_counter() - t0, "pr_auc": {str(i): v for i, v in aps.items()}})
            log(f"   boosting, leaf {leaf:5d}, window of {len(y1):,} fit rows: " + ", ".join(f"{i}: {v:.4f}" for i, v in aps.items()))
            del gb
        cache["boost"]["windows"][str(leaf)] = wins
        CACHE_P.write_text(json.dumps(cache, indent=1))
    del frames
grid = {(leaf, i): float(np.mean([w["pr_auc"][str(i)] for w in cache["boost"]["windows"][str(leaf)]])) for leaf in LEAVES for i in ROUNDS}
best = max(grid, key=lambda k: (round(grid[k], 4), k[0], -k[1]))              # a tie at 4 decimals: the larger leaf, then fewer rounds
first_best = max((k for k in grid if k[0] == FIRST[0] and k[1] >= FIRST[1]), key=lambda k: (round(grid[k], 4), -k[1]))
assert first_best == FIRST, first_best

# ------------------------------------------------------------------------------------------------ (c) the other class
X, y = tree_matrix(fit_all, cols), fit_all["y"].to_numpy()
del fit_all
thin, rows_c = {}, []
for keep in KEEPS:
    key = f"{keep:.2f}"
    if key not in cache["refits"]:
        idx = neg_subsample(y, keep, S.SEED)
        t0 = time.perf_counter()
        m = RandomForestClassifier(n_estimators=S.RF_TREES_TUNE, n_jobs=S.RF_JOBS, random_state=S.SEED, **params).fit(X[idx], y[idx])
        fit_s = time.perf_counter() - t0
        s = forest_score(m, Xv)
        leaves = int(np.mean([e.get_n_leaves() for e in m.estimators_]))
        del m
        cache["refits"][key] = {"fit_rows": int(len(idx)), "other_rows": int((~y[idx]).sum()), "onsets": int(y[idx].sum()), "seconds_to_fit": fit_s,
                                "leaves_per_tree": leaves, "pr_auc": ap(y_m, s[main]), "pr_auc_heldout": ap(yv[~main], s[~main]),
                                "top_share_list": cm(alerts_at_share(t_m, s[main], SHARE), y_m)}
        CACHE_P.write_text(json.dumps(cache, indent=1))
    r = thin[key] = cache["refits"][key]
    c = r["top_share_list"]
    log(f"   keep {keep:.0%}: {r['fit_rows']:,} fit rows, {r['seconds_to_fit']:.0f} s, PR-AUC {r['pr_auc']:.4f}")
    rows_c.append([f"{keep:.0%}" + (" (frozen)" if keep == S.RF_NEG_KEEP else ""), f"{r['fit_rows']:,}", f"{r['seconds_to_fit'] / 60:.0f}", f"{r['leaves_per_tree']:,}",
                   f4(r["pr_auc"]), f4(r["pr_auc_heldout"]), f"{c['TP']:,}", f"{c['precision']:.1%} / {c['recall']:.1%}"])
same = abs(thin[f"{S.RF_NEG_KEEP:.2f}"]["pr_auc"] - curve[S.RF_TREES_TUNE])
assert same < 2e-3, same                                    # 10% with 150 trees is the first 150 trees of the frozen forest
out["other_class_kept"] = dict(thin, difference_to_the_first_150_trees_of_the_frozen_forest=same)
t10, t20 = thin["0.10"]["seconds_to_fit"], thin["0.20"]["seconds_to_fit"]
out["same_time"] = {"minutes_400_trees_on_10pct_by_proportion": t10 * n_trees / S.RF_TREES_TUNE / 60, "minutes_150_trees_on_20pct": t20 / 60,
                    "pr_auc_400_trees_on_10pct": curve[n_trees], "pr_auc_150_trees_on_20pct": thin["0.20"]["pr_auc"]}
sec[4] = ["## 4. How much of the other class to keep (new fits; 150 trees; frozen settings; validation week)", "",
          f"Every onset of the fit rows is kept ({thin['0.10']['onsets']:,}). The samples are nested. Fitting time is on this PC "
          f"({S.RF_JOBS} threads). The 10% fit with 150 trees differs from the first 150 trees of the frozen forest by {same:.4f}.", ""]
sec[4] += md_table(rows_c, ["other rows kept", "fit rows", "minutes to fit", "leaves per tree", "PR-AUC, training roads", "PR-AUC, AYE + CTE",
                            "hits at the top 2%", "precision / recall at the top 2%"])
sec[4] += ["", f"Trees are grown one by one, so the time grows with their number: 400 trees on 10% of the other rows take about "
           f"{t10 * n_trees / S.RF_TREES_TUNE / 60:.0f} min, and 150 trees on 20% take {t20 / 60:.0f} min. For about the same time, fewer trees on more "
           f"rows score higher: {f4(thin['0.20']['pr_auc'])} against {f4(curve[n_trees])} for the frozen forest (section 2). "
           f"On the list the difference hardly shows: from 10% to 40% of the other rows, the hits at the top 2% go from "
           f"{thin['0.10']['top_share_list']['TP']:,} to {thin['0.40']['top_share_list']['TP']:,} and the precision from "
           f"{thin['0.10']['top_share_list']['precision']:.1%} to {thin['0.40']['top_share_list']['precision']:.1%}.", ""]

# ------------------------------------------------------------------------------------------------ (e) the out-of-bag error by trees
idx10 = neg_subsample(y, S.RF_NEG_KEEP, S.SEED)
Xf, yf = X[idx10], y[idx10]
n_fit = len(idx10)
o_sum, o_cnt, o_vote, oob = np.zeros(n_fit), np.zeros(n_fit, dtype=np.int32), np.zeros(n_fit, dtype=np.int32), {}
for k, tree in enumerate(rf.estimators_, 1):
    smp = _generate_sample_indices(tree.random_state, n_fit, n_fit, None)
    root = tree.tree_.value[0][0]
    assert abs(float(yf[smp].mean()) - float(root[1] / root.sum())) < 1e-9, "not this tree's bootstrap sample"
    left_out = np.flatnonzero(np.bincount(smp, minlength=n_fit) == 0)
    p = tree.predict_proba(Xf[left_out])[:, 1]
    o_sum[left_out] += p
    o_cnt[left_out] += 1
    o_vote[left_out] += p > 0.5
    if k in TREE_STEPS:
        has = o_cnt > 0
        oob[k] = {"rows_with_an_out_of_bag_tree": float(has.mean()),
                  "error_majority_vote": float(((o_vote[has] > o_cnt[has] / 2) != yf[has]).mean()),
                  "error_average_above_half": float(((o_sum[has] / o_cnt[has] > 0.5) != yf[has]).mean()),
                  "pr_auc": ap(yf[has], o_sum[has] / o_cnt[has])}
        log(f"   out of bag, first {k:3d} trees: error {oob[k]['error_majority_vote']:.4%}, PR-AUC {oob[k]['pr_auc']:.4f}")
out["trees"] = {str(k): {"validation_pr_auc": curve[k], **oob[k]} for k in TREE_STEPS}
out["trees_fit_rows"] = {"rows": n_fit, "onsets": int(yf.sum()), "error_of_always_no": float(yf.mean())}
sec[2] = ["## 2. How many trees (the frozen forest)", "",
          "The course's way: use enough trees for the out-of-bag error to settle. Out of bag: each of the forest's own "
          f"{n_fit:,} fit rows is predicted only by the trees that did not have it in their bootstrap sample; the error is the share of rows "
          f"for which the majority vote of those trees is wrong (answering \"no\" for every row gives {yf.mean():.2%} on these thinned rows). "
          "Next to it, the forward check: PR-AUC on the validation week, training roads.", ""]
sec[2] += md_table([[k, f"{oob[k]['error_majority_vote']:.2%}", f4(oob[k]["pr_auc"]), f4(curve[k]), f"{curve[k] - curve[n_trees]:+.4f}"] for k in TREE_STEPS],
                   ["first trees", "out-of-bag error", "out-of-bag PR-AUC", "validation PR-AUC", "against all 400"])
sec[2] += ["", f"Both curves are flat from about 150 trees: from 150 to 400 trees the out-of-bag error moves from "
           f"{oob[150]['error_majority_vote']:.2%} to {oob[400]['error_majority_vote']:.2%} and the validation PR-AUC from {f4(curve[150])} to {f4(curve[400])}.", ""]
del Xf

# ------------------------------------------------------------------------------------------------ (g) boosted trees: the fits
samples = (("all_fit_rows", np.arange(len(y))), ("the_forests_10pct_sample", idx10))
for leaf, rounds in dict.fromkeys((FIRST, best)):
    key = f"{leaf}|{rounds}"
    if key not in cache["boost"]["final"]:
        fin = {}
        for name, rows in samples:
            t0 = time.perf_counter()
            with threadpool_limits(limits=S.RF_JOBS, user_api="openmp"):
                gb = HistGradientBoostingClassifier(max_iter=rounds, min_samples_leaf=leaf, **BOOST).fit(X[rows], y[rows])
                s = gb.predict_proba(Xv)[:, 1]
            fin[name] = {"fit_rows": int(len(rows)), "rounds": rounds, "leaf": leaf, "seconds_to_fit": time.perf_counter() - t0, "pr_auc": ap(y_m, s[main]),
                         "pr_auc_heldout": ap(yv[~main], s[~main]), "top_share_list": cm(alerts_at_share(t_m, s[main], SHARE), y_m)}
            log(f"   boosting, leaf {leaf}, {rounds} rounds, {name}: {len(rows):,} fit rows, {fin[name]['seconds_to_fit']:.0f} s, PR-AUC {fin[name]['pr_auc']:.4f}")
            del gb
        cache["boost"]["final"][key] = fin
        CACHE_P.write_text(json.dumps(cache, indent=1))
f_first, f_best = cache["boost"]["final"][f"{FIRST[0]}|{FIRST[1]}"], cache["boost"]["final"][f"{best[0]}|{best[1]}"]
out["boosted_trees"] = {"settings": {k: v for k, v in BOOST.items() if k != "random_state"}, "leaves_tried": list(LEAVES), "rounds_tried": list(ROUNDS),
                        "windows": cache["boost"]["windows"], "mean_of_the_two_windows": {f"{l}|{i}": v for (l, i), v in grid.items()},
                        "first_rule": {"leaf": FIRST[0], "rounds": FIRST[1], "validation": f_first},
                        "chosen": {"leaf": best[0], "rounds": best[1], "validation": f_best}}
sec[6] = ["## 6. Boosted trees as a benchmark (not in our proposal)", "",
          "scikit-learn's histogram gradient boosting with its default tree size (31 leaves) and learning rate (0.1), the same 96 inputs, "
          "all fit rows. Mean PR-AUC of the two forward windows inside the training days, by the smallest leaf and the number of rounds "
          f"(the forest scores 0.3712 on the same windows, `06_random_forest.md`):", ""]
sec[6] += md_table([[f"{leaf:,}" + (" (default)" if leaf == 20 else "")] + [("**" + f4(grid[(leaf, i)]) + "**") if (leaf, i) == best else f4(grid[(leaf, i)]) for i in ROUNDS]
                    for leaf in LEAVES], ["rows per leaf, at least"] + [f"{i} rounds" for i in ROUNDS])
sec[6] += ["", f"The first rule (default leaf, 100 to 800 rounds) had its best at its edge: {FIRST[1]} rounds, {f4(grid[FIRST])}. More rounds made it worse, "
           "the sign of leaves that are too small for an event of 1%. The grid was therefore extended once, on these windows only. "
           f"Chosen: at least {best[0]:,} rows per leaf, {best[1]} rounds."
           + (" This is again at the edge of the grid (the largest leaf), so a larger leaf might score higher; the grid was not widened a second time."
              if best[0] == LEAVES[-1] else "") + " Validation week:", ""]
sec[6] += md_table([[name, f"{r['fit_rows']:,}", f4(r["pr_auc"]), r["held"], f"{r['top_share_list']['TP']:,}",
                     f"{r['top_share_list']['precision']:.1%} / {r['top_share_list']['recall']:.1%}"] for name, r in (
    (f"boosted trees, chosen setting, all fit rows", dict(f_best["all_fit_rows"], held=f4(f_best["all_fit_rows"]["pr_auc_heldout"]))),
    (f"boosted trees, chosen setting, the forest's own 10% sample", dict(f_best["the_forests_10pct_sample"], held=f4(f_best["the_forests_10pct_sample"]["pr_auc_heldout"]))),
    (f"boosted trees, first rule (default leaf, {FIRST[1]} rounds), all fit rows", dict(f_first["all_fit_rows"], held=f4(f_first["all_fit_rows"]["pr_auc_heldout"]))),
    (f"boosted trees, first rule, the forest's own 10% sample", dict(f_first["the_forests_10pct_sample"], held=f4(f_first["the_forests_10pct_sample"]["pr_auc_heldout"]))),
    ("random forest (frozen; 10% sample, 400 trees)", {"fit_rows": n_fit, "pr_auc": curve[n_trees], "held": f4(res_a["pr_auc_heldout"]["average"]), "top_share_list": c_avg}),
    ("lasso (frozen; all fit rows)", {"fit_rows": len(y), "pr_auc": ap(y_m, s_la), "held": "0.3004", "top_share_list": c_la}))],
    ["model", "fit rows", "PR-AUC, training roads", "PR-AUC, AYE + CTE", "hits at the top 2%", "precision / recall at the top 2%"])
side = lambda v: "a little above it" if v > curve[n_trees] else "a little below it"
sec[6] += ["", f"With the chosen setting, boosting is about as good as the forest: {side(f_best['all_fit_rows']['pr_auc'])} when fitted on all rows "
           f"({f4(f_best['all_fit_rows']['pr_auc'])} against {f4(curve[n_trees])}), and {side(f_best['the_forests_10pct_sample']['pr_auc'])} on the forest's own sample "
           f"({f4(f_best['the_forests_10pct_sample']['pr_auc'])}). A benchmark outside our plan: tuned only on the leaf size and the number of rounds, "
           "and not taken to the test week. (The lasso's 0.3004 on AYE + CTE is from `07_validation.md`.)", ""]

head = ["# Why this way, and would the other way be better? Checks of our design choices (1 Dec)", "",
        "Rules fixed in the script header before each part was run. Train and validation days only; the test week is not read. "
        "No frozen file is changed and nothing was chosen from these checks.", ""]
save_json("18_design_checks.json", out)
write_md("18_design_checks.md", head + [l for k in sorted(sec) for l in sec[k]])
log("done")
