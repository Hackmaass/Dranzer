# Harness: stronger extensions, and complaints on the officer's screen at once

For everybody who works on the backend. It says what was slow or weak, what the research says, what was built, and how to prove it.
Rule for all of it: no upgrade may make the system slower or weaken a safety rule.

## 1. Why a phone complaint reached the officer late
The server is in Sydney and the database is in Tokyo. One trip there and back takes about 105 ms (measured on the live server, 31 December).
Every small question took three trips (begin, question, commit), and one complaint needed 64 of them. Officers were told only after all of that.

| Cause | Fix |
|---|---|
| Three trips for one question | A single statement is saved at once (`_connection()`), several that belong together use `_connection(group=True)` |
| The same official lists read up to eight times for one complaint | `repo.remembered`: kept 10 seconds, forgotten at the moment somebody changes them |
| Officers told after the extensions | `grievance_created` goes out as soon as the case is saved |
| Every list carried the AI search numbers of every case | `_case_sql` leaves them out and reads the photo versions in the same question |
| Officer lists and the regular check asked once for each case | `repo.get_grievances(ids)` and one read for all waits |
| The dashboard waited for silence before it loaded | The first news loads at once, the rest is put together |
| A dead live line was not noticed | The dashboard connects again after 45 seconds without a sign of life |

Result, median of four complaints with 105 ms for each trip (`scripts/speed_check.py`):

| | Before | After |
|---|---|---|
| Officers are told about a new complaint | 7.83 s | 1.83 s |
| The citizen gets the number | 7.83 s | 1.96 s |
| The officer's list loads | 1.66 s | 0.27 s |
| One case opens | 1.21 s | 0.26 s |
| An officer starts the work | 4.24 s | 2.20 s |
| Regular check of all deadlines | 7.54 s | 2.10 s |

This is without the time of the AI, which comes on top. The largest step that is left is not code: put server and database in the same region.

## 2. The seven extensions
| | New | Limit |
|---|---|---|
| 1 Policy | `POST /policy/preview`: what a version would do to the open complaints, before it counts | Anything that changes after it makes the approval invalid: preview again |
| 2 Attacks | Reads a text also in look-alike letters, digits as letters, accents, single letters, codes, backwards. 46 of 50 attacks found (24 before), no false alarm in 40 tricky and 800 old complaints | The list is our own. Vague requests without an order are not found. Rights never depend on it |
| 3 Tasks | `outlook`: when all is done, which task decides that, and how long the others can wait | Uses the planned days |
| 4 Photos | Also finds turned copies, frames and screenshots of the old photo | A photo of a photo, taken at an angle, needs a person |
| 5 Silence | `next`: what happens by itself, and when. The check no longer locks every waiting case | |
| 6 Places | How long each repair held, whether it gets shorter, an estimated date, the most urgent first. Counts across departments, and an agreed inspection has an owner | An estimate from few dates, no forecast model |
| 7 Deadlines | The owner is reminded when 75 % of the time is gone, once for each deadline | Only for escalated cases; the first deadline has its own warning |

## 3. Research
- An AI that has read foreign text must not be able to start an action. That is why rights come from the login and rules from code, and the
  word check is only an extra layer: [Design Patterns for Securing LLM Agents](https://arxiv.org/abs/2506.08837).
- Foreign text in a prompt has to be marked as data; attackers use codes to get around it: [Spotlighting](https://arxiv.org/abs/2403.14720).
- Failures at one place come in groups, and earlier breaks are a useful sign: [water main breaks in Syracuse](https://arxiv.org/abs/1805.03597),
  [clusters in time](https://ascelibrary.com/doi/10.1061/JWRMD5.WRENG-6432).
- Saving each statement at once, and groups only where they are needed: [psycopg transactions](https://www.psycopg.org/psycopg3/docs/basic/transactions.html).

## 4. How to prove it
```bash
cd 01_Source_Code/Backend
uv run pytest -q tests/test_speed.py tests/extensions
# With a throwaway PostgreSQL on this computer, never the live one:
export TEST_POSTGRES_URL=postgresql://postgres@127.0.0.1:55432/postgres TEST_POSTGRES_DISPOSABLE=1
uv run pytest -q tests/test_speed.py
uv run python -m scripts.speed_check
cd .. # The dashboard builds are described at the top of both files.
node tests/live_queue.mjs --dist <folder>
node tests/extensions_page.mjs --dist <folder>
```
Accepted when:
1. All tests pass, in memory and on PostgreSQL.
2. `speed_check` tells officers in less than 2.5 s with 105 ms for each trip.
3. A new complaint is in the open list less than 1.5 s after it was saved (database nearby).
4. At least 46 of the 50 attacks in `scripts/extension_words.json` are found, and no honest complaint.
5. "Run all seven" on the page Extensions is green.

## 5. Rules for the next change
- Two statements that belong together: `_connection(group=True)` or `repo.transaction()`. `test_speed.py` finds a forgotten one.
- Never ask for one case after the other in a loop. Use `repo.get_grievances(ids)`.
- Only what changes almost never goes into `repo.remembered`, and whoever changes it calls `repo.forget`.
- A new attack goes into `extension_words.json` first, then the rule. New honest texts too.
