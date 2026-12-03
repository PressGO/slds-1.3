# Recurring or unusual? Early warning of abnormal slowdowns on Singapore expressways

42.510 Statistical Learning for Data Science (SUTD, 2026), catalog topic 1.3.
Team: Aveline, Liam, Juan Peng, Ronnie

**Question.** For traffic-operations staff: can recent speeds on an expressway link and its neighbouring links,
together with rainfall and time of day, predict whether that link will have an unusual slowdown 15 minutes later?

**Answer.** Yes, partly. On the test week (16-20 Nov 2026, settings frozen before it was opened; the table is its one
reported run):

| Score | PR-AUC, roads used for training | PR-AUC, two expressways never trained on |
|---|---|---|
| Time-of-week rate (baseline) | 0.081 | 0.025 |
| Last observation (baseline) | 0.164 | 0.162 |
| Lasso logistic regression | 0.370 | 0.326 |
| **Random forest** | **0.390** (95% interval 0.378-0.409) | **0.367** |

The models say well where a slowdown that has started will spread. They rarely foresee one that starts on a clear
road. A score that only guesses would reach 0.0125.

Two things to know about these numbers. The interval comes from 5 test days only (whole days are resampled), so
it is rough. The test week was read three times, and `results/TEST_OPENED.log` lists all three: the run reported
here, and two later looks from which nothing was chosen and nothing is reported (a read-only curve, and an
exploratory forest refitted on the 20 training and validation days with extra inputs).

## Start here

| To see | Open |
|---|---|
| The results in one place | `notebooks/part4_summary.ipynb` |
| 1. How the data were collected and built | `notebooks/part1_data_collection_and_transformation.ipynb` |
| 2. Exploration and the inputs we built | `notebooks/part2_eda_and_feature_engineering.ipynb` |
| 3. The models, from tuning to the test week | `notebooks/part3_models.ipynb` |

The notebooks are saved with their outputs, so they can be read here without running anything.

## Folders

| Folder | What is in it |
|---|---|
| `notebooks/` | the four walk-through notebooks, in order; `03_visuals.ipynb` (maps of the raw data); `collector/` (the two notebooks we used to watch the collectors) |
| `analysis/` | the collector, its health check and nightly backup, and the code that turns the raw files into the model tables |
| `modelling/` | the models as numbered scripts, `01_eda.py` to `18_design_checks.py`; `first_version/` holds the team's first model script |
| `results/` | the result tables, the record of the frozen settings, the test-week log |
| `figures/` | every figure, made by code |
| `docs/` | how to reproduce, the data rules, the build record, the project plan |

## Run it

The whole project is in Python (3.10 or newer).

1. `./setup_env.sh` (Linux, macOS) or `setup_env.bat` (Windows) makes `.venv` from `requirements.txt`.
2. Get the data (see "Data" below).
3. Run the model scripts once: `modelling/run_all.sh` (about 2 hours, 14 GB of memory; Linux). The notebooks
   compare themselves with what these scripts save. On another system, run the same scripts in the same order.
4. Open the notebooks in `notebooks/` in order and run all cells. Parts 1, 2 and 4 take a few minutes each; Part 3
   takes about 40 minutes. Part 1 also needs the raw files.

The same steps as scripts, the test-week rules and every file are described in **`docs/REPRODUCE.md`**.

## Data

- **Model tables:** two zip files on the Releases page of this repository (release `data-v4`), with checksums.
  They hold the data after the raw files are cleaned and before the inputs of Part 2 are added.
  - `data_processed_v4.zip` (214 MB): the training and validation sets, in `data_processed/model/train.parquet`
    (the column `split` says which). Unzip it in the project folder.
  - `test_week_build.zip` (248 MB): the same build with the test set, `model/test.parquet` (16 to 20 Nov).
    Unzip it into `work/data_build/`. It is only needed to run the test week again.
- **Raw files (about 9 GB):** archived on Google Drive. LTA serves only the current state, so they cannot be
  downloaded again from LTA. The folder is shared by link (view only); the link is given to the instructor with the report.
- **What the data are and how they were built:** `DATA.md`.

Contains information from LTA DataMall (Traffic Speed Bands, Traffic Incidents, VMS/EMAS, Estimated Travel Times,
Approved Road Works, Planned Road Openings), accessed from 13 Oct 2026, and from NEA rainfall and MOM public holiday
data accessed from data.gov.sg, which are made available under the terms of the Singapore Open Data Licence version
1.0 (https://data.gov.sg/open-data-licence).

## More

- `DATA.md`: the data sheet (sources, licence, unit, rules, checks, limitations)
- `docs/DECISIONS.md`: the dated decisions
- `AI_USE.md`: how AI tools were used and how the output was checked
- `docs/CONTRIBUTIONS.md`: who did what [TEAM: to fill in]

The report is submitted separately and is not in this repository.
