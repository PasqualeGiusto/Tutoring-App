# Symbolic Step Verifier (v1)

A standalone Python library that takes a student's typed line of algebra and
returns a structured verdict: is this step correct, how confident is the
verifier, and why. No web server, no OCR, no LLM calls -- pure logic, fully
testable offline. See `../../context.md` for the full build spec this
implements.

This module lives at `backend/verifier/` inside the larger tutor backend
(see `backend/README.md` for the FastAPI app). All commands below are run
from `backend/`, not from this directory.

## Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

No other dependencies. Python 3.9+ (built and tested on 3.9.6 / sympy 1.14).

## Running the tests

```bash
source .venv/bin/activate
pytest -q
```

`tests/test_golden.py` is the spec's golden suite and should be treated as
the source of truth -- a failure there is a real bug.

## Running the CLI

```bash
python -m verifier.cli --problem content/problems/algebra1/quad_01.json --interactive
```

Type one step at a time; the tool prints a table (status, confidence,
method, parse echo, counterexample, message) after each line. Type `quit`
to exit early. Without `--interactive` it just loads and describes the
problem file, as a quick sanity check.

Example session:

```
[step 1] > (x-2)(x-3)=0
status             | confidence   | method                | parse_echo              | ...
correct_expected   | structural   | matcher:expected_step  | Eq((x - 2)*(x - 3), 0) | ...

[step 2] > x=2 or x=3
status             | confidence   | method                | parse_echo    | ...
correct_expected   | structural   | matcher:expected_step  | x = 2 or x = 3 | ...

Problem complete.
```

## Problem library

Problems are organized by course under `content/problems/`:

- `content/problems/algebra1/` -- 8 problems covering every strand in the v1 scope:
  linear equations (`linear_01`), a system of linear equations by
  substitution (`systems_01`), quadratics by factoring / completing the
  square / the quadratic formula (`quad_01`, `quad_02_completing_square`,
  `quad_03_quadratic_formula`), exponent rules (`exponents_01`), a radical
  equation (`radical_01`), and function evaluation (`function_eval_01`).
- `content/problems/algebra2/` -- 10 problems covering Regents Algebra II: a
  rational equation (`rational_01`), an exponential equation
  (`exponential_01`), a logarithmic equation with an extraneous root
  (`logarithmic_01`), complex-number solutions (`complex_01`), a radical
  equation with an extraneous root (`radical_02_extraneous`), cubic
  factoring (`polynomial_01`), rational exponents (`rational_exponents_01`),
  an arithmetic sequence formula (`sequence_01`), function
  composition/transformation (`function_transform_01`), and a
  linear-quadratic system (`system_quadratic_01`).

Calculus I is explicitly **not** covered -- see "Known limitations" below.

## Authoring a new problem file

Problems are plain JSON, loaded with `verifier.problem.load_problem`. See
any file under `content/problems/algebra1/` or `content/problems/algebra2/` for worked
examples. Shape:

```json
{
  "id": "unique_id",
  "statement": "Solve ... (shown to the student, not parsed)",
  "variables": ["x"],
  "assumptions": {"x": {"real": true}},
  "chain": [
    {
      "id": "step_id",
      "expr": "the canonical form of the state after this step",
      "alternates": ["other acceptable ways to write the same state"],
      "known_errors": [
        {"expr": "a common wrong line", "message": "authored feedback, shown verbatim"}
      ],
      "description": "what the student is doing at this step"
    }
  ],
  "final_form": "solved_for:x"
}
```

Notes for authors:

