# Regents Algebra I Crash Course Tutor — Full Build Plan

## Target product

A 6-week Regents Algebra I crash course delivered by an AI tutor.

- **Laptop**: whiteboard surface. Tutor text, worked solutions, pre-rendered diagrams. Voice output.
- **iPad**: writing surface. Problems are broadcast here; the student solves them by hand.
- **Verification**: every student step is checked against an authored solution chain by the symbolic verifier. Feedback is located at the step where the error occurred, and phrased according to how confidently it was verified.
- **Content**: entirely prebuilt. Lesson plans, problems, rubrics, and diagrams are authored offline and human-reviewed. Nothing about the curriculum is generated at runtime.

## What already exists

The **symbolic step verifier** (`verifier/`) is built and tested per its own spec. It exposes:

```python
verify(student_line: str, problem: Problem, current_index: int, previous_line: Optional[str]) -> Verdict
```

returning `Verdict(status, confidence, method, parse_echo, counterexample, rubric_message, detail)`.

Everything in this plan builds on top of that module. **Do not modify the verifier's public interface without stopping to ask.** If a downstream stage needs something the verifier doesn't expose, raise it at the next checkpoint rather than reaching into its internals.

---

## Ground rules for the implementing agent

1. **Work in stage order.** Stages depend on each other. Do not start Stage N+1 before Stage N's checkpoint is signed off.
2. **Stop at every ⛔ CHECKPOINT.** Post the requested artifacts, then wait. Do not continue on the assumption that the answer would have been "looks good."
3. **Stop early if a design decision is not specified here.** Do not invent product behavior. Ask.
4. **Never weaken a test to make it pass.** If a test looks wrong, say so and wait.
5. **Never let an unverified answer be phrased as certain.** The confidence field propagates all the way to the words shown to the student. This is the product's core promise.
6. **Report cost.** Any stage that introduces a model call reports measured tokens and dollars per session at its checkpoint.
7. **One commit per numbered task.** Small, reviewable diffs — the human reviewing this is strong on math and weak on frontend, so favor clarity and short files over cleverness.
8. **Write tests before implementation** for anything in the backend or verification path. Frontend can be tested manually.

### Stack (fixed — do not substitute)

- Backend: Python 3.11+, FastAPI, SQLite (via SQLModel or plain sqlite3), `sympy`
- Frontend: Next.js (app router), TypeScript, plain SVG for the whiteboard
- Transport: SSE for single-device streaming (Stages 3–5), WebSocket added at Stage 6 for two-device
- Models: expensive model for offline authoring only; cheap executor at runtime behind a `Executor` protocol so it can be swapped
- Voice (Stage 11): Deepgram STT, ElevenLabs TTS
- No ORM-heavy frameworks, no state management library beyond React state and a single context, no component library

---

# Stage 0 — Repo skeleton and conventions

**Goal:** a running shell with the verifier wired in, so every later stage has somewhere to land.

## Tasks

0.1 Create the monorepo layout:

```
/backend
  app/
    main.py            # FastAPI entrypoint
    session/           # session engine (Stage 3)
    content/           # schemas + loaders (Stage 1)
    executor/          # model interface (Stage 4)
    transport/         # SSE + WS (Stages 3, 6)
    verification/      # thin adapter over verifier/
  verifier/            # EXISTING — do not restructure
  content/             # authored data lives here as JSON
    problems/
    lessons/
    diagrams/
  tests/
/frontend
  app/
  components/
  lib/
```

0.2 Write `/CLAUDE.md` at repo root containing: the stack list above, the eight ground rules, and the five verifier invariants. Keep it under 150 lines.

0.3 `GET /health` returns `{ok: true, verifier_version: "..."}`.

0.4 `verification/adapter.py` — thin wrapper that loads a `Problem` from JSON and calls `verify()`. One integration test proving the adapter round-trips a real problem file end to end.

0.5 `.env.example`, gitignored `.env`, hard spend caps documented in the README.

**Acceptance:** `uvicorn` and `pnpm dev` both start. The integration test passes against an existing problem file.

