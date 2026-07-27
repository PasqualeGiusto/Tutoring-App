import sympy as sp
from verifier.numeric import numerically_equal, numerically_equal_with_counterexample

x = sp.Symbol("x")


def test_separates_unequal_expressions():
    a = (x + 1) ** 2
    b = x ** 2 + 1
    result = numerically_equal(a, b, ["x"], seed=1)
    assert result is False


def test_identifies_equal_expressions():
    a = (x + 1) ** 2
    b = x ** 2 + 2 * x + 1
    result = numerically_equal(a, b, ["x"], seed=1)
    assert result is True


def test_returns_none_at_pole_everywhere():
    # 1/(x - x) is undefined for every substitution -- every sample should
    # be skipped, and the function must admit it doesn't know rather than
    # guessing.
    a = 1 / (x - x)
    b = sp.Integer(0)
    result = numerically_equal(a, b, ["x"], seed=1)
    assert result is None


def test_equations_return_none():
    eq_a = sp.Eq(x, 2)
    eq_b = sp.Eq(x, 2)
    result = numerically_equal(eq_a, eq_b, ["x"], seed=1)
    assert result is None


def test_counterexample_on_mismatch():
    a = x ** 2
    b = x ** 2 + 1
    result, counterexample = numerically_equal_with_counterexample(a, b, ["x"], seed=1)
    assert result is False
    assert counterexample is not None
    assert "x" in counterexample
    # verify it actually is a counterexample
    val = counterexample["x"]
    assert sp.simplify(a.subs(x, val) - b.subs(x, val)) != 0


def test_never_raises_on_random_inputs():
    exprs = [1 / x, sp.sqrt(x), sp.log(x), x / (x - 1)]
    for a in exprs:
        for b in exprs:
            result = numerically_equal(a, b, ["x"], seed=2)
            assert result in (True, False, None)
