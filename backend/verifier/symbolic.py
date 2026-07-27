"""Symbolic equivalence check: the expensive, most-certain layer of the cascade.

Expressions are compared by simplify(a - b) == 0 (falling back to a.equals(b)).
Equations are compared by solution set, never by direct structural equality --
"2x+4=10" and "x=3" are the same equation in the sense that matters here.

Every entry point is wrapped in a hard timeout. A timeout returns None, the
same as "I couldn't decide" -- it must never be allowed to block the caller
or be mistaken for a definite answer.
"""

import concurrent.futures
from typing import Optional

import sympy as sp

DEFAULT_TIMEOUT = 2.0

# Small, reused worker pool. Threads that time out are abandoned (Python has
# no safe way to hard-kill a thread); the pool absorbs that without the
# caller ever blocking on it.
_executor = concurrent.futures.ThreadPoolExecutor(max_workers=4)


def _run_with_timeout(fn, args, timeout):
    future = _executor.submit(fn, *args)
    try:
        return future.result(timeout=timeout)
    except concurrent.futures.TimeoutError:
        return None
    except Exception:
        return None


def symbolically_equal(a, b, variables=None, timeout: float = DEFAULT_TIMEOUT) -> Optional[bool]:
    """True/False when provably decided, None when it can't be (including timeout).

    a, b: sp.Expr, sp.Eq, or sp.Set (a solution set, e.g. from a parsed
    "x=2 or x=3" line).
    variables: optional list of variable names/symbols, used to pick the
    solve variable when comparing equations.
    """
    return _run_with_timeout(_symbolically_equal_impl, (a, b, variables), timeout)


def _symbolically_equal_impl(a, b, variables) -> Optional[bool]:
    a_is_eq_like = isinstance(a, (sp.Eq, sp.Set))
    b_is_eq_like = isinstance(b, (sp.Eq, sp.Set))
    if a_is_eq_like or b_is_eq_like:
        return _equations_equal(a, b, variables)
    return _expressions_equal(a, b)


def _expressions_equal(a, b) -> Optional[bool]:
    try:
        a = sp.sympify(a)
        b = sp.sympify(b)
    except Exception:
        return None

    try:
        diff = sp.simplify(a - b)
        if diff == 0:
            return True
        if diff.is_number:
            return False
    except Exception:
        pass

    try:
        result = a.equals(b)
    except Exception:
        result = None

    if result is None:
        return None
    return bool(result)


def _infer_variable(a, b, variables):
    candidates = set()
    for obj in (a, b):
        if isinstance(obj, sp.Eq):
            candidates |= obj.free_symbols

    if variables:
        names = [v if isinstance(v, str) else str(v) for v in variables]
        for c in candidates:
            if str(c) in names:
                return c
        if len(names) == 1:
            return sp.Symbol(names[0])

    if len(candidates) == 1:
        return next(iter(candidates))

    return None  # ambiguous (multi-variable) or no equation at all -- don't guess


def _to_solution_set(obj, var):
    if isinstance(obj, sp.Set):
        return obj
    if isinstance(obj, sp.Eq):
        # Solve over the reals only when the variable is *explicitly*
        # declared real (problem.assumptions); otherwise solve over the
        # complexes. Defaulting to Reals unconditionally would silently
        # turn any genuinely-complex-valued equation (e.g. x^2+4=0) into
        # an EmptySet -- indistinguishable from "solveset gave up" -- and
        # make it impossible to verify complex-number problems at all.
        domain = sp.S.Reals if var.is_real else sp.S.Complexes
        try:
            return sp.solveset(obj, var, domain=domain)
        except Exception:
            return None
    return None


def _finite_sets_equal(set_a, set_b) -> Optional[bool]:
    if len(set_a) != len(set_b):
        return False
    remaining = list(set_b)
    for ea in set_a:
        match_idx = None
        for i, eb in enumerate(remaining):
            try:
                if sp.simplify(ea - eb) == 0:
                    match_idx = i
                    break
            except Exception:
                continue
        if match_idx is None:
            return False
        remaining.pop(match_idx)
    return True


def _equations_equal(a, b, variables) -> Optional[bool]:
    var = _infer_variable(a, b, variables)
    if var is None:
        return None

    set_a = _to_solution_set(a, var)
    set_b = _to_solution_set(b, var)
    if set_a is None or set_b is None:
        return None

    if isinstance(set_a, sp.ConditionSet) or isinstance(set_b, sp.ConditionSet):
        return None

    if set_a == sp.EmptySet or set_b == sp.EmptySet:
        # a genuinely unsatisfiable equation is a valid (rare) case, but we
        # can't tell that apart from "solveset gave up" here -- don't guess.
        return None

    if isinstance(set_a, sp.FiniteSet) and isinstance(set_b, sp.FiniteSet):
        return _finite_sets_equal(set_a, set_b)

    try:
        if set_a == set_b:
            return True
    except Exception:
        pass

    try:
        sym_diff = set_a.symmetric_difference(set_b)
        simplified = sp.simplify(sym_diff)
        if simplified == sp.EmptySet:
            return True
        if isinstance(simplified, sp.FiniteSet):
            return False  # concretely nonempty difference -- definitely unequal
    except Exception:
        pass

    return None
