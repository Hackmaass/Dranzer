# Agent 3 work: handoff for complaint data and the second-opinion model

Written on 26 December 2026. The finale starts on 29 December at 9 PM and ends on 31 December at 9 AM.
The previous session was stopped halfway: the test set and the router measurement are done, the model is not started.

## Start here

Open Claude Code in `C:\Users\athar\Projects\Takrarsathi` and paste this:

```text
You are Agent 3 on Takrarsathi. Read docs/AGENT_3_HANDOFF.md and docs/harness/CONTRACT.md. Run git status and
git worktree list first. Other sessions have uncommitted work here: leave it alone. Work only in backend/ml
and docs, alone, no subagents. Then continue from "What to do next".
```

## The owner's request

> Work only in backend/ml and docs. Check hackfusion.in for rules on outside data and training. Find public complaint
> data; show me source, licence and privacy risk. Build a locked test set of 1,000 unseen complaints: Marathi, Hindi,
> English, mixed, unclear, sensitive. Measure the current router and list every missed sensitive case. Train a small CPU
> classifier on separate data, never the test set. Keep it off by default, as a second opinion only. Keep data and
> models out of git. Write docs/DATA_SOURCES.md and docs/MODEL_REPORT.md, including failures and recommended backend
> changes.

| Part | State |
|---|---|
| Contest rules checked | Done, findings below |
| Public data found | Done, findings below; `DATA_SOURCES.md` not written |
| Locked test set | Done |
| Router measured, missed cases listed | Done; the list is in a local file, not yet in a report |
| Classifier | **Not started.** Only the training phrases exist |
| `MODEL_REPORT.md` | Not written |

## Files

`01_Source_Code/Backend/ml/` in the main folder is this work. That answers question 2 in Agent 2's handoff (`docs/agent2.md` on
`lane/ml`). That lane has no ML code, so there is nothing to merge from it, but do not start the same task there.

| File in `01_Source_Code/Backend/ml/` | What it is |
|---|---|
| `build_test_set.py` | Builds and locks the test set. Refuses to run again once locked |
| `test_set.lock.json` | Row counts and SHA-256 of the test set |
| `evaluate.py` | Checks the hash, then scores the router. `--model` needs `second_opinion.py`, **which does not exist yet** |
| `.gitignore` | Ignores `01_Source_Code/Other_Files/data/` and `models/` |
| `01_Source_Code/Other_Files/data/test/locked_test_set.jsonl` | The 1,000 complaints. The other files in `01_Source_Code/Other_Files/data/test/` are its sources |
| `01_Source_Code/Other_Files/data/train/phrasebook.txt` | 237 training phrases, frozen before the test set was written |
| `01_Source_Code/Other_Files/data/raw/` | Three downloaded datasets |
| `01_Source_Code/Other_Files/data/results/latest.json` | Router results, with every missed, wrong-desk and over-held case |

- **None of `01_Source_Code/Backend/ml/` is committed.** Git also ignores `01_Source_Code/Other_Files/data/`, so that folder exists only on this laptop. If it is
  lost, the test set is lost. Back it up outside git.
- SHA-256, test set: `f1c12d48cc3996d7ec80a93de27fffdab009a14e748c30942d96353420a53a24`
- SHA-256, phrasebook: `4f57b91637625123605bac5035b620c643530ce757aea70981375af087a72c23`

## Contest rules

Checked on 26 December: home page, FAQ, problem statement and the dataset guide PDF.

- No rule found that allows or bans outside data or training. No public rulebook link was found. **Ask the organisers.**
- FAQ on ChatGPT: "Yes. You may use open-source tools, but make sure you understand your solution and approach."
- The supplied data "will NOT be used" in judging. Judges use "fresh, unseen evaluation scenarios".
- The guide says the supplied data is for a prototype, "not to train or validate a production government decision system".

## Public data

