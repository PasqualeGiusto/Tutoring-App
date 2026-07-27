import sympy as sp
from verifier.parser import parse


def test_fraction_implicit_mult():
    r = parse("1/2x", variables=["x"])
    assert r.ok
    x = sp.Symbol("x")
    assert sp.simplify(r.expr - x / 2) == 0
    assert r.ambiguities  # flagged as risky


def test_simple_linear_expr():
    r = parse("2x+1", variables=["x"])
    assert r.ok
    assert not r.is_equation
    x = sp.Symbol("x")
    assert sp.simplify(r.expr - (2 * x + 1)) == 0


def test_quadratic_equation():
    r = parse("x^2-4=0", variables=["x"])
    assert r.ok
    assert r.is_equation
    assert isinstance(r.expr, sp.Eq)


def test_factored_form():
    r = parse("(x+1)(x-2)", variables=["x"])
    assert r.ok
    x = sp.Symbol("x")
    assert sp.simplify(r.expr - (x + 1) * (x - 2)) == 0


def test_sqrt():
    r = parse("sqrt(x+1)", variables=["x"])
    assert r.ok
    x = sp.Symbol("x")
    assert sp.simplify(r.expr - sp.sqrt(x + 1)) == 0


def test_garbage_input_no_exception():
    r = parse("(x-2)(x-3", variables=["x"])
    assert not r.ok
    assert r.error is not None


def test_empty_input():
    r = parse("", variables=["x"])
    assert not r.ok
    assert r.error is not None


def test_multiple_equals_rejected():
    r = parse("x=2=3", variables=["x"])
    assert not r.ok


def test_or_clause_solution_set():
    r = parse("x=2 or x=3", variables=["x"])
    assert r.ok
    assert r.is_equation
    assert isinstance(r.expr, sp.FiniteSet)
    assert r.expr == sp.FiniteSet(2, 3)


def test_sin_without_parens_ambiguity():
    r = parse("sin x", variables=["x"])
    assert r.ok
    assert r.ambiguities


def test_echo_populated():
    r = parse("2x+1", variables=["x"])
    assert r.echo


def test_never_raises_on_weird_input():
    for bad in ["===", "((()", "x++", None if False else "", "1//x", "@#$%"]:
        r = parse(bad, variables=["x"])
        assert r.ok in (True, False)
