import math
import numpy as np
import sympy as sp
import mpmath
from .parser import t, s


def _extract_impulses(expr, variable):
    """Extrae impulsos de DiracDelta(t - a) y devuelve (expr_continua, lista_impulsos)."""
    if variable != t or not expr.has(sp.DiracDelta):
        return expr, []

    impulses = []
    expanded = sp.expand(expr)
    continuous_terms = []

    for term in sp.Add.make_args(expanded):
        deltas = list(term.atoms(sp.DiracDelta))
        if not deltas:
            continuous_terms.append(term)
            continue

        # Solo graficamos impulsos de orden 0: DiracDelta(t - a)
        if len(deltas) == 1 and len(deltas[0].args) == 1:
            d_atom = deltas[0]
            arg = d_atom.args[0]
            try:
                loc_sol = sp.solve(arg, t)
                if len(loc_sol) == 1 and loc_sol[0].is_real:
                    loc = float(loc_sol[0].evalf())
                    coeff = sp.simplify(term / d_atom)
                    # Evaluar peso en t = loc (derivando por el factor del argumento si es k*t - b)
                    scale = abs(float(sp.diff(arg, t).subs(t, loc).evalf()))
                    weight_val = complex(coeff.subs(t, loc).evalf())
                    if abs(weight_val.imag) < 1e-7 and scale > 0:
                        impulses.append({"t": loc, "weight": float(weight_val.real / scale)})
                        continue
            except Exception:
                pass
        # Si es derivada de delta o forma compleja, sustituir delta -> 0 en la curva continua
        continuous_terms.append(term.replace(sp.DiracDelta, lambda *args: sp.Integer(0)))

    cont_expr = sp.Add(*continuous_terms) if continuous_terms else sp.Integer(0)
    return cont_expr, impulses


def _build_evaluator(expr, variable):
    """Construye un evaluador numérico seguro con soporte de Heaviside y fallback mpmath."""
    custom_ns = {
        "Heaviside": lambda x, h0=0.5: np.heaviside(x, h0),
        "DiracDelta": lambda *args: 0.0,
        "Abs": np.abs,
        "sign": np.sign,
    }
    try:
        fn = sp.lambdify(variable, expr, modules=[custom_ns, "numpy"])
        # Prueba rápida para detectar funciones no soportadas por numpy (ej. besselj, erf)
        _ = fn(0.5)
        return fn
    except Exception:
        def mp_eval(x_val):
            val = expr.subs(variable, sp.Float(x_val)).evalf(modules={"mpmath": mpmath})
            return complex(val)
        return mp_eval


def sample_curve(expr, variable, start, stop, count=260):
    """Muestrea una expresión simbólica de forma robusta evitando saltos en asíntotas."""
    if expr.free_symbols - {variable}:
        return {"x": [], "y": [], "impulses": [], "symbolic": True}

    cont_expr, impulses = _extract_impulses(expr, variable)
    x_values = np.linspace(float(start), float(stop), count)
    fn = _build_evaluator(cont_expr, variable)

    raw_y = []
    for x in x_values:
        try:
            val = complex(fn(float(x)))
            if abs(val.imag) > 1e-6 or not math.isfinite(val.real) or abs(val.real) > 1e5:
                raw_y.append(None)
            else:
                raw_y.append(float(val.real))
        except Exception:
            raw_y.append(None)

    # Detectar asíntotas verticales donde la curva cambia de signo bruscamente con gran pendiente
    y_clean = list(raw_y)
    valid_vals = [abs(v) for v in raw_y if v is not None]
    scale_ref = np.percentile(valid_vals, 85) if len(valid_vals) > 10 else 10.0
    jump_threshold = max(25.0, scale_ref * 6.0)

    for i in range(1, len(raw_y)):
        y_prev, y_curr = raw_y[i - 1], raw_y[i]
        if y_prev is not None and y_curr is not None:
            if (y_prev * y_curr < 0 and abs(y_curr - y_prev) > jump_threshold) or abs(y_curr - y_prev) > jump_threshold * 3:
                y_clean[i] = None

    filtered_impulses = [imp for imp in impulses if start <= imp["t"] <= stop]
    return {
        "x": x_values.tolist(),
        "y": y_clean,
        "impulses": filtered_impulses,
        "symbolic": False,
    }


def _cluster_roots(roots_list, tol=1e-5):
    """Agrupa raíces numéricas cercanas para determinar su multiplicidad."""
    clusters = []
    for r in roots_list:
        c_val = complex(r.evalf())
        placed = False
        for item in clusters:
            if abs(c_val - item["val"]) < tol:
                item["mult"] += 1
                placed = True
                break
        if not placed:
            clusters.append({"val": c_val, "mult": 1})

    formatted = []
    for item in clusters:
        re = round(float(item["val"].real), 6)
        im = round(float(item["val"].imag), 6)
        if abs(re) < 1e-7:
            re = 0.0
        if abs(im) < 1e-7:
            im = 0.0
        formatted.append({"re": re, "im": im, "mult": item["mult"]})
    return formatted


def analyze_poles_zeros(expr_s):
    """Calcula polos, ceros, ROC y estabilidad en el plano complejo s."""
    if expr_s.free_symbols - {s}:
        return None

    try:
        num, den = sp.fraction(sp.together(expr_s))
        if not (num.is_polynomial(s) and den.is_polynomial(s)):
            return None

        p_num = sp.Poly(num, s)
        p_den = sp.Poly(den, s)

        zeros = _cluster_roots(p_num.nroots(n=15)) if p_num.degree() > 0 else []
        poles = _cluster_roots(p_den.nroots(n=15)) if p_den.degree() > 0 else []

        if not poles:
            return {
                "poles": [],
                "zeros": zeros,
                "stability": "none",
                "stability_label": "Sin polos finitos",
                "roc_re": None,
            }

        max_re = max(p["re"] for p in poles)
        has_rhp = any(p["re"] > 1e-6 for p in poles)
        has_repeated_jw = any(abs(p["re"]) <= 1e-6 and p["mult"] > 1 for p in poles)

        if has_rhp or has_repeated_jw:
            stability = "unstable"
            stability_label = "Inestable (polos en semiplano derecho o múltiples en eje jω)"
        elif any(abs(p["re"]) <= 1e-6 for p in poles):
            stability = "marginal"
            stability_label = "Marginalmente estable (polos simples en eje jω)"
        else:
            stability = "stable"
            stability_label = "Estable (todos los polos en semiplano izquierdo Re(s) < 0)"

        return {
            "poles": poles,
            "zeros": zeros,
            "stability": stability,
            "stability_label": stability_label,
            "roc_re": round(max_re, 4),
        }
    except Exception:
        return None
