# Authoring problems

Each problem is one JSON file under `algebra1/` or `algebra2/`. Run the
validator after every file (or batch):

```bash
cd backend && source .venv/bin/activate
python -m app.content.validate
```

A problem must pass every check before it counts as done: `problem_id | PASS`
in the table, no `failed_checks` cell.

## Schema

```json
{
  "id": "quad_04_discriminant",
  "topic_id": "quadratics",
  "statement": "Solve x^2 + 2x - 8 = 0 by factoring.",
  "statement_latex": null,
  "difficulty": 1,
  "variables": ["x"],
  "assumptions": {"x": {"real": true}},
  "estimated_minutes": 8,
  "final_form": "solved_for:x",
  "diagram_id": null,
  "regents_ref": "A.REI.4b",
  "chain": [
    {
      "id": "factor",
      "expr": "(x-2)(x+4)=0",
      "alternates": ["(x+4)(x-2)=0"],
      "known_errors": [
        {
          "expr": "(x+2)(x-4)=0",
          "message": "Check your signs: you need two numbers that multiply to -8 and add to 2, so one positive, one negative -- try -2 and 4, not 2 and -4."
        }
      ],
      "description": "Factor the quadratic into two binomials."
    },
    {
      "id": "solve",
      "expr": "x=2 or x=-4",
      "alternates": [],
      "known_errors": [],
      "description": "Apply the zero product property to each factor."
    }
  ]
}
```

Field notes:

- `topic_id` must be one of the strings in `content/topics.json` -- add a new
  one there if this problem introduces a topic that isn't seeded yet (it's a
  flat list today; Stage 2 will grow it into a real curriculum structure).
- `difficulty`: 1-3, your judgment call, no fixed rubric yet.
- `diagram_id`: leave `null` until Stage 2 authors real diagram assets --
  setting it to anything today will fail `diagram_id_resolves` by design.
- `known_errors`: write these yourself. Never copy a plausible-looking wrong
  answer without checking it's actually wrong -- the validator's
  `known_errors_not_correct` check catches the case where it's secretly
  equivalent to the correct step, but only that case; it can't catch "this
  isn't a mistake a real student would make."
- `alternates`: other forms of the *same* step that should also count as
  correct (reordered factors, equivalent equation forms). The validator
  checks these are actually equivalent to the parent step.
- `final_form`: one of `"factored"`, `"solved_for:<var>"`, `"simplified"`, or
  omit if the problem has none.

## What the validator actually checks

See `app/content/validate.py`'s module docstring for the full list and a
note on why chain reachability is checked directly (not by feeding chain
steps back through `verify()`, which would trivially always pass).