---

# Stage 1 — Content schemas and authoring tools

**Goal:** the human can author problems efficiently, and bad content cannot reach runtime.

The agent builds the tooling. **The human authors the content.** This division is deliberate — the rubrics encode tutoring experience the model does not have.

## Tasks

1.1 Extend the existing `Problem` schema with the fields runtime needs:

```python
@dataclass
class Problem:
    id: str
    topic_id: str                  # links to lesson plan segment
    statement: str                 # student-facing problem text
    statement_latex: Optional[str]
    difficulty: int                # 1-3
    variables: list[str]
    assumptions: dict[str, dict]
    chain: list[ExpectedStep]
    final_form: Optional[str]
    diagram_id: Optional[str]      # references content/diagrams/
    regents_ref: Optional[str]     # e.g. "A.REI.4b" — blueprint alignment
    estimated_minutes: int
```

1.2 `content/loader.py` — loads and validates every JSON file at startup. Fails loudly with the offending file and field. No silent defaults.

1.3 **Content validator CLI**: `python -m app.content.validate`

For every problem it must check:
- Every `chain` step is symbolically reachable from the previous one (run the verifier over the canonical chain itself — the authored solution must verify against itself)
- Every `alternates` entry is equivalent to its parent step
- Every `known_errors` entry is *not* equivalent to the correct step (catches authoring mistakes where a "wrong" answer is actually right)
- `final_form` is satisfied by the last chain entry
- `diagram_id` and `topic_id` resolve
- No step takes the verifier longer than 2s

Output a table: problem id, pass/fail, which check failed.

1.4 **Authoring assist CLI**: `python -m app.content.draft --topic "factoring quadratics" --n 5`

Calls the expensive model to draft problems and solution chains, runs every draft through the validator, writes only passing drafts to a `content/problems/_drafts/` directory for human review. Rejected drafts are logged with the reason. **Drafts never go live without a human moving the file.**

1.5 `known_errors` are never model-generated. The draft tool leaves that array empty with a `# TODO: author known errors` marker.