- **`expr` / `alternates` are matched structurally**, not just
  mathematically. `(x-2)(x-3)=0` and `(x-3)(x-2)=0` match automatically
  (sympy canonicalizes factor order), but `2x=6` and `6=2x` do **not** --
  if you want a rearranged form accepted at STRUCTURAL confidence, list it
  explicitly under `alternates` (see `linear_01.json`'s `"4=10-2x"`). A
  mathematically-valid rearrangement you didn't anticipate will still be
  accepted -- just via the symbolic fallback layer, at SYMBOLIC confidence
  instead of STRUCTURAL. See "Why structural, not semantic, matching" below
  for why this is deliberate.
- **`known_errors` are only checked against the immediate next step**
  (`chain[current_index+1]`), not the lookahead window used for skip-ahead
  matching. Author them on the step where the mistake would actually occur.
- A multi-solution final answer is written as `"x=2 or x=3"` -- the parser
  turns this into a solution set. `final_form: "solved_for:x"` accepts this
  form as long as none of the listed values still contain the variable.
- `final_form` is only checked on the step where a match lands on the
  **last** entry of `chain`.
- Keep `alternates` lists short. Each one costs a comparison inside the 3s
  wall-clock budget for `verify()`.
- **Don't author two consecutive chain steps that differ only by something
  sympy auto-canonicalizes at parse time**, or the second one will silently
  register as `NO_PROGRESS` for a student who wrote it correctly. Sympy
  auto-collapses, unconditionally, at construction time (no `simplify()`
  call needed to trigger it):
  - a numeric coefficient distributed across a sum: `x-(5-x)` parses
    straight to `2*x - 5`.
  - a bare numeric power: `2^3` parses straight to `8`.
  - a radical with a perfect-square factor, and the fraction it sits in:
    `(4+sqrt(40))/4` parses straight to `1 + sqrt(10)/2`.
  - a product of the same base with rational exponents: `x^(1/2)*x^(3/2)`
    parses straight to `x^2`.
  - any expression with zero free variables: `-2*(-3)+5` parses straight
    to `11`.

  None of this is optional or configurable -- it's sympy's `Add`/`Mul`/`Pow`
  constructors doing their normal job. What sympy does *not* auto-collapse
  (and so *is* safe to split across chain steps) is a product of sums
  (`(x-2)(x-3)` stays factored, does not become `x^2-5x+6`) or moving terms
  across an `=` sign (`Eq` never auto-rebalances). If a "step" you want to
  author is really just "the same value written two ways" by sympy's
  reckoning, author it as a single step instead -- see
  `quad_03_quadratic_formula.json` and `exponential_01.json`, which were
  originally two-step and got collapsed to one for exactly this reason.

## Design notes

### Why structural, not semantic, matching in `matcher.py`

The spec's core principle is "compare equations by solution set, not
structure." That's correct for deciding *correctness*, but it cannot be the
criterion for deciding *which authored step a line matches* or *whether the
student made progress* -- because every valid step in a one-variable
equation-solving chain has, by construction, the same solution set as every
other step and the final answer. If matching used solution-set equivalence,
`match_authored` could never distinguish "wrote exactly the expected line"
from "wrote a wildly different-looking but equally valid rearrangement" --
everything in the chain would tie for first place.

So:
- `matcher.py` matches against authored `expr`/`alternates`/`known_errors`
  using **structural equality** of the parsed sympy objects (after sympy's
  own automatic canonicalization -- argument sorting, like-term combining --
  but no `expand`/`factor`/`solveset`). A hit here is `Confidence.STRUCTURAL`
  by definition (matched authored data), regardless of how "deep" the
  comparison was.
- `progress_check` also uses structural equality against the *previous*
  line, for the same reason: solveset equivalence can't tell "you restated
  the same equation" apart from "you factored it" -- both are perfectly
  solveset-equivalent to the starting line.
- Only the **verifier's fallback layer** (`numeric_check` /
  `symbolic_check`, when nothing in the chain matches structurally) uses
  true mathematical equivalence -- appropriately, since that's exactly the
  question "is this correct, even if the author didn't anticipate this
  exact form" needs answered, and it's tagged `NUMERIC`/`SYMBOLIC`
  confidence rather than `STRUCTURAL` to reflect that.

### Documented judgment call: partial solutions

The golden spec flags `x=2` (for `x^2-5x+6=0`, where the required final
answer is `x=2 or x=3`) as "(partial -- decide and document)". There's no
`PARTIAL` status in the v1 model. Decision: since `x=2` is not equivalent
(as a solution set) to the required `{2, 3}`, and it doesn't match the
*previous* line either, it falls out as `INCORRECT` at `SYMBOLIC`
confidence -- a true-but-incomplete answer is still not the required state.
See `tests/test_golden.py::test_quadratic_partial_solution_x_equals_2`.

### `escalate()`

`verifier.verifier.escalate()` is the documented v1 stub for a future CAS
(Z3, Wolfram) or LLM-judge backend. It always returns `UNKNOWN` /
`Confidence.NONE`. Do not implement it as part of v1 -- see `context.md`.

### Bug found and fixed while authoring Algebra II problems: complex domain

