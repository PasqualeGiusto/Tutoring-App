import time
import sympy as sp
from verifier.symbolic import symbolically_equal, _run_with_timeout

x = sp.Symbol("x")


def test_proves_expression_equivalence():
    a = (x + 1) ** 2
    b = x ** 2 + 2 * x + 1
    assert symbolically_equal(a, b) is True


def test_disproves_expression_equivalence():
    a = (x + 1) ** 2
    b = x ** 2 + 1
    assert symbolically_equal(a, b) is False


def test_equation_solution_set_equivalence():
    eq_a = sp.Eq(2 * x + 4, 10)
    eq_b = sp.Eq(x, 3)
    assert symbolically_equal(eq_a, eq_b, variables=["x"]) is True


def test_equation_solution_set_inequivalence():
    eq_a = sp.Eq(2 * x + 4, 10)
    eq_b = sp.Eq(x, 5)
    assert symbolically_equal(eq_a, eq_b, variables=["x"]) is False


def test_quadratic_factored_vs_solutions():
    eq_a = sp.Eq((x - 2) * (x - 3), 0)
    solution_set = sp.FiniteSet(2, 3)
    assert symbolically_equal(eq_a, solution_set, variables=["x"]) is True


def test_partial_solution_set_not_equal():
    solution_set_full = sp.FiniteSet(2, 3)
    solution_set_partial = sp.FiniteSet(2)
    assert symbolically_equal(solution_set_full, solution_set_partial, variables=["x"]) is False


def test_timeout_returns_none_and_does_not_block():
    def slow(*_args):
        time.sleep(5)
        return True

    start = time.time()
    result = _run_with_timeout(slow, (), 0.3)
    elapsed = time.time() - start
    assert result is None
    assert elapsed < 2.0


def test_nasty_expression_within_wallclock_budget():
    # A deliberately large expansion that would be slow to simplify twice
    # over; the important thing is this returns (possibly None) well within
    # budget, never hangs.
    big_a = sp.expand((x + 1) ** 60)
    big_b = sp.expand((x + 2) ** 60)
    start = time.time()
    result = symbolically_equal(big_a, big_b, timeout=1.0)
    elapsed = time.time() - start
    assert result in (True, False, None)
    assert elapsed < 3.0