**Acceptance:** validator catches a deliberately broken problem file (a chain step that doesn't follow). Draft tool produces 5 candidates, at least 3 of which validate.

## ⛔ CHECKPOINT 1 — Content authoring cost

**Agent stops here.** Post: the validator output on the existing problem files, and the draft tool's accept/reject ratio on a 10-problem run.

**Human does:**
- Author **one full unit** (~25 problems, quadratics recommended) using the draft tool plus manual `known_errors` annotation
- **Time it.** Record minutes per problem end to end.
- Run the validator; confirm 100% pass

**Pass bar:** under ~15 min/problem including rubric annotation. Extrapolate to the full 6-week course (~120–150 problems).

**If it fails:** stop the whole project here and cut scope — fewer topics, fewer problems per topic, or shallower rubrics. Do not proceed to build a session engine for content that cannot exist.

---

# Stage 2 — Lesson plan and course structure

**Goal:** the 6-week course exists as reviewable data.

## Tasks

2.1 Schemas:

```python
@dataclass
class Segment:
    id: str
    title: str
    concept: str                   # what is being taught
    teaching_notes: str            # how to introduce it, in the tutor's voice
    worked_example_id: str         # a Problem the tutor demonstrates
    practice_problem_ids: list[str]
    misconceptions: list[Misconception]
    diagram_ids: list[str]
    success_criteria: str          # what the student must show to advance
    target_minutes: int

@dataclass
class Session:
    id: str
    week: int
    number: int                    # session within the week
    segments: list[str]
    warmup_problem_ids: list[str]
    target_minutes: int            # 30-45

@dataclass
class Course:
    id: str                        # "regents-alg1-6week"
    title: str
    sessions: list[Session]
    diagnostic_problem_ids: list[str]
```

2.2 `content/lessons/` holds the authored course JSON. Validator extends to check: every referenced problem exists, every session's problems are within its segments' topics, total estimated time per session is within ±20% of target.

2.3 `python -m app.content.course_report` — prints the full course as a readable outline: week, session, segments, problem count, estimated minutes, blueprint coverage.

2.4 Diagram assets: `content/diagrams/*.svg`, static, hand-checked. A `diagrams/manifest.json` maps ids to files and alt text. **No runtime diagram generation anywhere in this build.** If a segment needs a diagram that doesn't exist, the validator fails.

**Acceptance:** the course report renders a complete 6-week structure with no dangling references.

## ⛔ CHECKPOINT 2 — Curriculum review

**Agent stops here.** Post the full `course_report` output.

**Human does:**
- Read the entire 6-week outline as a tutor, not as a developer
- Verify blueprint coverage against the actual Regents Algebra I exam distribution
- Check pacing: is week 1 doing too much? Is the last week actually review?
- Verify the `teaching_notes` on 3 segments read like something you'd say

**Pass bar:** you'd be willing to hand this outline to a student and charge for it.

---

# Stage 3 — Session engine (headless)

**Goal:** a full tutoring session runs end to end from the command line, with no UI and no model calls. This isolates the state machine so that later bugs are unambiguously UI or model bugs.

## Tasks

3.1 `session/state.py` — the session state object:

```python
@dataclass
class SessionState:
    session_id: str
    course_id: str
    course_session_id: str
    segment_index: int
    phase: Phase                   # TEACHING | WORKED_EXAMPLE | PRACTICE | REVIEW
    current_problem_id: Optional[str]
    current_step_index: int
    student_lines: list[str]       # the working submitted so far
    transcript: list[Turn]
    attempts_on_current_step: int
    comprehension_flags: list[str]
    started_at: datetime
```

3.2 `session/machine.py` — explicit state machine. Transitions:
- Segment start → teaching turns → worked example → practice problem broadcast → step verification loop → segment complete → next segment
- On `KNOWN_ERROR`: deliver the authored message, stay on step, increment attempts
- On `INCORRECT`: hint at the step level, stay on step
- On `UNPARSEABLE`: ask the student to rewrite the line. **Never counts as an attempt.**
- On `UNKNOWN`: soft response ("I'm not sure about that line — walk me through it"), flag for review, do not assert
- On 3 failed attempts: reveal the next step and move on, flag the segment
- On `NO_PROGRESS`: prompt toward action, don't penalize

3.3 `session/store.py` — SQLite persistence. Session state is written after every turn so a dropped connection resumes.

3.4 `python -m app.session.simulate --course regents-alg1-6week --session w1s1 --script fixtures/student_a.json`

Runs a session driven by a scripted student (a JSON list of lines to submit) with a **stub executor** that emits template strings instead of calling a model. Prints the full transcript with state transitions.

3.5 Three fixture students: one who gets everything right, one who makes the authored known errors, one who writes garbage and non-sequiturs.

**Acceptance:** all three fixtures run to completion. The garbage student never receives a confident wrong correction. State resumes correctly after a simulated crash mid-session.

## ⛔ CHECKPOINT 3 — Pedagogical logic review

**Agent stops here.** Post all three simulated transcripts in full.

**Human does:**
- Read every transcript
- Check specifically: does the 3-attempt reveal fire at the right moment, or does it give up too early? Does an `UNPARSEABLE` line ever get treated as an error? Does the state machine ever get stuck?
- Decide whether the phase transitions match how you actually tutor

**Pass bar:** the transitions are ones you'd defend to a parent.

---

# Stage 4 — Executor model integration

**Goal:** replace the stub executor with a real model, keeping everything else fixed.

## Tasks

4.1 `executor/protocol.py`:

```python
class Executor(Protocol):
    def turn(self, context: TurnContext) -> Iterator[str]: ...
```

Two implementations: `StubExecutor` (Stage 3's) and `LiveExecutor`. Model choice is config, not code.

4.2 System prompt assembly, in this order, with cache markers on the first two blocks:
1. Persona + turn rules (static)
2. Current segment's teaching notes, misconceptions, success criteria (static per segment)
3. Session state summary + last N turns (dynamic)

4.3 Persona and turn rules:
- Former math teacher, patient, direct, assumes the student is capable, does not perform enthusiasm
- Banned: "Great question", "Let's dive in", "Absolutely", "Boom", "Awesome", "You've got this"
- 1–3 sentences per turn
- **Never ask a question and answer it in the same turn**
- **Never restate a correct student answer verbatim** — acknowledge and move
- Never reveal the next step unless the state machine says to
- Never assert a mathematical claim the verifier hasn't confirmed

4.4 The executor **receives the verdict, it does not produce it.** Its job is to phrase, not to judge. Verdict → phrasing mapping is Stage 9; for now it renders `rubric_message` and step location.

4.5 Cost telemetry: log tokens and dollars per turn and per session. Assert cache hits after turn 1 — if `cache_read_input_tokens` is zero on turn 2, fail loudly.

4.6 Re-run all three fixtures against the live executor.

**Acceptance:** cache hits confirmed. Cost per simulated session recorded. Banned-phrase test: no fixture transcript contains any banned phrase.

## ⛔ CHECKPOINT 4 — Voice and cost review

**Agent stops here.** Post: three live transcripts, measured cost per session, cache hit rates.

**Human does:**
- Read the transcripts for *register*. Does it sound like a person or like an LLM?
- Check the Socratic rule held — find any turn that asks and answers
- Confirm cost per session is inside the unit-economics target
- Iterate the persona prompt directly; this is the highest-leverage prompt in the system and is your work, not the agent's

**Pass bar:** you'd let a student read this transcript. Cost per 40-minute session under target.

---

# Stage 5 — Whiteboard (laptop, single device)

**Goal:** the session becomes visible.

## Tasks

5.1 SSE endpoint `GET /api/session/{id}/stream`. Event types: `turn_start`, `token`, `turn_end`, `diagram`, `problem`, `verdict`, `phase_change`, `session_end`.

5.2 `POST /api/session/{id}/input` for typed student input (temporary — replaced by iPad in Stage 6, kept as a fallback path).

5.3 `Whiteboard.tsx` — SVG scene, `viewBox="0 0 1200 800"`. Scene items are appended, positioned on a simple vertical flow with consistent line height. Scrolls by translating the group when full.

5.4 `StreamedText.tsx` — character reveal at 60–90ms with slight jitter. **No stroke-dasharray handwriting animation** — that's a multi-day rabbit hole for a cosmetic effect.

5.5 Diagram rendering: fetch the static SVG by id, insert into the scene. No generation.

5.6 Problem display: statement rendered clearly, with a visible marker of which step the student is on.

5.7 Session start flow: pick course → pick session → begin. No auth yet.

**Acceptance:** a full session runs in the browser, typed input only, diagrams appearing at the authored moments.

## ⛔ CHECKPOINT 5 — Visual and pacing review

**Agent stops here.** Post: a screen recording of a full session, or instructions to run it locally.

**Human does:**
- Run a complete session yourself, typing as a student would
- Judge reveal speed — too fast feels like a chatbot, too slow is irritating
- Judge layout: is it readable? Does the scroll behavior lose you?
- Note anything that breaks the illusion of a tutor working through material with you

**Pass bar:** you'd sit through 40 minutes of it.

---

# Stage 6 — Two-device pairing and broadcast

**Goal:** the iPad joins the session and receives problems.

## Tasks

6.1 Add WebSocket at `/ws/session/{id}?role=board|pad`. SSE stays for the board's text stream; WS carries bidirectional device events. Both devices join the same session id.

6.2 Pairing: the board displays a 6-character code; the iPad enters it. Codes expire in 10 minutes. No accounts yet.

6.3 Message protocol (document it in `docs/protocol.md`):
- Board → server: `student_typed`, `request_hint`, `pause`
- Server → pad: `problem_broadcast`, `step_accepted`, `step_rejected`, `clear_canvas`, `reveal_step`
- Pad → server: `stroke_batch`, `step_submitted`, `undo`, `student_ready`
- Server → board: everything in the SSE event list, plus `pad_connected`, `pad_writing`

6.4 Reconnection: either device can drop and rejoin without losing session state. Test by killing the tab mid-problem.

6.5 iPad web app shell: Next.js route `/pad/[sessionId]`, full-screen, no browser chrome, displays the broadcast problem at the top and a blank writing area below.

**Acceptance:** problem broadcast from board to pad in under 300ms on local network. Both devices survive a disconnect.

## ⛔ CHECKPOINT 6 — Two-device latency

**Agent stops here.** Post: measured broadcast latency, reconnection test results.

**Human does:**
- Run board on laptop, pad on actual iPad over your real network
- Confirm the pairing flow isn't annoying
- Confirm nothing feels laggy when problems change

**Pass bar:** the two devices feel like one system, not two apps.

---

# Stage 7 — Ink surface

**Goal:** writing on the iPad feels like writing on paper. This is the highest-risk stage in the project.

## Tasks

7.1 Pointer Events capture with `getCoalescedEvents()` for full-rate stroke sampling. Pressure and tilt where available.

7.2 Render to `<canvas>` with `requestAnimationFrame`, not React state. Strokes are drawn locally and immediately — **no server round-trip is on the ink path, ever.**

7.3 Palm rejection: ignore `pointerType !== 'pen'` when any pen input has been seen in the session.

7.4 Undo/redo, erase, clear. Multi-line writing area that scrolls.

7.5 Stroke batching to the server: buffered, sent on stroke end, never blocking rendering.

7.6 "Submit step" affordance — an explicit button or gesture. **The student decides when a line is done.** Do not attempt automatic line detection in v1.

7.7 Measure and log: time from `pointerdown` to first pixel, and frame time during fast strokes.

**Acceptance:** ink-to-pixel under 30ms, no dropped frames during rapid writing.

## ⛔ CHECKPOINT 7 — Ink quality gate (project-critical)

**Agent stops here.** Post: measured latency numbers and frame timings.

**Human does:**
- Write for five continuous minutes on the actual iPad with an actual Pencil
- Compare directly against GoodNotes or Notes on the same device
- Write fast, write sloppy, rest your palm on the screen

**Pass bar:** it feels like a notebook. Any perceptible lag or stroke lag-behind is a fail.

**If it fails:** stop. This is the decision point for forking to a native iOS app (PencilKit). Do not build the OCR layer on top of an ink surface that already feels wrong — the whole differentiator rests here.

---

# Stage 8 — Handwriting to expression

**Goal:** turn strokes into a string the verifier can parse, and make every misread visible.

## Tasks

8.1 `ocr/` module behind a protocol with two implementations: `AppleVisionOCR` (via a small local service or the iOS bridge) and `MyScriptOCR` (commercial fallback). Config-selected.

8.2 Output normalization: OCR result → LaTeX-ish string → the verifier's `parse()`. Log all three representations for every submission.

8.3 **Parse echo is mandatory UI.** After every submitted line, the pad displays "Read as: `2x + 4 = 10`" in typeset form, with a one-tap "not what I wrote" correction that lets the student type it instead. This is the single most important mitigation in the system — a misread must be visible, never silent.

8.4 `UNPARSEABLE` and low-confidence OCR both route to "I couldn't read that line clearly — mind rewriting it?" **Never to an error verdict.** Never counts as an attempt.

8.5 Build an OCR eval harness: `python -m app.ocr.eval --samples samples/` runs a labeled folder of stroke captures against the pipeline and reports per-sample recognized vs. expected, plus aggregate accuracy.

8.6 Collect 50 labeled samples of your own handwriting across the authored unit's problem types.

**Acceptance:** eval harness runs and reports. Every recognition path produces a parse echo.

## ⛔ CHECKPOINT 8 — OCR error rate gate (project-critical)

**Agent stops here.** Post: the eval report on all 50 samples, broken down by error type (misrecognition, parse failure, correct).

**Human does:**
- Write the 50 samples yourself, including deliberately messy ones
- Review every failure case individually
- Count specifically: how many produced a **confidently wrong verdict** — a misread that verified as an error the student didn't make

**Pass bar:** confidently-wrong rate at or near zero. Raw OCR accuracy matters much less than this number; a misread that surfaces as "I couldn't read that" is acceptable, a misread that surfaces as "you made a sign error" is not.

**If it fails:** switch OCR provider, or narrow the accepted notation, or make the parse-echo confirmation blocking. Do not proceed until this number is acceptable.

---

# Stage 9 — Feedback delivery

**Goal:** the verdict becomes words, with the confidence preserved.

## Tasks

9.1 Verdict → phrasing map, implemented as data not prose-in-code:

| Status | Confidence | Register |
|---|---|---|
| `KNOWN_ERROR` | STRUCTURAL | Direct, authored message verbatim, step named |
| `INCORRECT` | SYMBOLIC / NUMERIC | Direct, step named, counterexample optionally shown |
| `INCORRECT` | HEURISTIC | Hedged — "I think the issue is on line 3" |
| `UNKNOWN` | NONE | Ask, don't assert — "walk me through that line" |
| `NO_PROGRESS` | any | Nudge toward an action, no correction language |
| `WRONG_FORM` | any | Value confirmed, form requested |
| `CORRECT_*` | any | Brief acknowledgment, move on, no restatement |

9.2 The executor receives the verdict, the phrasing tier, and the authored message. It phrases within that tier. It cannot upgrade its own confidence — enforce this by not giving it the raw math to re-derive.

9.3 Step location: feedback references the student's own line number as displayed on their pad, not an internal index.

9.4 Hint escalation within a step: attempt 1 = point at the line, attempt 2 = name the operation, attempt 3 = reveal and move on.

9.5 Board mirrors what the pad submitted, so the tutor and student are looking at the same work.

9.6 Log every verdict with its phrasing to a review table for the confidently-wrong audit.

**Acceptance:** the fixture students produce correctly-tiered feedback. No hedged verdict is phrased as certain.

## ⛔ CHECKPOINT 9 — Confidently-wrong audit

**Agent stops here.** Post: the verdict/phrasing log from a full run of all three fixtures plus your own live session.

**Human does:**
- Work a full problem set on the iPad yourself, making deliberate errors of each authored type
- Also make errors the rubric doesn't anticipate
- Audit every piece of feedback: was anything asserted that wasn't verified?

**Pass bar:** zero confident assertions that weren't symbolically or structurally backed.

---

# Stage 10 — Course shell

**Goal:** a 6-week program, not a demo.

## Tasks

10.1 Student accounts (email + password, or magic link). Parent-visible from the same account for now. Minimal.

10.2 Enrollment in a course, with a start date generating a 6-week schedule of sessions.

10.3 Session resume: interrupted sessions restart where they stopped.

10.4 Progress model: per-segment mastery from verdict history — attempts, error types, time on step. Not a black box; it should be inspectable.

10.5 Student home screen: next session, days to exam, progress across the six weeks.

10.6 Parent view: sessions completed, time on task, topics struggled with. **No verbatim transcripts** — a student who knows a parent reads everything behaves differently.

10.7 Diagnostic session: the course's `diagnostic_problem_ids` run first and adjust which segments are emphasized. Keep this simple — reorder emphasis, don't regenerate the plan.

**Acceptance:** a student can enroll, complete week 1 across multiple sittings, and see progress.

## ⛔ CHECKPOINT 10 — Full week dry run

**Agent stops here.**

**Human does:**
- Complete an entire week of the course as a student, across at least three separate sittings
- Check that resume actually works after closing everything
- Look at the parent view and ask whether it justifies a monthly payment

**Pass bar:** you'd finish week 2 voluntarily.

---

# Stage 11 — Voice

**Goal:** the tutor speaks and listens. Sequenced last because it's the dominant cost line and the product must be good without it.

## Tasks

11.1 **TTS first.** ElevenLabs Flash streaming, fed from the executor's token stream sentence by sentence so speech starts before the turn completes.

11.2 Cache TTS for static content: authored teaching notes, common phrases, problem statements. These are prebuilt — most of what the tutor says on a given segment is knowable in advance. Pre-generate at authoring time where possible.

11.3 Speed control: discrete stops, driving both speech rate and text reveal rate together.

11.4 Mute and pause. Text must remain fully usable with audio off — voice is an addition, never a requirement.

11.5 **STT second.** Deepgram streaming from the board device. Push-to-talk before open-mic; open-mic in a room with a student writing is a false-trigger problem.

11.6 Barge-in: student speech interrupts TTS immediately.

11.7 Cost telemetry per session, split by TTS and STT. Report the new cost-per-session number against the pre-voice baseline.

**Acceptance:** a full session runs with voice. Cost per session measured. Session is fully usable muted.

## ⛔ CHECKPOINT 11 — Voice review

**Agent stops here.** Post: cost per session with voice, TTS cache hit rate, measured round-trip latency for a spoken student question.

**Human does:**
- Run a full session with voice on
- Judge the register — the failure mode is bubbly enthusiasm, listen for it
- Confirm speech doesn't fight the writing task (does it talk while the student is mid-problem?)
- Decide whether voice earns its cost

**Pass bar:** it sounds like a person tutoring, and the cost still clears unit economics.

---

# Stage 12 — Pilot hardening

**Goal:** safe to put in front of a real minor.

## Tasks

12.1 Privacy: data inventory (what's stored, where, how long), parental consent flow at signup, deletion on request, no student data in third-party model training paths. Confirm zero-retention settings on every API used.

12.2 Rate limits and per-session cost ceilings with graceful degradation, not a crash.

12.3 Error handling everywhere on the student path: model timeout, OCR failure, disconnect, verifier exception. Each has a defined student-facing behavior that never blames the student.

12.4 Session recording for eval: full transcripts, verdicts, timings, stroke captures — stored for your review, disclosed in the privacy policy.

12.5 Eval harness: replay recorded sessions against prompt or model changes and diff the outputs. This is the asset that makes iteration safe.

12.6 Telemetry dashboard: sessions started/completed, week-over-week return rate, confidently-wrong incidents, cost per session.

12.7 Deploy: frontend to Vercel, backend to a small always-on host. HTTPS on both, since Pointer Events and audio require secure context.

**Acceptance:** a stranger on a different network can complete a session. Nothing in the failure paths shows a stack trace to a student.

## ⛔ CHECKPOINT 12 — Pilot readiness

**Agent stops here.**

**Human does:**
- Full session on a network you don't control, on a device you didn't develop on
- Deliberately break things: kill wifi mid-problem, submit nonsense, close the pad
- Confirm the privacy flow is something you'd show a parent
- Confirm the telemetry captures the three numbers that matter: minutes per authored problem, confidently-wrong rate, week-3 return rate

**Then:** recruit 3–5 students. Everything before this was assumption.

---

## Summary of checkpoints

| # | Stage | Gate | Failure means |
|---|---|---|---|
| 1 | Content tooling | Authoring cost per problem | Cut scope before building |
| 2 | Curriculum | Pedagogical review of 6 weeks | Re-author the plan |
| 3 | Session engine | Transcript logic review | Fix the state machine |
| 4 | Executor | Register and cost | Iterate the persona prompt |
| 5 | Whiteboard | Visual pacing | Tune reveal and layout |
| 6 | Two-device | Broadcast latency | Fix transport |
| 7 | **Ink** | **Feels like paper** | **Fork to native iOS** |
| 8 | **OCR** | **Confidently-wrong ≈ 0** | **Swap provider or narrow notation** |
| 9 | Feedback | Confidence audit | Fix the phrasing tiers |
| 10 | Course shell | Full week dry run | Retention features missing |
| 11 | Voice | Register and cost | Ship without it |
| 12 | Hardening | Pilot readiness | Not safe for real students |

Checkpoints 7 and 8 are the ones that can kill the project. Everything before them is recoverable; those two are the differentiator itself. Do not let the agent past them on a "close enough."