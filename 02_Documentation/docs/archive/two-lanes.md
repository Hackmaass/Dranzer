# Takrarsathi harness (HackFusion 4.0)

Two Claude sessions can work at once without touching the same files.

| Session | File | Owns |
|---|---|---|
| A: Backend | [LANE-A-BACKEND.md](LANE-A-BACKEND.md) | `backend/`, `database/`, `docker-compose.yml`, `.github/` |
| B: Experience | [LANE-B-EXPERIENCE.md](LANE-B-EXPERIENCE.md) and [UI_AUDIT.md](UI_AUDIT.md) | `admin-web/`, `citizen-app/` |
| Both read first | [CONTRACT.md](CONTRACT.md) | rules, API contract, definition of done |

`docs/harness.md` is the original 60-commit build plan. It is finished; use this folder instead.

## Master prompt

Paste this into Claude Code from the repository root. Change the lane letter for the second session.

```text
You are working on Takrarsathi, our HackFusion 4.0 grievance system. You own Lane A.

Read docs/harness/CONTRACT.md, then your lane file, then docs/HACKFUSION_REQUIREMENTS.md section 5.
Run the checks in CONTRACT.md first and record the baseline.

Take the first packet in your lane whose status is TODO. For that packet:
1. Read the code it names and confirm the problem still exists. If it does not, mark it DONE with evidence.
2. Write a failing test, make the smallest change that passes it, then run every check.
3. Set the packet's status and add one line of evidence (test name, measured number or screenshot).
4. Commit locally with a plain message. Continue to the next packet.

Edit only files your lane owns. If you need the other lane to change something, add it to
"Requests between lanes" in CONTRACT.md and carry on.

Stop and ask me before: pushing, merging to main, deploying, changing AWS or the live database,
sending a real message or call, adding a paid service, or changing a safety rule.
Report failures as failures. Never edit a test or an eval threshold just to make it pass.
```

Use separate working copies, or the two sessions will switch branches under each other:

```bash
git worktree add ../Takrarsathi-ui -b ui/lane-b harden/p0-routing-safety
```

Before pushing `main`, follow [DEPLOY.md](DEPLOY.md).

## Order

1. **Organiser requirements:** A1-A5, B1-B4. Nothing else until these are DONE.
2. **Rehearse** the three mandatory demos against live Gemini, twice, without a restart.
3. **Speed and strength:** A6-A10, B5-B7.
4. **Extras:** the last section of each lane.
