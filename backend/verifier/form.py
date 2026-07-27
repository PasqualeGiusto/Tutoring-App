"""Form checks: is the final answer in the shape the problem demands.

This is a separate question from correctness -- `x^2-4=0` and `(x-2)(x+2)=0`
have the same solution set, but only the second is "factored". Only run
against the final step, and only when the problem actually requires a form.
"""

from typing import Optional

import sympy as sp


def check_form(expr, requirement: Optional[str]) -> Optional[bool]:
    if expr is None or not requirement:
        return None
    try:
        if requirement == "factored":
            return _check_factored(expr)
        if requirement.startswith("solved_for:"):
            var_name = requirement.split(":", 1)[1]
            return _check_solved_for(expr, var_name)
        if requirement == "simplified":
            return _check_simplified(expr)
    except Exception:
        return None
    return None


def _check_factored(expr) -> Optional[bool]:
    if isinstance(expr, sp.Eq):
        if expr.rhs == 0:
            expr = expr.lhs
        elif expr.lhs == 0:
            expr = expr.rhs
        else:
            return None  # neither side is bare zero -- ambiguous which side to judge

    if isinstance(expr, sp.Mul):
        non_trivial = [f for f in expr.args if not f.is_number]
        if len(non_trivial) >= 2:
            return True
        return any(
            isinstance(f, sp.Pow) and f.exp.is_number and f.exp >= 2
            for f in non_trivial
        )
    if isinstance(expr, sp.Pow):
        return bool(expr.exp.is_number and expr.exp >= 2
                    and not expr.base.is_number and not expr.base.is_symbol)
    return False


def _matches_symbol(sym, var_name: str) -> bool:
    return isinstance(sym, sp.Symbol) and sym.name == var_name


def _check_solved_for(expr, var_name: str) -> Optional[bool]:
    if isinstance(expr, sp.FiniteSet):
        # a parsed "x=2 or x=3" solution set -- solved for var as long as
        # none of the listed values still contain the variable itself
        return all(
            not any(_matches_symbol(s, var_name) for s in v.free_symbols)
            for v in expr
        )

    if not isinstance(expr, sp.Eq):
        return False
    lhs_is_bare_var = _matches_symbol(expr.lhs, var_name)
    rhs_has_var = any(_matches_symbol(s, var_name) for s in expr.rhs.free_symbols)
    return bool(lhs_is_bare_var and not rhs_has_var)


def _check_simplified(expr) -> Optional[bool]:
    target = expr.lhs - expr.rhs if isinstance(expr, sp.Eq) else expr
    try:
        simplified = sp.simplify(target)
    except Exception:
        return None
    return sp.count_ops(simplified) >= sp.count_ops(target)
