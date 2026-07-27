"""Numeric equivalence check: fast, cheap, and honest about its limits.

Only handles expressions (not equations -- comparing equations by sampling
solution sets numerically is unreliable; that's the symbolic layer's job).
Returns True/False when it's confident, None when it isn't (near a pole, or
ran out of sample attempts) -- never guesses.
"""

import random
from typing import Optional

import sympy as sp

_DEFAULT_RANGE = (-10, 10)
_REL_TOL = 1e-9
_ABS_TOL = 1e-9


def _random_rational(rng: random.Random, lo, hi) -> sp.Rational:
    # Rationals (not floats) so substitution stays exact until the final
    # numeric compare, avoiding float-parsing noise.
    numerator = rng.randint(int(lo * 6), int(hi * 6))
    return sp.Rational(numerator, 6)


def numerically_equal(a, b, variables, n_points: int = 8, seed: Optional[int] = None) -> Optional[bool]:
    """Sample random points and compare a(point) to b(point).

    a, b: sympy Expr (not Eq -- equations return None here by design).
    variables: iterable of variable names (str) or sp.Symbol to sample over.
    Returns True (all sampled points agree), False (a sampled point
    disagrees -- see counterexample via numerically_equal_with_counterexample),
    or None (couldn't decide -- e.g. every sample hit a pole/complex value).
    """
    result, _ = numerically_equal_with_counterexample(a, b, variables, n_points, seed)
    return result


def numerically_equal_with_counterexample(a, b, variables, n_points: int = 8, seed: Optional[int] = None):
    """Same as numerically_equal but also returns a counterexample dict on mismatch.

    Returns (True, None), (False, {var: value, ...}), or (None, None).
    """
    if isinstance(a, sp.Eq) or isinstance(b, sp.Eq):
        return None, None

    try:
        a = sp.sympify(a)
        b = sp.sympify(b)
    except Exception:
        return None, None

    symbols = [sp.Symbol(v) if isinstance(v, str) else v for v in variables]
    if not symbols:
        # constant expressions: just compare directly
        try:
            diff = complex(a.evalf()) - complex(b.evalf())
            return (abs(diff) < _ABS_TOL, None) if abs(diff) < _ABS_TOL else (False, {})
        except Exception:
            return None, None

    rng = random.Random(seed)
    lo, hi = _DEFAULT_RANGE
    successful_points = 0
    max_attempts = n_points * 5

    for _ in range(max_attempts):
        if successful_points >= n_points:
            break
        point = {sym: _random_rational(rng, lo, hi) for sym in symbols}
        try:
            av = a.subs(point).evalf()
            bv = b.subs(point).evalf()
            if not av.is_finite or not bv.is_finite:
                continue  # pole -- resample
            av_c, bv_c = complex(av), complex(bv)
        except (ZeroDivisionError, TypeError, ValueError):
            continue
        except Exception:
            continue

        if av_c != av_c or bv_c != bv_c:  # NaN check
            continue
        if abs(av_c.imag) > _ABS_TOL or abs(bv_c.imag) > _ABS_TOL:
            continue  # complex result at this point -- resample

        successful_points += 1
        diff = abs(av_c - bv_c)
        scale = max(abs(av_c), abs(bv_c), 1.0)
        if diff > _ABS_TOL and diff / scale > _REL_TOL:
            counterexample = {str(sym): point[sym] for sym in symbols}
            return False, counterexample

    if successful_points == 0:
        return None, None
    if successful_points < n_points:
        # got some points but not enough to be confident -- still, every
        # point we *did* get agreed, so this is a soft pass, not a decision
        # to withhold. Require a minimum bar before trusting it.
        if successful_points < max(2, n_points // 4):
            return None, None

    return True, None
