from flask import Flask, render_template, request, jsonify
import sympy as sp

from engine.parser import t, s, safe_parse
from engine.laplace import (
    solve_direct,
    solve_inverse,
    solve_convolution,
    format_roc_latex,
)
from engine.ode import solve_ode_system, detect_dependent_vars
from engine.plotting import sample_curve, analyze_poles_zeros

app = Flask(__name__)


def _parse_range(data, key_min, key_max, default_min, default_max):
    try:
        r_min = float(data.get(key_min, default_min))
        r_max = float(data.get(key_max, default_max))
    except (TypeError, ValueError):
        return default_min, default_max
    if not (-200 <= r_min < r_max <= 200):
        return default_min, default_max
    return r_min, r_max


@app.route("/")
def index():
    return render_template("index.html")


@app.post("/api/preview")
def preview():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode", "direct")
    expression = (data.get("expression") or "").strip()
    expression2 = (data.get("expression2") or "").strip()

    if not expression:
        return jsonify({"latex": "", "valid": True})

    try:
        if mode == "direct":
            expr = safe_parse(expression, t)
            return jsonify({"latex": rf"f(t) = {sp.latex(expr)}", "valid": True})
        if mode == "inverse":
            expr = safe_parse(expression, s)
            return jsonify({"latex": rf"F(s) = {sp.latex(expr)}", "valid": True})
        if mode == "convolution":
            f_expr = safe_parse(expression, t)
            if expression2:
                g_expr = safe_parse(expression2, t)
                return jsonify({
                    "latex": rf"(f * g)(t): \; f(t) = {sp.latex(f_expr)}, \quad g(t) = {sp.latex(g_expr)}",
                    "valid": True,
                })
            return jsonify({"latex": rf"f(t) = {sp.latex(f_expr)}", "valid": True})
        if mode == "ode":
            import re
            from engine.parser import parse_ode_side
            from engine.ode import _pretty_ode_latex

            raw_eqs = [eq.strip() for eq in re.split(r"[;\n]+", expression) if eq.strip()]
            dep_vars = detect_dependent_vars(raw_eqs, data.get("initial_conditions", ""))
            lines = []
            for eq_str in raw_eqs:
                if "=" in eq_str:
                    lhs_s, rhs_s = eq_str.split("=", 1)
                    lhs = parse_ode_side(lhs_s, dep_vars)
                    rhs = parse_ode_side(rhs_s, dep_vars)
                    lines.append(f"{_pretty_ode_latex(lhs, dep_vars)} = {_pretty_ode_latex(rhs, dep_vars)}")
                else:
                    lhs = parse_ode_side(eq_str, dep_vars)
                    lines.append(_pretty_ode_latex(lhs, dep_vars))
            joined = r" \\ ".join(lines)
            latex_out = rf"\begin{{cases}} {joined} \end{{cases}}" if len(lines) > 1 else joined
            return jsonify({"latex": latex_out, "valid": True})
    except ValueError as err:
        return jsonify({"valid": False, "error": str(err)})
    except Exception:
        return jsonify({"valid": False, "error": "Sintaxis incompleta o inválida."})

    return jsonify({"latex": "", "valid": True})


