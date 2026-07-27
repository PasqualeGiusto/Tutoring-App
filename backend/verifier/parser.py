"""Turn a student's typed line into a ParseResult.

Never raises. A malformed input is a first-class outcome (ok=False), not an
exception and not a wrong answer.
"""

import re
from typing import Optional

import sympy as sp
from sympy.parsing.sympy_parser import (
    parse_expr,
    standard_transformations,
    implicit_multiplication_application,
    convert_xor,
)

from .models import ParseResult

_TRANSFORMATIONS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)

# Words that, if a student uses them as bare identifiers, would silently
# shadow a sympy builtin (e.g. "I" for imaginary unit, "S" for singleton
# registry) and produce a confusing parse. Not exhaustive; covers the
# collisions likely to show up in Algebra I.
_RESERVED_COLLISIONS = {"I", "E", "S", "N", "O", "Q", "C"}

_FUNCTION_NAMES = ("sin", "cos", "tan", "log", "ln", "exp", "sqrt")

_OR_SPLIT_RE = re.compile(r"\bor\b", re.IGNORECASE)


def _build_local_dict(variables, assumptions):
    local_dict = {}
    for name in variables:
        kwargs = assumptions.get(name, {}) if assumptions else {}
        local_dict[name] = sp.Symbol(name, **kwargs)
    return local_dict


def _find_ambiguities(raw: str, variables, free_symbols) -> list:
    ambiguities = []

    # "1/2x" (or "1/2 x", "3/4y", ...): could mean (1/2)*x or 1/(2*x).
    # implicit_multiplication_application reads it as (1/2)*x; flag the risk.
    for m in re.finditer(r"\b(\d+)\s*/\s*(\d+)\s*([a-zA-Z]\w*)", raw):
        num, den, var = m.group(1), m.group(2), m.group(3)
        ambiguities.append(
            f"read '{m.group(0)}' as ({num}/{den})*{var}, not 1/({den}*{var})"
        )

    # function name applied without parens, e.g. "sin x"
    for m in re.finditer(
        r"\b(" + "|".join(_FUNCTION_NAMES) + r")\s+([a-zA-Z]\w*)", raw
    ):
        ambiguities.append(
            f"read '{m.group(0)}' as {m.group(1)}({m.group(2)}); use parens to be explicit"
        )

    # adjacent digit-vs-exponent: a letter immediately followed by digits,
    # with no operator between, that produced a *new* symbol not in the
    # declared variable list (student likely meant an exponent, e.g. "x2"
    # for "x^2", but we parsed a distinct symbol named "x2").
    declared = set(variables)
    for m in re.finditer(r"\b([a-zA-Z])(\d+)\b", raw):
        candidate = m.group(0)
        if candidate in declared:
            continue
        if any(str(s) == candidate for s in free_symbols):
            ambiguities.append(
                f"read '{candidate}' as a new symbol, not {m.group(1)}^{m.group(2)}"
                f" -- use '^' for exponents"
            )

    return ambiguities


def _parse_single_equation_side(s: str, local_dict):
    # global_dict left as default (None) so parse_expr falls back to its
    # built-in sympy namespace -- passing {} strips out names like
    # 'Integer'/'Symbol' that the transformed token stream depends on.
    return parse_expr(
        s, local_dict=local_dict,
        transformations=_TRANSFORMATIONS, evaluate=True,
    )


def _echo(expr) -> str:
    try:
        return sp.sstr(expr)
    except Exception:
        return str(expr)


def parse(s: str, variables=None, assumptions=None) -> ParseResult:
    variables = variables or []
    assumptions = assumptions or {}

    if s is None or not str(s).strip():
        return ParseResult(
            ok=False, expr=None, is_equation=False, echo="",
            ambiguities=[], error="empty input",
        )

    raw = str(s).strip()
    local_dict = _build_local_dict(variables, assumptions)

    try:
        # Compound statement: "x=2 or x=3" -> treat as a solution set.
        if _OR_SPLIT_RE.search(raw):
            return _parse_or_clauses(raw, local_dict, variables)

        eq_count = raw.count("=")
        if eq_count > 1:
            return ParseResult(
                ok=False, expr=None, is_equation=False, echo="",
                ambiguities=[], error="multiple '=' signs are not supported",
            )

        if eq_count == 1:
            lhs_s, rhs_s = raw.split("=")
            lhs_s, rhs_s = lhs_s.strip(), rhs_s.strip()
            if not lhs_s or not rhs_s:
                return ParseResult(
                    ok=False, expr=None, is_equation=False, echo="",
                    ambiguities=[], error="incomplete equation",
                )
            lhs = _parse_single_equation_side(lhs_s, local_dict)
            rhs = _parse_single_equation_side(rhs_s, local_dict)
            expr = sp.Eq(lhs, rhs)
            ambiguities = _find_ambiguities(raw, variables, expr.free_symbols)
            return ParseResult(
                ok=True, expr=expr, is_equation=True,
                echo=_echo(expr), ambiguities=ambiguities, error=None,
            )

        # plain expression
        expr = _parse_single_equation_side(raw, local_dict)
        ambiguities = _find_ambiguities(raw, variables, expr.free_symbols)
        return ParseResult(
            ok=True, expr=expr, is_equation=False,
            echo=_echo(expr), ambiguities=ambiguities, error=None,
        )
    except Exception as e:
        return ParseResult(
            ok=False, expr=None, is_equation=False, echo="",
            ambiguities=[], error=f"could not parse: {e}",
        )


def _parse_or_clauses(raw: str, local_dict, variables) -> ParseResult:
    """Handle 'x=2 or x=3' style compound solution statements.

    Restricted to the case every clause is a simple `<symbol> = <value>`
    equation for the *same* symbol -- that covers "list the solutions"
    steps, which is all v1 needs. Anything more general falls through to
    ok=False rather than guessing at a meaning.
    """
    parts = [p.strip() for p in _OR_SPLIT_RE.split(raw) if p.strip()]
    if len(parts) < 2:
        return ParseResult(
            ok=False, expr=None, is_equation=False, echo="",
            ambiguities=[], error="malformed compound ('or') statement",
        )

    symbol_name = None
    values = []
    for part in parts:
        if part.count("=") != 1:
            return ParseResult(
                ok=False, expr=None, is_equation=False, echo="",
                ambiguities=[],
                error=f"clause '{part}' is not a simple '<var> = <value>' equation",
            )
        lhs_s, rhs_s = (p.strip() for p in part.split("="))
        if symbol_name is None:
            symbol_name = lhs_s
        elif lhs_s != symbol_name:
            return ParseResult(
                ok=False, expr=None, is_equation=False, echo="",
                ambiguities=[],
                error="'or' clauses refer to different symbols; not supported",
            )
        value = _parse_single_equation_side(rhs_s, local_dict)
        values.append(value)

    sym = local_dict.get(symbol_name, sp.Symbol(symbol_name))
    sol_set = sp.FiniteSet(*values)
    echo = " or ".join(f"{symbol_name} = {_echo(v)}" for v in values)
    return ParseResult(
        ok=True, expr=sol_set, is_equation=True, echo=echo,
        ambiguities=[f"interpreted as solution set for '{symbol_name}': {{{', '.join(_echo(v) for v in values)}}}"],
        error=None,
    )
