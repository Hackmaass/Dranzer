# Takrarsathi · HackFusion workbench

Start from `feat/nivaran-organizer-first`. This is an integration base in a private repo. Keep `main`, AWS, EC2, EAS, storage credentials and workflows unchanged. No subscriptions, paid calls, real citizen data, real messages or public traces are needed to start.

## The product in one sentence

A citizen can describe a problem in their own words, check what was understood, see who is responsible and get the case reopened when the fix fails.

## Start the two agents

Use separate worktrees so the agents cannot accidentally stage each other's work. In an existing clone, first check `git status`. These commands create fresh branches and directories. If a name already exists, resume that worktree after checking its base and uncommitted work. Never reset or force it.

```sh
git fetch origin feat/nivaran-organizer-first
git worktree add -b work/claude-clients ../Nivaran-claude origin/feat/nivaran-organizer-first
git worktree add -b work/gpt-backend ../Nivaran-gpt origin/feat/nivaran-organizer-first
```

| Agent | Working folder | Paste this instruction there |
|---|---|---|
| Claude Code | `../Nivaran-claude` | Run `python docs/organizer/run.py prompt claude`. Treat the output as your master instruction. Execute C1 through C5 in order, starting now. Verify each step and record evidence. |
| GPT / Codex | `../Nivaran-gpt` | Run `python docs/organizer/run.py prompt gpt`. Treat the output as your master instruction. Review the existing changes, then implement the first incomplete G packet and continue through G5. |

The prompts are also readable in [CLAUDE.md](CLAUDE.md) and [GPT.md](GPT.md). [CONTRACT.md](CONTRACT.md) is shared and read-only. The runner assembles prompts and executes local checks. It has no model keys and does not send requests to Claude or GPT.

```sh
python docs/organizer/run.py prompt claude C2
python docs/organizer/run.py prompt gpt G3
python docs/organizer/run.py scope claude
python docs/organizer/run.py scope gpt
python docs/organizer/run.py check claude
python docs/organizer/run.py check gpt
```

Use Python 3.11+, uv and Node 22 with npm. The client uses `npm ci` in each client folder first, matching the repository CI. Run checks on synthetic data with no production environment files. A failed check stops the run. Availability of a live service or device must be recorded separately.

## What counts as done

Read [REVIEW.md](REVIEW.md) for current measurements, gaps and demo flow. [The official brief](https://hackfusion.in/problem-statement), [dataset guide](../../../01_Source_Code/Other_Files/data/dataset_Guide.pdf), and [dataset notes](../../../01_Source_Code/Other_Files/data/README_dataset_notes.txt) take precedence over older project plans. Never edit the supplied data or loosen a test gate to get a better score.

| Order | Budget | Outcome |
|---|---|---|
| 1 | 0–2 hours | Use editable drafts on Android and web. Verify a routine answer and a mislabeled danger report through the real API. |
| 2 | 2–4 hours | Exercise actual recordings, officer assignment, dispute, protected handling and multi-user access checks. |
| 3 | 4–6 hours | Show similar evidence, two tickets linked to one incident, an early deadline alert and mock delivery evidence. |
| 4 | 6–8 hours | Freeze features. Test unfamiliar wording, run both suites, produce a clean demo and review trace privacy. |

## Integration

One maintainer should integrate reviewed commits onto a third local branch from the same base. Verify both scope checks first. Compare contract requests with OpenAPI, run both checks again and walk the three demos in the combined build. Do not merge or deploy automatically. Review the separate identity and evidence PRs (#3 and #4) before integrating overlapping work. Preserve those authors' changes. Use the next iteration for scaling, broadening geography and learning from corrections.
