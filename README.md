# Sitecheck

Turns messy site messages into checked, approved changes to a road surfacing firm's weekly plan.

> "Rain forecast Tuesday, can we push Ashgrove to Thursday?"

That looks fine to most people. But the tipper on that job runs out of CVRT on Tuesday. Sitecheck
reads the message, blocks the move, says why, and offers the closest change that is legal: same
day, different tipper. Nothing on the plan moves until a person approves it.

![Sitecheck blocking a move and suggesting a legal one](docs/screenshot.png)

## The idea

A language model is good at reading "Ashgrov job to thurs, rain". It shouldn't be the thing that
decides whether a truck can go on the road. So the two jobs are kept apart:

```
message ──> reader ──> resolve ──> rules ──> person ──> plan
            model or    known       fixed     approve
            text rules  names only  checks    or reject
```

| Step | What it does | If it goes wrong |
|---|---|---|
| **Read** (`readers.py`) | A model, or simple text rules, fills in a small fixed schema | Bad output gets one retry, then the text rules take over |
| **Resolve** (`readers.py`) | Matches names to real jobs and machines | An invented name goes to a person, never to the plan |
| **Check** (`rules.py`) | Working day, crew, bookings, CVRT, repairs, deadline. No model, no database | Blocks the change and searches for the closest one that passes |
| **Decide** (`service.py`) | A person approves. Everything is checked again at that moment | If the plan moved on since the check, approval is refused |
| **Store** (`db.py`) | Postgres | Unique constraints refuse a double booking even if the code above has a bug |

## Run it

```bash
docker compose up --build     # then open http://localhost:8000
```

It works with no API key, using the text rules. To use a model, copy `.env.example` to `.env` and
set `LLM_API_KEY` and `LLM_MODEL`. Any OpenAI-compatible endpoint works.

For development:

```bash
cd backend && pip install -r requirements-dev.txt && uvicorn app.main:app --reload
cd frontend && npm install && npm run dev
```

To put it online, connect the repo on Render as a Blueprint (`render.yaml` sets up the app and the
database). On the free plan the app sleeps when idle and takes about a minute to wake, and the
database expires after 30 days.

## Tests

```bash
cd backend && pytest
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost/db pytest   # adds the Postgres race test
```

- A property test builds random plans and requests, and checks that every suggestion passes every rule.
- A Postgres test approves two clashing changes at the same moment, and checks that only one wins.

## How well does it read messages?

`backend/evals/messages.jsonl` has 40 hand-written messages with the right answer for each. Misses
and mistakes are counted apart, because sending a message to a person costs a minute, while making
a change nobody asked for costs trust.

| Reader | Right | Missed (sent to a person) | Wrong change proposed |
|---|---|---|---|
| Text rules | 29 | 8 | 3 |

The text rules miss short forms ("Station St to Fri") and get caught by questions ("Did anyone ask
for Hilltop to go to Thursday?"). I haven't tuned them to pass this set. To score a model, set it
in `.env` and run `python -m evals.run --reader llm`.

## What it doesn't do

- No logins. Each browser gets its own private copy of the sample plan, deleted after a week.
- One week, one change per message, and each job takes one day.
- Tables are created at startup. A real system would need migrations.
- The firm, its jobs and the rules are made up. A real one would have more rules than these six.