`symbolic.py`'s equation-vs-equation comparison originally hardcoded
`solveset(eq, var, domain=S.Reals)`. That's invisible for every Algebra I
problem (all real-valued), but it silently breaks any equation whose
solutions are genuinely complex: `x^2+4=0` has no real solutions, so
solveset over `S.Reals` returns `EmptySet` for *both* sides being compared,
and the existing "can't tell a genuine empty solution set apart from
solveset giving up" guard turns that into `None` (uncertain) -- meaning the
symbolic fallback layer could never confirm a complex-number answer that
the matcher didn't structurally recognize. Fixed to pick the domain from
the variable's assumptions: `S.Reals` only when the problem explicitly
declares `"real": true`, `S.Complexes` otherwise (see `complex_01.json`,
which intentionally omits it). All existing real-valued problems declare
`real: true` and are unaffected; verified via the full test suite plus a
direct check with an unconstrained symbol before and after the fix.

### Known limitation: logarithmic equations and `ConditionSet`

`sympy.solveset` cannot fully solve some logarithmic equations
symbolically -- e.g. `log(x) + log(x-3) = 1` (see `logarithmic_01.json`)
comes back as a `ConditionSet` rather than a `FiniteSet`, which
`symbolic.py` correctly treats as "uncertain" (`None`) rather than guessing.
Practical effect: exact/known-error/alternate matching for this problem
still works fine (the matcher never calls `solveset`, only structural
equality), but a mathematically-valid rearrangement of the *original*
equation that the author didn't anticipate as an `alternate` would fall
through to `UNKNOWN` instead of being confirmed correct. This is the
system correctly admitting it doesn't know rather than guessing -- exactly
the invariant the spec asks for -- but it's a real coverage gap worth
knowing about if more logarithmic problems are added.

## Layer distribution report (v1 golden suite)

Which layer of the cascade actually decided each golden case, run against
the current implementation:

| Layer | Cases decided |
|---|---|
| `parser` (`UNPARSEABLE`) | empty input, unclosed paren |
| `matcher` (`STRUCTURAL`) | exact/reordered factor matches, known errors, exact skip-ahead, listed alternates |
| `numeric_check` | none in the golden suite -- all golden comparisons involve at least one equation, and `numerically_equal` deliberately returns `None` for equations (see `numeric.py`); numeric only fires on plain-expression alternates the matcher didn't structurally catch |
| `symbolic_check` | the un-anticipated-but-valid rearrangement (`x^2-5x+6=0` vs its factored form → `CORRECT_ALTERNATE`, then downgraded by `progress_check`), the wrong-roots case (`(x-1)(x-6)=0` → `INCORRECT`), the partial-solution case (`x=2` → `INCORRECT`) |
| `escalate` (`UNKNOWN`) | none in the golden suite -- no case in the authored problems produced a genuine sympy timeout or an undecidable `solveset` result |

No golden case hit the 2s symbolic timeout or came back `None` from
`solveset`/`simplify`. The deliberately-nasty case in
`test_verify_never_exceeds_three_seconds` (`(x-1)**40 - (x-2)**40`) and the
synthetic pole case in `test_numeric.py` exercise those paths directly, and
`test_symbolic.py::test_timeout_returns_none_and_does_not_block` proves the
timeout mechanism itself returns `None` promptly rather than hanging --
but for the algebra-I-scale problems in `content/problems/`, `sympy` resolves
everything well within budget. The real cost/risk in this module is
concentrated in equation-vs-equation `solveset` comparisons (the only path
that can't fall back to numeric sampling) -- that's the layer worth
watching if future problems introduce messier equations (e.g. higher-degree
radicals, systems).

## Non-negotiable invariants (all covered by tests)

1. Parse failure never becomes a correctness judgment (`UNPARSEABLE` is
   never `INCORRECT`).
2. Every symbolic call is timeout-bounded (`symbolic.py`, default 2s); a
   timeout returns `None`, never blocks or raises.
3. `Status.UNKNOWN` is always a reachable output (`escalate()`).
4. Confidence is never inflated: `numeric_check` never reports `SYMBOLIC`;
   a chain match always reports `STRUCTURAL`, even when the comparison
   under the hood needed the symbolic layer.
5. `parse_echo` is populated on every parsed input.
6. No `verify()` call exceeds 3 seconds wall-clock (enforced with an
   internal deadline budget threaded through the cascade, on top of the
   per-call symbolic timeout).

## Out of scope for v1

OCR/handwriting, LLM-as-judge (interface stubbed via `escalate()`), Z3 /
Wolfram / SymEngine, rule-based transition naming, web API, persistence,
UI, word problems / setup verification. See `context.md`.
