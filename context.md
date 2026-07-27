# Symbolic Step Verifier — v1 Build Spec

## What this is
A standalone Python library that takes a student's written step in a math problem and returns a structured verdict: is this step correct, and how confident are we. No web server, no OCR, no LLM calls. Pure logic, fully testable offline.

This module is the trust foundation of the product. A confidently-wrong verdict is worse than no verdict. Design accordingly: every path must be able to return "I don't know" rather than guess.

## Scope
- Target content: NY Regents Algebra I. Linear equations, systems, quadratics (factoring, completing the square, quadratic formula), exponents/radicals, basic functions.
- Input: strings (typed math or LaTeX-ish). Handwriting/OCR is a later layer that feeds this one.
- Output: a `Verdict` object.

## Explicitly out of scope for v1
- OCR / handwriting
- LLM-as-judge (define the interface, stub the implementation)
- Z3, Wolfram, SymEngine (leave escalation hooks, don't implement)
- Rule-based transition naming ("you distributed wrong") — v2
- Web API, persistence, UI
- Word problems / setup verification

## Core concepts (get these right, everything else follows)

**Three distinct questions.** Do not conflate them:
1. *Equivalence* — is the student's line mathematically the same as the expected one?
2. *Progress* — does it advance toward the solution, or is it a valid-but-useless rewrite?
3. *Form* — is the final answer in the required shape (factored, simplified, solved for a variable)?

**Equations are not expressions.** A student solving `2x + 4 = 10` writes a chain of *equations*. `2x + 4 = 10` and `x = 3` are not equivalent as expressions but represent the same solution set. Compare equations by solution set (`solveset`), expressions by `simplify(a - b) == 0`. Getting this wrong makes the whole module nonsense — handle it at the type level, not with ad-hoc branching.

**Parse failure is not a wrong answer.** `UNPARSEABLE` is a first-class outcome, never collapsed into `INCORRECT`. This is the single most important invariant in the module.

## Data model

```python
from enum import Enum
from dataclasses import dataclass
from typing import Optional
import sympy as sp

class Confidence(Enum):
    SYMBOLIC = "symbolic"      # CAS-proved. State as fact.
    NUMERIC = "numeric"        # random-point testing. Very high but not proof.
    STRUCTURAL = "structural"  # matched an authored chain entry.
    HEURISTIC = "heuristic"    # partial/uncertain. Hedge the phrasing.
    NONE = "none"              # could not verify.

class Status(Enum):
    CORRECT_EXPECTED    = "correct_expected"     # matches the canonical next step
    CORRECT_ALTERNATE   = "correct_alternate"    # valid, different route
    NO_PROGRESS         = "no_progress"          # equivalent to prior line, no advance
    KNOWN_ERROR         = "known_error"          # matches an authored wrong-turn
    INCORRECT           = "incorrect"            # not equivalent to expected state
    WRONG_FORM          = "wrong_form"           # right value, wrong shape
    UNPARSEABLE         = "unparseable"
    UNKNOWN             = "unknown"              # verifier could not decide

@dataclass
class ParseResult:
    ok: bool
    expr: Optional[sp.Basic]        # Expr or Eq
    is_equation: bool
    echo: str                       # human-readable render of what we parsed
    ambiguities: list[str]          # e.g. "read '1/2x' as (1/2)*x"
    error: Optional[str]

@dataclass
class Verdict:
    status: Status
    confidence: Confidence
    method: str                     # which checker decided, for debugging
    parse_echo: str                 # always populated when parse succeeded
    counterexample: Optional[dict]  # e.g. {"x": -2} where the step fails
    rubric_message: Optional[str]   # authored feedback text, if KNOWN_ERROR
    detail: str
```

## Problem schema

Problems are authored data, not generated at runtime.

```python
@dataclass
class ExpectedStep:
    id: str
    expr: str                       # canonical form of the state after this step
    alternates: list[str]           # other acceptable forms of the same state
    known_errors: list["KnownError"]
    description: str                # what the student is doing here

@dataclass
class KnownError:
    expr: str                       # the wrong line students commonly write
    message: str                    # authored feedback (do not generate this)

@dataclass
class Problem:
    id: str
    statement: str
    variables: list[str]
    assumptions: dict[str, dict]    # e.g. {"x": {"real": True}}
    chain: list[ExpectedStep]
    final_form: Optional[str]       # "factored" | "solved_for:x" | "simplified" | None
```

## Architecture: cascade, cheapest and most certain first

```
parse(student_line)
  └─ fail → UNPARSEABLE (stop; never guess)

match_authored(parsed, problem, current_index)
  ├─ matches expected next → CORRECT_EXPECTED / STRUCTURAL
  ├─ matches an alternate  → CORRECT_ALTERNATE / STRUCTURAL
  └─ matches known_error   → KNOWN_ERROR / STRUCTURAL (+ rubric_message)

numeric_check(parsed, expected_state)
  └─ clearly unequal → INCORRECT / NUMERIC (+ counterexample)

symbolic_check(parsed, expected_state)   # with timeout
  ├─ equivalent  → CORRECT_ALTERNATE / SYMBOLIC
  ├─ not equiv   → INCORRECT / SYMBOLIC
  └─ timeout/None → fall through

escalate(...)   # stub: returns UNKNOWN / NONE in v1
```

Also run, after any "correct" verdict:
- `progress_check` — if the student's state is equivalent to the *previous* line, downgrade to `NO_PROGRESS`.
- `form_check` — only on the final step, and only if `problem.final_form` is set.

## Build order

Do these in sequence. Write the tests for each before the implementation, and do not weaken a test to make it pass — if a test is wrong, say so explicitly and ask.

### 1. `parser.py`
- `parse(s: str, variables, assumptions) -> ParseResult`
- Use `sympy.parsing.sympy_parser.parse_expr` with `implicit_multiplication_application` and `convert_xor` transformations enabled so `2x` and `x^2` work.
- Detect `=` and produce `sp.Eq`. Reject multiple `=` signs.
- Populate `echo` by rendering the parsed object back to a string. This is how a student sees what we thought they wrote.
- Populate `ambiguities` for known-risky inputs: `1/2x`, `sin x` without parens, adjacent-digit-vs-exponent cases.
- Never raise. Always return a `ParseResult`.

**Acceptance:** `1/2x`, `2x+1`, `x^2-4=0`, `(x+1)(x-2)`, `sqrt(x+1)` all parse with correct `is_equation` and a sensible echo. Garbage input returns `ok=False` with a message, no exception.

### 2. `numeric.py`
- `numerically_equal(a, b, variables, n_points=8) -> bool | None`
- Sample random rationals in a sensible range, avoiding poles (catch `ZeroDivisionError` / complex results, resample; give up after N attempts and return `None`).
- Compare with relative tolerance.
- On mismatch, return the failing substitution so it can go in `counterexample`.
- For equations: compare solution sets numerically is unreliable — return `None` for equations in v1 and let the symbolic layer handle them.

**Acceptance:** correctly separates `(x+1)^2` from `x^2+1`, identifies `(x+1)^2` ≡ `x^2+2x+1`, returns `None` rather than a wrong answer near poles.

### 3. `symbolic.py`
- `symbolically_equal(a, b) -> bool | None`
- Expressions: `sp.simplify(a - b) == 0`, fall back to `a.equals(b)`.
- Equations: compare `solveset(eq, var)` for equality; handle `ConditionSet` and empty-set results by returning `None`, not `False`.
- **Every call wrapped in a hard timeout** (use `concurrent.futures` with a worker, or `stopit`). Default 2 seconds. Timeout returns `None`, never blocks.
- Apply `problem.assumptions` when creating symbols.

**Acceptance:** proves `(x+1)^2 ≡ x^2+2x+1`; proves `2x+4=10` and `x=3` have the same solution set; returns `None` (not `False`) on a deliberately nasty expression that exceeds the timeout.

### 4. `matcher.py`
- `match_authored(parsed, problem, current_index) -> Verdict | None`
- Compare against `chain[current_index+1].expr`, its `alternates`, and all `known_errors`, using the equivalence helpers.
- Also scan a small window ahead (2-3 steps) so a student who skips ahead correctly isn't marked wrong. Return the matched index so the session can advance.

**Acceptance:** authored known-error line returns `KNOWN_ERROR` with the authored message. A student skipping two correct steps advances rather than failing.

### 5. `verifier.py`
- `verify(student_line: str, problem: Problem, current_index: int, previous_line: Optional[str]) -> Verdict`
- Implements the cascade above, in order, short-circuiting.
- Includes `progress_check` and `form_check`.
- Every returned `Verdict` must have a populated `method` field naming which checker decided.

**Acceptance:** the full golden test suite below passes.

### 6. `cli.py`
```
python -m verifier.cli --problem problems/quad_01.json --interactive
```
Reads a problem file, prompts for lines one at a time, prints the verdict as a table: status, confidence, method, parse echo, counterexample, message. This is the tool used to manually beat on the verifier before any UI exists.

### 7. `form.py` (last)
- `check_form(expr, requirement) -> bool | None`
- Support `"factored"` (top-level is `Mul` of non-trivial factors), `"solved_for:x"` (is `Eq`, lhs is the bare symbol, rhs doesn't contain it), `"simplified"` (heuristic: `simplify(expr)` has no fewer ops than `expr` — mark `HEURISTIC` confidence).

## Golden test suite

Put these in `tests/test_golden.py` as parametrized cases. This suite *is* the specification — treat a failure as a real bug, not a test to adjust.

Problem: solve `x^2 - 5x + 6 = 0` by factoring. Chain: `(x-2)(x-3)=0` → `x=2 or x=3`.

| Student line | Expected status | Expected confidence |
|---|---|---|
| `(x-2)(x-3)=0` | CORRECT_EXPECTED | STRUCTURAL |
| `(x-3)(x-2)=0` | CORRECT_EXPECTED | STRUCTURAL or SYMBOLIC |
| `(x+2)(x+3)=0` | KNOWN_ERROR (sign flip) | STRUCTURAL |
| `x^2-5x+6=0` | NO_PROGRESS | any |
| `(x-1)(x-6)=0` | INCORRECT | NUMERIC or SYMBOLIC |
| `x=2 or x=3` | CORRECT_EXPECTED (final) | STRUCTURAL |
| `x=2` | (partial — decide and document) | — |
| `(x-2)(x-3` | UNPARSEABLE | NONE |
| `` (empty) | UNPARSEABLE | NONE |

Problem: solve `2x + 4 = 10`.

| Student line | Expected status |
|---|---|
| `2x=6` | CORRECT_EXPECTED |
| `x=3` | CORRECT_EXPECTED (skip-ahead) |
| `2x=14` | KNOWN_ERROR (added instead of subtracted) |
| `4=10-2x` | CORRECT_ALTERNATE |
| `x=5` | INCORRECT (dropped the 4) |

Plus these invariants as separate tests:
- No input, however malformed, raises an uncaught exception.
- No `verify()` call takes longer than 3 seconds wall-clock.
- `UNPARSEABLE` never carries a confidence above `NONE`.
- A verdict of `INCORRECT` at `SYMBOLIC` or `NUMERIC` confidence always populates `counterexample` when the check produced one.
- Every `Verdict` has a non-empty `method`.

## Non-negotiable invariants
1. Parse failure never becomes a correctness judgment.
2. Every symbolic call is timeout-bounded.
3. "Unknown" is always available as an output. No path is forced to choose correct/incorrect.
4. Confidence is never inflated. A numeric check does not report `SYMBOLIC`.
5. `parse_echo` is populated on every parsed input so a misread is visible downstream rather than silent.

## Deliverables
- Package under `verifier/` with the modules above
- `tests/` with the golden suite, all passing
- 2-3 authored problem JSON files under `problems/`
- `README.md`: how to run the CLI, how to author a new problem file
- No dependencies beyond `sympy`, `pytest`, and a timeout helper

## Notes for the implementing agent
- Prefer clarity over cleverness; this module will be read and modified often.
- Do not add an LLM fallback, a web layer, or extra verification backends. Leave `escalate()` as a documented stub.
- If a golden test case seems wrong, stop and flag it rather than editing it.
- Report at the end: which cases required which layer of the cascade, and any case where SymPy timed out or returned `None`. That distribution tells us where the real cost and risk sit.