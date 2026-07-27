# Regents Algebra I Crash Course Tutor

An AI-tutored 6-week Regents Algebra I course: laptop whiteboard + iPad ink
input, every student step checked by a symbolic verifier before the tutor
speaks. Full build plan: `regents_reviewer_build_plan.md`. Verifier spec:
`backend/verifier`'s own `context.md`-derived `backend/README.md`.

Repo layout:

```
/backend
  app/            # FastAPI: session, content, executor, transport, verification
  verifier/       # existing, standalone -- see Ground rule 3 below
  content/        # authored JSON: problems, lessons, diagrams
  tests/
/frontend
  app/  components/  lib/
```

## Stack (fixed — do not substitute)

- Backend: Python 3.11+, FastAPI, SQLite (via SQLModel or plain sqlite3), `sympy`
- Frontend: Next.js (app router), TypeScript, plain SVG for the whiteboard
- Transport: SSE for single-device streaming (Stages 3-5), WebSocket added at Stage 6 for two-device
- Models: expensive model for offline authoring only; cheap executor at runtime behind an `Executor` protocol so it can be swapped
- Voice (Stage 11): Deepgram STT, ElevenLabs TTS
- No ORM-heavy frameworks, no state management library beyond React state and a single context, no component library

## Ground rules

1. **Work in stage order.** Stages depend on each other. Do not start Stage N+1 before Stage N's checkpoint is signed off.
2. **Stop at every ⛔ CHECKPOINT.** Post the requested artifacts, then wait. Do not continue on the assumption that the answer would have been "looks good."
3. **Stop early if a design decision is not specified here.** Do not invent product behavior. Ask. In particular: **never modify the verifier's public interface** (`verify(student_line, problem, current_index, previous_line) -> Verdict`) **without stopping to ask** — everything downstream depends on it staying fixed.
4. **Never weaken a test to make it pass.** If a test looks wrong, say so and wait.
5. **Never let an unverified answer be phrased as certain.** The confidence field propagates all the way to the words shown to the student. This is the product's core promise.
6. **Report cost.** Any stage that introduces a model call reports measured tokens and dollars per session at its checkpoint.
7. **One commit per numbered task.** Small, reviewable diffs — the human reviewing this is strong on math and weak on frontend, so favor clarity and short files over cleverness.
8. **Write tests before implementation** for anything in the backend or verification path. Frontend can be tested manually.

## The verifier's non-negotiable invariants

The whole product's trust promise rests on these. Any change touching
`backend/verifier/` must keep all five true:

1. **Parse failure never becomes a correctness judgment.** `UNPARSEABLE` is never collapsed into `INCORRECT`.
2. **Every symbolic call is timeout-bounded.** A timeout returns `None`/`UNKNOWN`, never blocks, never raises.
3. **`UNKNOWN` is always a reachable output.** No path is forced to choose correct/incorrect when it doesn't know.
4. **Confidence is never inflated.** A numeric check never reports `SYMBOLIC`; a chain match reports `STRUCTURAL` even if a deeper check ran under the hood.
5. **`parse_echo` is populated on every parsed input**, so a misread is visible downstream rather than silent.

## Working notes

- `backend/verifier/` is complete and tested against its own spec (66 tests,
  now 68 with the Stage 0 adapter integration test). Read `backend/README.md`
  before touching it — it documents real design tensions (structural vs.
  semantic matching, sympy auto-canonicalization limits, a fixed
  complex-domain bug, a known logarithmic-equation coverage gap) that matter
  for Stage 1 content authoring.
- `backend/content/problems/` holds 18 authored problems (8 Algebra I, 10
  Algebra II) predating Stage 1's own authoring tooling — treat them as a
  starting corpus, not the final 120-150 problem course.
- No git repository is initialized yet. Ground rule 7 ("one commit per
  numbered task") applies once one exists.
- Node.js was not present on this machine as of Stage 0; installed via `nvm`
  (Node v24.18.0, pnpm via `corepack`). See `frontend/README.md` if a fresh
  machine hits the same gap.