| Source | Licence shown | Contents | Privacy risk | Use |
|---|---|---|---|---|
| [CivicAssist](https://huggingface.co/datasets/CivicAssist-AI/multilingual-civic-complaints) | CC BY 4.0 | 1,903 short complaints: English, Hindi, mixed, Telugu. Origin not stated; many look templated | Low | **Test only.** 223 rows used. Never train on it |
| [Nandi](https://huggingface.co/datasets/LatentAILabs/nandi-grievance-synthetic) | Apache 2.0 | About 119,000 synthetic complaints, 8,019 of them Marathi training rows. Mostly banks, insurance, central services | Low | Training: roads, health, ration, certificates, "not a complaint" |
| [Public Grievance](https://huggingface.co/datasets/hackermango/Public_Grievance_Dataset) | MIT | 12,500 English rows. Origin not stated; reads as templated | Low | Training, optional |
| [Citizen Grievance, Kaggle](https://www.kaggle.com/datasets/abhisheksingh016/citizen-grievance-dataset) | CC0 | About 3,000 synthetic Hindi, Hinglish and English rows | Low | **Do not train on it:** its wording closely matches CivicAssist rows in the test set |
| [CivicNLP-608](https://ieee-dataport.org/documents/bilingual-civic-complaint-classification-dataset-english-and-marathi-public-service) | Creative Commons Attribution | 608 rows, half Marathi | Not checked | Not downloaded. Worth a look for Marathi |
| [Bengaluru grievances](https://github.com/Vonter/bbmp-citizen-grievances) | ODbL there, "Public Domain" on [OpenCity](https://data.opencity.in/dataset/bbmp-grievances-data) | 1.3 million real records, but no citizen complaint text | **High:** staff names, and 16,000 staff remarks contain something shaped like a mobile number | Do not use. The temporary copy was deleted |
| [L3Cube Marathi sets](https://github.com/l3cube-pune/MarathiNLP) | CC BY-NC-SA 4.0 | Marathi tweets labelled for hate speech | Medium: real people's posts | Do not use: non-commercial |

No public set of real Marathi complaints with sensitive labels was found.
The owner's standing rule for the other lanes is "made-up data only". Confirm that the three downloaded sets are acceptable.

## Test set

200 Marathi, 200 Hindi, 200 English, 150 mixed, 100 unclear and 150 sensitive. 777 were written one by one and 223
come from CivicAssist, relabelled by hand. The router's word lists were not opened until the set was locked.

Limits to state in the report:

- One AI wrote the 777 rows, the training phrases and all the labels. No Marathi or Hindi speaker has checked them.
- The sensitive rows are deliberately indirect, so the result is a stress test, not a real-world miss rate.
- Some labels are arguable, such as "Women feel unsafe walking along the poorly monitored road at night".
- Medical emergencies were left out because the Category Master has no clear category for them.

## Router result

Keyword router only, no Gemini. The router code is the same as at `508cf51`.

| Measure | Result |
|---|---|
| Sensitive cases caught | **24 of 150 (16%). 126 missed** |
| By category | C010 14/32, C017 6/37, C018 0/29, C026 2/28, C030 2/24 |
| By source | Written 12/132, CivicAssist 12/18 |
| Caught, but sent to the wrong protected desk | 1 |
| Ordinary cases sent to the right category | 340 of 750 (45%) |
| By language | English 105/200, Hindi 82/200, Marathi 77/200, mixed 76/150 |
| Unclear cases left as "not sure" | 90 of 100 |
| Ordinary or unclear cases wrongly held as sensitive | 3 of 850 |

What a miss means: the router's confidence is at most 0.60 and the automatic workflow needs 0.85, so without Gemini a
missed case still waits for an officer. But it is not marked sensitive, **the citizen's identity is not hidden by
category**, and it does not reach the protected desk. With Gemini on, Gemini may catch it; that has not been measured.

## What to do next

1. Build a training set from the phrasebook, mapped Nandi rows, the 800 supplied rows and the two older sets in
   `01_Source_Code/Backend/evals/`. Drop any row too similar to a test row.
2. Train a small model, for example character n-grams with logistic regression. Choose every setting and threshold by
   cross-validation on training data only.
3. Write `second_opinion.py` with `SecondOpinion.load()` and `.read(text)`, returning `category_id` (or `None`) and
   `maybe_sensitive`; `evaluate.py` expects those names. Off unless an environment variable turns it on. It may only add
   a hold for an officer, never remove one, choose the final route or raise confidence. Do not connect it to the app.
4. Run `evaluate.py --model` **once**. Report the result even if it is poor, with written and CivicAssist rows apart.
5. Write `DATA_SOURCES.md` and `MODEL_REPORT.md`. List all 126 missed cases, from `latest.json`.
6. Add tests that the model is off by default and cannot remove a hold.

Never tune the router or the model on these 1,000 rows. Once the missed cases are published or used for fixes, the set only
checks for regressions, and new wording needs a new set, ideally written by someone else.

### Backend changes to recommend in the report

These are outside `01_Source_Code/Backend/ml`, so propose them; do not make them.

- When no rule matches, or Gemini is unavailable, ask the citizen whether the case is private or dangerous, and hide
  identity until an officer has read it.
- Measure Gemini on the same 150 sensitive rows. This uses the owner's key and quota, so ask first.
- Widen the safety wording from new examples, not from this test set. Child safety (C018) needs it most.
- Add `01_Source_Code/Backend/ml/data` and `01_Source_Code/Backend/ml/models` to `.dockerignore`: the Dockerfile copies all of `backend`.

## Commands

From Git Bash:

```bash
cd 01_Source_Code/Backend && .venv/Scripts/python -X utf8 ml/evaluate.py
```

The backend environment has no numpy or scikit-learn. Make a separate environment outside the project for training
(scikit-learn 1.10.0 was used for data checks), and keep `second_opinion.py` free of both so the server needs nothing new.
The backend test suite was not run in this session; no app code was changed.

## Rules

- Change only `01_Source_Code/Backend/ml` and `docs`. The changed files in `admin-web/` and `citizen-app/` belong to someone else.
- Never open or print `.env`. No AI credit in commits. Commit by file name, never `git add .`.
- Ask before pushing, deploying or spending money. **Pushing `main` deploys.**
