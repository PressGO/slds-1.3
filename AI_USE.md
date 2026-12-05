# AI use

Required by the project brief (section 5). This is a short summary of how we used AI tools in this project.

## Tool

Claude (Anthropic), an AI assistant, from 10 October to 5 December 2026. We used it first in the claude.ai chat
(10 to 15 October) and then as Claude Code, an AI coding assistant that works inside our project folder on the
team's Linux PC. It worked from our instructions.

## What we used it for

| Area | Use |
|---|---|
| Planning | Reading the course documents and the rubric; a project plan; checking our plan against the submitted proposal |
| Data collection | Drafting the collector that fetched LTA speed bands day and night, its alerts, and the nightly backup of the raw files |
| Data processing | Drafting the scripts that build and check the model tables (`analysis/`) |
| Modelling | Drafting the scripts for the baselines, the lasso logistic regression, the random forest, the validation, the freeze, the test run and the supporting checks (`modelling/`) |
| Notebooks and figures | Drafting the notebooks (`notebooks/`); all figures are drawn by code, none is AI-generated |
| Writing | Drafting the proposal, the documentation (`README.md`, `DATA.md`, `docs/`) and a first version of the report, which we edited |
| Checking | Reviews of the code, the results and the report by a second AI session; start-to-end runs of the whole package on a fresh copy of the repository |
| Presentation | A live monitor that runs the two frozen models on LTA's live data (not part of this repository) |

## What is ours

The question, the target, the split, the baselines, the two models, the metrics and the freeze were decided by us.
They are fixed in our proposal and in `docs/DECISIONS.md`. The tool proposed some settings of the data build (for
example, for how long a missing update is reused); we accepted them.

## How we checked the output

- Every script was run on our PC on our instructions, mostly by the tool itself, and we read the results before we
  used them.
- 25 unit tests, and 114 checks inside the data build, which stops at the first failure.
- A separate script that recomputes sample rows from the raw files in a different way (also drafted with the tool).
- Ten leakage checks, and a freeze of all settings before the test week was opened.
- Start-to-end runs on a fresh copy of the repository (28-29 November and 4 December 2026, `docs/REPRODUCE.md`):
  the main result tables came out the same.

No personal data was given to the tool. The API keys are kept in a local file on our PC that is not in this
repository. We remain responsible for the work.
