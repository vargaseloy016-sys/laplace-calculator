import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import sympy as sp
from app import app
from engine.parser import t, s, safe_parse
from engine.laplace import solve_direct, solve_inverse, solve_convolution
from engine.ode import solve_ode_system
from engine.plotting import sample_curve, analyze_poles_zeros


class TestParser(unittest.TestCase):
    def test_implicit_multiplication_and_aliases(self):
        expr = safe_parse("3t^2 + 2sen(2t) + ln(t+1) + e^(-t)", t)
        expected = 3 * t**2 + 2 * sp.sin(2 * t) + sp.log(t + 1) + sp.exp(-t)
        self.assertEqual(sp.simplify(expr - expected), 0)

    def test_heaviside_and_dirac(self):
        expr = safe_parse("u(t-2)*(t-2)^2 + 3delta(t-1)", t)
        self.assertTrue(expr.has(sp.Heaviside))
        self.assertTrue(expr.has(sp.DiracDelta))

    def test_blocks_unsafe_syntax(self):
        for bad in ["__import__('os').system('dir')", "t.__class__", "open('app.py')", "9**999"]:
            with self.assertRaises(ValueError):
                safe_parse(bad, t)


class TestLaplaceEngine(unittest.TestCase):
    def test_direct_complex_expression(self):
        expr = safe_parse("t^2 * exp(-t) * cos(t)", t)
        res = solve_direct(expr)
        expected = sp.laplace_transform(expr, t, s, noconds=True)
        self.assertEqual(sp.simplify(res["result_expr"] - expected), 0)
        self.assertGreaterEqual(len(res["steps"]), 3)

    def test_direct_piecewise(self):
        expr = safe_parse("Piecewise((t, t < 2), (2, t >= 2))", t)
        res = solve_direct(expr)
        self.assertFalse(res["result_expr"].has(sp.LaplaceTransform))

    def test_direct_bessel(self):
        expr = safe_parse("besselj(0, t)", t)
        res = solve_direct(expr)
        self.assertEqual(sp.simplify(res["result_expr"] - 1 / sp.sqrt(s**2 + 1)), 0)

    def test_inverse_partial_fractions_and_irreducible(self):
        for raw in [
            "(3s+7)/((s-1)*(s+2)*(s+3))",
            "(2s+5)/(s^2+4s+13)",
            "(s+1)/(s+2)^3",
            "s/(s^2+4)^2",
            "exp(-2s)/(s*(s+1))",
        ]:
            expr = safe_parse(raw, s)
            res = solve_inverse(expr)
            self.assertTrue(res["verified"], f"Falló verificación para {raw}: {res['result_expr']}")
            self.assertFalse(res["result_expr"].has(sp.InverseLaplaceTransform))

    def test_convolution(self):
        f = safe_parse("exp(-t)", t)
        g = safe_parse("sin(t)", t)
        res = solve_convolution(f, g)
        self.assertTrue(res["verified"])
        expected = (sp.exp(-t) + sp.sin(t) - sp.cos(t)) / 2
        self.assertEqual(sp.simplify(res["conv_t"] - expected), 0)


class TestODESolver(unittest.TestCase):
    def test_second_order_damped(self):
        res = solve_ode_system("y'' + 4y' + 13y = 20exp(-t)cos(2t)", "y(0)=1, y'(0)=0")
        self.assertTrue(res["verified"])
        self.assertFalse(res["symbolic_ics"])

    def test_resonance_ode(self):
        res = solve_ode_system("y'' + 4y = 8cos(2t)", "y(0)=0, y'(0)=0")
        self.assertTrue(res["verified"])
        self.assertEqual(sp.simplify(res["t_solutions"]["y"] - 2 * t * sp.sin(2 * t)), 0)

    def test_impulse_and_step_ode(self):
        res = solve_ode_system("y'' + 2y' + 5y = delta(t-pi) + u(t-1)", "y(0)=0, y'(0)=0")
        self.assertTrue(res["verified"])

    def test_third_order_ode(self):
        res = solve_ode_system("y''' - 3y'' + 3y' - y = t^2*exp(t)", "y(0)=1, y'(0)=0, y''(0)=-2")
        self.assertTrue(res["verified"])

    def test_integro_differential(self):
        res = solve_ode_system("y' + 2y + int(y) = exp(-t)", "y(0)=1")
        self.assertTrue(res["verified"])

    def test_coupled_system_2x2(self):
        res = solve_ode_system("x' = 2x - y + exp(-t); y' = x + 2y", "x(0)=1, y(0)=0")
        self.assertTrue(res["verified"])
        self.assertEqual(res["dep_vars"], ["x", "y"])

    def test_symbolic_ics_when_omitted(self):
        res = solve_ode_system("y'' + 4y = 0", "")
        self.assertTrue(res["symbolic_ics"])
        self.assertTrue(res["verified"])


class TestPlottingAndPolesZeros(unittest.TestCase):
    def test_sample_curve_specials(self):
        expr = safe_parse("u(t-1) + 2delta(t-2) + besselj(0, t)", t)
        curve = sample_curve(expr, t, 0, 5, count=50)
        self.assertEqual(len(curve["x"]), 50)
        self.assertEqual(len(curve["impulses"]), 1)
        self.assertAlmostEqual(curve["impulses"][0]["t"], 2.0, places=4)
        self.assertAlmostEqual(curve["impulses"][0]["weight"], 2.0, places=4)

    def test_poles_zeros_stability(self):
        stable = analyze_poles_zeros(safe_parse("(s+1)/(s^2+4s+13)", s))
        self.assertEqual(stable["stability"], "stable")
        self.assertEqual(len(stable["poles"]), 2)
        self.assertEqual(len(stable["zeros"]), 1)

        marginal = analyze_poles_zeros(safe_parse("1/(s^2+4)", s))
        self.assertEqual(marginal["stability"], "marginal")

        unstable = analyze_poles_zeros(safe_parse("s/(s^2+4)^2", s))
        self.assertEqual(unstable["stability"], "unstable")


class TestFlaskAPI(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_home_and_endpoints(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)

        prev = self.client.post("/api/preview", json={"mode": "ode", "expression": "y'' + 4y = cos(2t)"})
        self.assertEqual(prev.status_code, 200)
        self.assertTrue(prev.get_json()["valid"])

        for payload in [
            {"mode": "direct", "expression": "exp(-2t)*sin(3t)"},
            {"mode": "inverse", "expression": "(2s+5)/(s^2+4s+13)"},
            {"mode": "ode", "expression": "x' = 2x - y; y' = x + 2y", "initial_conditions": "x(0)=1, y(0)=0"},
            {"mode": "convolution", "expression": "exp(-t)", "expression2": "sin(t)"},
        ]:
            res = self.client.post("/api/calculate", json=payload)
            self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
            data = res.get_json()
            self.assertIn("result_latex", data)
            self.assertIn("steps", data)
            self.assertIn("curves", data)

        sample_res = self.client.post("/api/sample", json={
            "variable": "t",
            "start": 0,
            "stop": 20,
            "count": 120,
            "curves": [{"name": "f(t)", "expr": "exp(-2*t)*sin(3*t)"}],
        })
        self.assertEqual(sample_res.status_code, 200)
        sample_data = sample_res.get_json()
        self.assertEqual(len(sample_data["curves"][0]["data"]["x"]), 120)


if __name__ == "__main__":
    unittest.main(verbosity=2)
