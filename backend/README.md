# Regents Tutor -- backend

FastAPI backend for the Regents Algebra I crash-course tutor. See
`/CLAUDE.md` at the repo root for the stack, ground rules, and verifier
invariants, and `/regents_reviewer_build_plan.md` for the staged build plan
this backend follows.

## Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in as each stage requires it -- see comments in the file
```

## Running the app

```bash
source .venv/bin/activate
uvicorn app.main:app --reload
```

`GET /health` returns `{"ok": true, "verifier_version": "..."}`.

## Running the tests

```bash
source .venv/bin/activate
pytest -q
```

This runs the verifier's own suite (`tests/test_golden.py` and friends,
carried over unchanged from `verifier/`) plus the Stage 0 adapter
integration test (`tests/test_adapter_integration.py`), which round-trips a
real problem file through `app/verification/adapter.py` end to end.

## Layout

```
app/
  main.py            # FastAPI entrypoint
  session/           # session engine (Stage 3)
  content/            # schemas + loaders (Stage 1)
  executor/            # model interface (Stage 4)
  transport/            # SSE + WS (Stages 3, 6)
  verification/          # thin adapter over verifier/ -- see adapter.py
verifier/              # the symbolic step verifier itself -- see verifier/README.md
content/                # authored data, as JSON
  problems/               # 18 problems today (8 Algebra I, 10 Algebra II) -- see verifier/README.md
  lessons/                # empty until Stage 2
  diagrams/               # empty until Stage 2
tests/
```

`app/content/` (code: schemas + loaders, Stage 1) and `content/` (data:
authored JSON) are deliberately separate -- don't conflate them.

## Spend caps

No stage before Stage 4 makes a model call, and no stage before Stage 11
makes a voice API call, so there is nothing to cap yet. The mechanism is in
place ahead of that need:

- `.env.example` documents `MAX_COST_PER_SESSION_USD` and
  `MAX_SESSIONS_PER_DAY` as the two env-var-configured ceilings the
  `Executor` layer (Stage 4) and voice layer (Stage 11) must read and
  enforce, degrading gracefully rather than crashing when hit (see plan
  §12.2).
- **Actual dollar/count values are a product decision, not a technical one
  -- set them before Stage 4 introduces real spend, don't let them default
  to unset.**
- Stage 4's checkpoint (§4, "Cost telemetry") and Stage 11's checkpoint
  (§11, "Cost telemetry per session") both require measured tokens and
  dollars per session to be reported against whatever cap is set here.

## `.env`

Copy `.env.example` to `.env` (gitignored, see `/.gitignore`) and fill in
keys as each stage requires them -- nothing is required for Stage 0-3.