@app.post("/api/calculate")
def calculate():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode", "direct")
    expression = data.get("expression", "")
    expression2 = data.get("expression2", "")
    ic_text = data.get("initial_conditions", "")

    t_min, t_max = _parse_range(data, "t_min", "t_max", 0.0, 10.0)
    s_min, s_max = _parse_range(data, "s_min", "s_max", -4.0, 10.0)

    if mode not in ("direct", "inverse", "ode", "convolution"):
        return jsonify({"error": "Modo de cálculo no válido."}), 400

    try:
        if mode == "direct":
            expr = safe_parse(expression, t)
            res = solve_direct(expr)
            f_t = res["input_expr"]
            F_s = res["result_expr"]
            pz = analyze_poles_zeros(F_s)

            return jsonify({
                "mode": "direct",
                "input_latex": sp.latex(f_t),
                "result_latex": sp.latex(F_s),
                "result_sympy": sp.sstr(F_s),
                "result_caption": "TRANSFORMADA DE LAPLACE",
                "result_lhs": "F(s)",
                "roc_latex": res["roc_latex"],
                "verified": res["verified"],
                "steps": res["steps"],
                "curves": {
                    "time": [{"name": "f(t)", "expr": sp.sstr(f_t), "data": sample_curve(f_t, t, t_min, t_max, count=300)}],
                    "freq": [{"name": "F(s)", "expr": sp.sstr(F_s), "data": sample_curve(F_s, s, s_min, s_max, count=300)}],
                },
                "pole_zero": pz,
                "ranges": {"t_min": t_min, "t_max": t_max, "s_min": s_min, "s_max": s_max},
            })

        if mode == "inverse":
            expr = safe_parse(expression, s)
            res = solve_inverse(expr)
            F_s = res["input_expr"]
            f_t = res["result_expr"]
            pz = analyze_poles_zeros(F_s)

            roc_latex = None
            if pz and pz.get("roc_re") is not None:
                roc_latex = rf"\operatorname{{Re}}(s) > {pz['roc_re']}"

            return jsonify({
                "mode": "inverse",
                "input_latex": sp.latex(F_s),
                "result_latex": sp.latex(f_t),
                "result_sympy": sp.sstr(f_t),
                "result_caption": "TRANSFORMADA INVERSA DE LAPLACE",
                "result_lhs": "f(t)",
                "roc_latex": roc_latex,
                "verified": res["verified"],
                "steps": res["steps"],
                "curves": {
                    "time": [{"name": "f(t)", "expr": sp.sstr(f_t), "data": sample_curve(f_t, t, t_min, t_max, count=300)}],
                    "freq": [{"name": "F(s)", "expr": sp.sstr(F_s), "data": sample_curve(F_s, s, s_min, s_max, count=300)}],
                },
                "pole_zero": pz,
                "ranges": {"t_min": t_min, "t_max": t_max, "s_min": s_min, "s_max": s_max},
            })

        if mode == "ode":
            res = solve_ode_system(expression, ic_text)
            dep_vars = res["dep_vars"]
            t_sols = res["t_solutions"]
            s_sols = res["s_solutions"]

            if len(dep_vars) == 1:
                v = dep_vars[0]
                result_lhs = f"{v}(t)"
                result_latex = sp.latex(t_sols[v])
                result_sympy = sp.sstr(t_sols[v])
                secondary_latex = rf"{v.upper()}(s) = {sp.latex(s_sols[v])}"
            else:
                result_lhs = ""
                result_latex = r" \quad ; \quad ".join(
                    f"{v}(t) = {sp.latex(t_sols[v])}" for v in dep_vars
                )
                result_sympy = "; ".join(f"{v}(t) = {sp.sstr(t_sols[v])}" for v in dep_vars)
                secondary_latex = r" \quad ; \quad ".join(
                    f"{v.upper()}(s) = {sp.latex(s_sols[v])}" for v in dep_vars
                )

            time_curves = [
                {"name": f"{v}(t)", "expr": sp.sstr(t_sols[v]), "data": sample_curve(t_sols[v], t, t_min, t_max, count=300)}
                for v in dep_vars
            ]
            freq_curves = [
                {"name": f"{v.upper()}(s)", "expr": sp.sstr(s_sols[v]), "data": sample_curve(s_sols[v], s, s_min, s_max, count=300)}
                for v in dep_vars
            ]
            pz = analyze_poles_zeros(s_sols[dep_vars[0]])
            roc_latex = (
                rf"\operatorname{{Re}}(s) > {pz['roc_re']}"
                if pz and pz.get("roc_re") is not None
                else None
            )

            return jsonify({
                "mode": "ode",
                "result_latex": result_latex,
                "result_sympy": result_sympy,
                "secondary_latex": secondary_latex,
                "result_caption": "SOLUCIÓN DE ECUACIÓN DIFERENCIAL"
                if len(dep_vars) == 1
                else "SOLUCIÓN DEL SISTEMA DE EDOS",
                "result_lhs": result_lhs,
                "roc_latex": roc_latex,
                "verified": res["verified"],
                "symbolic_ics": res["symbolic_ics"],
                "steps": res["steps"],
                "curves": {"time": time_curves, "freq": freq_curves},
                "pole_zero": pz,
                "ranges": {"t_min": t_min, "t_max": t_max, "s_min": s_min, "s_max": s_max},
            })

        # mode == "convolution"
        f_expr = safe_parse(expression, t)
        g_expr = safe_parse(expression2, t)
        res = solve_convolution(f_expr, g_expr)
        pz = analyze_poles_zeros(res["H_s"])
        roc_latex = (
            rf"\operatorname{{Re}}(s) > {pz['roc_re']}"
            if pz and pz.get("roc_re") is not None
            else format_roc_latex(None)
        )

        return jsonify({
            "mode": "convolution",
            "result_latex": sp.latex(res["conv_t"]),
            "result_sympy": sp.sstr(res["conv_t"]),
            "secondary_latex": rf"H(s) = F(s)G(s) = {sp.latex(res['H_s'])}",
            "result_caption": "PRODUCTO DE CONVOLUCIÓN",
            "result_lhs": "(f * g)(t)",
            "roc_latex": roc_latex,
            "verified": res["verified"],
            "steps": res["steps"],
            "curves": {
                "time": [
                    {"name": "(f * g)(t)", "expr": sp.sstr(res["conv_t"]), "data": sample_curve(res["conv_t"], t, t_min, t_max, count=300)},
                    {"name": "f(t)", "expr": sp.sstr(f_expr), "data": sample_curve(f_expr, t, t_min, t_max, count=300)},
                    {"name": "g(t)", "expr": sp.sstr(g_expr), "data": sample_curve(g_expr, t, t_min, t_max, count=300)},
                ],
                "freq": [
                    {"name": "H(s) = F(s)G(s)", "expr": sp.sstr(res["H_s"]), "data": sample_curve(res["H_s"], s, s_min, s_max, count=300)},
                ],
            },
            "pole_zero": pz,
            "ranges": {"t_min": t_min, "t_max": t_max, "s_min": s_min, "s_max": s_max},
        })

    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except Exception as exc:
        return jsonify({
            "error": "No se pudo resolver esta expresión. Revisa la sintaxis o intenta simplificarla."
        }), 400


@app.post("/api/sample")
def resample_curves():
    """Remuestrea curvas al hacer zoom o pan interactivo en las gráficas."""
    data = request.get_json(silent=True) or {}
    var_name = data.get("variable", "t")
    var = t if var_name == "t" else s
    try:
        start = float(data.get("start", 0))
        stop = float(data.get("stop", 10))
        count = min(max(int(data.get("count", 320)), 60), 600)
    except (TypeError, ValueError):
        return jsonify({"error": "Rango inválido."}), 400

    if not (-500 <= start < stop <= 500):
        return jsonify({"error": "Rango fuera de límites."}), 400

    curves_in = data.get("curves", [])
    if not isinstance(curves_in, list) or len(curves_in) > 6:
        return jsonify({"error": "Lista de curvas inválida."}), 400

    out = []
    for item in curves_in:
        expr_str = (item.get("expr") or "").strip()
        if not expr_str:
            continue
        try:
            expr = safe_parse(expr_str, var)
            out.append({
                "name": item.get("name", var_name),
                "expr": expr_str,
                "data": sample_curve(expr, var, start, stop, count=count),
            })
        except Exception:
            pass
    return jsonify({"curves": out})


if __name__ == "__main__":
    app.run(debug=True)
