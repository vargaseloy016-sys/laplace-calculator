import re
import sympy as sp
from .parser import t, tau, s, parse_ode_side, parse_symbolic_value
from .laplace import smart_laplace_transform, smart_inverse_laplace


def detect_dependent_vars(equations_list: list[str], ic_text: str) -> list[str]:
    """Detecta automáticamente las variables dependientes (ej. ['y'] o ['x', 'y'])."""
    found = []

    def add_var(v):
        if v not in found and v not in ("t", "s", "e", "E", "I"):
            found.append(v)

    combined = " ; ".join(equations_list) + " ; " + (ic_text or "")

    # 1. Notación prima: y', x''
    for m in re.finditer(r"(?<![a-zA-Z_])([a-zA-Z])\s*'+", combined):
        add_var(m.group(1))

    # 2. Notación Leibniz: dy/dt, d^2y/dt^2
    for m in re.finditer(r"(?<![a-zA-Z_])d\s*(?:\^\s*\d+|\*\*?\s*\d+|\d+)?\s*([a-zA-Z])\s*/\s*d\s*t", combined):
        add_var(m.group(1))

    # 3. Notación función: y(t), y(0)
    for m in re.finditer(r"(?<![a-zA-Z_])([a-zA-Z])\s*\(\s*(?:t|0)\s*\)", combined):
        add_var(m.group(1))

    # 4. Integrales: int(y)
    for m in re.finditer(r"\b(?:int|integral)\s*\(\s*([a-zA-Z])\s*\)", combined):
        add_var(m.group(1))

    if not found:
        found = ["y"]

    return found


def parse_initial_conditions(ic_text: str, dep_vars: list[str]) -> dict[tuple[str, int], sp.Expr]:
    """Parsea condiciones iniciales del tipo y(0)=1, y'(0)=0, x(0)=2."""
    ics = {}
    if not ic_text or not ic_text.strip():
        return ics

    parts = [p.strip() for p in re.split(r"[;\n,]+", ic_text) if p.strip()]
    vars_pat = "|".join(re.escape(v) for v in dep_vars)
    pattern = re.compile(rf"^\s*({vars_pat})\s*('{{0,5}})\s*\(\s*0\s*\)\s*=\s*(.+)$")

    for part in parts:
        m = pattern.match(part)
        if not m:
            raise ValueError(
                f"Condición inicial no reconocida: '{part}'. Usa formato como y(0)=1, y'(0)=0."
            )
        var_name = m.group(1)
        order = len(m.group(2))
        val = parse_symbolic_value(m.group(3))
        ics[(var_name, order)] = val
    return ics


def _extract_linear_terms(eq_expr, dep_vars: list[str]):
    """
    Extrae los términos lineales en las funciones desconocidas, sus derivadas e integrales,
    y separa el término independiente (forcing function g(t)).
    """
    func_objs = {v: sp.Function(v)(t) for v in dep_vars}
    sym_map = {}
    rev_map = {}

    # Buscar derivadas e integrales presentes en la expresión
    max_order = {v: 0 for v in dep_vars}
    has_integral = {v: False for v in dep_vars}

    for d in eq_expr.atoms(sp.Derivative):
        if len(d.variables) == 1 and d.args[0] in func_objs.values():
            v_name = d.args[0].func.__name__
            order = d.derivative_count
            max_order[v_name] = max(max_order[v_name], order)
            sym = sp.Dummy(f"D_{v_name}_{order}")
            sym_map[d] = sym
            rev_map[sym] = (v_name, "deriv", order)
        elif d.args[0] in func_objs.values() and all(var == t for var, _ in d.variable_count):
            v_name = d.args[0].func.__name__
            order = d.derivative_count
            max_order[v_name] = max(max_order[v_name], order)
            sym = sp.Dummy(f"D_{v_name}_{order}")
            sym_map[d] = sym
            rev_map[sym] = (v_name, "deriv", order)
        else:
            raise ValueError("Solo se admiten derivadas respecto a t de las funciones incógnitas.")

    for ig in eq_expr.atoms(sp.Integral):
        integrand = ig.args[0]
        matched = False
        for v_name, f_obj in func_objs.items():
            if integrand == f_obj.subs(t, tau):
                has_integral[v_name] = True
                sym = sp.Dummy(f"I_{v_name}")
                sym_map[ig] = sym
                rev_map[sym] = (v_name, "int", 1)
                matched = True
                break
        if not matched:
            raise ValueError("La integral solo puede aplicarse directamente a la función incógnita, ej. int(y).")

    for v_name, f_obj in func_objs.items():
        sym = sp.Dummy(f"F_{v_name}")
        sym_map[f_obj] = sym
        rev_map[sym] = (v_name, "deriv", 0)

    # Sustituir en orden estricto: derivadas de mayor orden a menor orden, integrales, luego funciones base
    def _subs_priority(kv):
        atom = kv[0]
        if isinstance(atom, sp.Derivative):
            return (0, -atom.derivative_count)
        if isinstance(atom, sp.Integral):
            return (1, 0)
        return (2, 0)

    replaced = eq_expr
    for atom, sym in sorted(sym_map.items(), key=_subs_priority):
        replaced = replaced.subs(atom, sym)

    dummy_syms = list(rev_map.keys())
    replaced = sp.expand(replaced)

    # Verificar que sea polinomial de grado <= 1 en dummy_syms y con coeficientes constantes
    try:
        poly = sp.Poly(replaced, *dummy_syms)
        if poly.total_degree() > 1:
            raise ValueError("La ecuación no es lineal en las variables dependientes o sus derivadas.")
    except sp.PolynomialError:
        raise ValueError("La ecuación debe ser lineal en las funciones incógnitas (no se admiten sen(y), y^2, etc.).")

    coeffs = {}
    forcing = replaced
    for sym in dummy_syms:
        c = replaced.coeff(sym)
        if c != 0:
            if c.has(t):
                raise ValueError(
                    "Los coeficientes de la función y sus derivadas deben ser constantes (independientes de t)."
                )
            coeffs[rev_map[sym]] = sp.simplify(c)
            forcing = sp.expand(forcing - c * sym)

    # El lado derecho en la forma L[y] = g(t) es -forcing
    rhs_t = sp.simplify(-forcing)
    return coeffs, rhs_t, max_order, has_integral


def solve_ode_system(equations_text: str, ic_text: str = ""):
    """Resuelve una EDO lineal, ecuación integro-diferencial o sistema acoplado mediante Laplace."""
    if not isinstance(equations_text, str) or not equations_text.strip():
        raise ValueError("Escribe una ecuación diferencial o sistema de ecuaciones.")

    raw_eqs = [eq.strip() for eq in re.split(r"[;\n]+", equations_text.strip()) if eq.strip()]
    if len(raw_eqs) > 4:
        raise ValueError("Se admiten hasta 4 ecuaciones acopladas en un sistema.")

    dep_vars = detect_dependent_vars(raw_eqs, ic_text)
    if len(raw_eqs) != len(dep_vars):
        raise ValueError(
            f"Se detectaron {len(dep_vars)} variable(s) dependiente(s) ({', '.join(dep_vars)}) "
            f"pero {len(raw_eqs)} ecuación(es). Verifica la sintaxis o separa las ecuaciones con ';'."
        )

    parsed_ics = parse_initial_conditions(ic_text, dep_vars)

    parsed_eqs = []
    global_max_order = {v: 0 for v in dep_vars}
    for eq_str in raw_eqs:
        if "=" not in eq_str:
            raise ValueError(f"La ecuación '{eq_str}' debe contener el signo '='.")
        lhs_str, rhs_str = eq_str.split("=", 1)
        lhs = parse_ode_side(lhs_str, dep_vars)
        rhs = parse_ode_side(rhs_str, dep_vars)
        eq_expr = sp.expand(lhs - rhs)
        coeffs, rhs_t, m_ord, has_int = _extract_linear_terms(eq_expr, dep_vars)
        for v in dep_vars:
            global_max_order[v] = max(global_max_order[v], m_ord[v])
        parsed_eqs.append((lhs, rhs, coeffs, rhs_t, has_int))

    # Asegurar que al menos exista alguna derivada o integral
    if all(global_max_order[v] == 0 for v in dep_vars) and not any(
        any(h_int.values()) for _, _, _, _, h_int in parsed_eqs
    ):
        raise ValueError("No se detectaron derivadas ni integrales (ej. y', y'', int(y)).")

    # Construir condiciones iniciales (simbólicas si faltan)
    ic_values = {}
    symbolic_ics_used = False
    for v in dep_vars:
        for k in range(global_max_order[v]):
            if (v, k) in parsed_ics:
                ic_values[(v, k)] = parsed_ics[(v, k)]
            else:
                symbolic_ics_used = True
                prime_str = "'" * k
                ic_values[(v, k)] = sp.Symbol(f"{v}{prime_str}_0")

    # Incógnitas en el dominio s: Y(s), X(s), ...
    s_vars = {v: sp.Symbol(f"{v.upper()}_s") for v in dep_vars}

    A_rows = []
    B_entries = []
    s_domain_equations_latex = []

    for lhs, rhs, coeffs, rhs_t, has_int in parsed_eqs:
        G_s, _, _ = smart_laplace_transform(rhs_t) if rhs_t != 0 else (sp.Integer(0), -sp.oo, True)

        row_coeffs = {v: sp.Integer(0) for v in dep_vars}
        ic_poly_terms = sp.Integer(0)

        for (v_name, kind, order), c in coeffs.items():
            if kind == "int":
                row_coeffs[v_name] += c / s
            elif order == 0:
                row_coeffs[v_name] += c
            else:
                row_coeffs[v_name] += c * (s**order)
                for j in range(order):
                    ic_poly_terms += -c * (s ** (order - 1 - j)) * ic_values[(v_name, j)]

        A_rows.append([sp.simplify(row_coeffs[v]) for v in dep_vars])
        rhs_s = sp.simplify(G_s - ic_poly_terms)
        B_entries.append(rhs_s)

        # Armar ecuación en dominio s para mostrar en los pasos
        lhs_s_expr = sp.Add(*[row_coeffs[v] * s_vars[v] for v in dep_vars]) + ic_poly_terms
        s_domain_equations_latex.append(
            f"{_pretty_s_vars(sp.latex(sp.expand(lhs_s_expr)), dep_vars)} = {sp.latex(G_s)}"
        )

    A_mat = sp.Matrix(A_rows)
    B_vec = sp.Matrix(B_entries)

    det_A = sp.simplify(A_mat.det())
    if det_A == 0:
        raise ValueError("El sistema en el dominio s es singular (determinante nulo) y no tiene solución única.")

    sol_vec = A_mat.LUsolve(B_vec)
    s_solutions = {v: sp.simplify(sp.together(sol_vec[idx])) for idx, v in enumerate(dep_vars)}

    # Invertir cada V(s) -> v(t)
    t_solutions = {}
    apart_forms = {}
    for v in dep_vars:
        V_s = s_solutions[v]
        try:
            apart_forms[v] = sp.apart(V_s, s)
        except Exception:
            apart_forms[v] = V_s
        t_solutions[v] = smart_inverse_laplace(V_s)

    # Verificación simbólica sustituyendo en la EDO y condiciones iniciales
    verified = _verify_ode_solution(parsed_eqs, t_solutions, ic_values, dep_vars)

    steps = _build_ode_steps(
        parsed_eqs, dep_vars, ic_values, symbolic_ics_used,
        s_domain_equations_latex, s_solutions, apart_forms, t_solutions, verified
    )

    return {
        "dep_vars": dep_vars,
        "s_solutions": s_solutions,
        "t_solutions": t_solutions,
        "symbolic_ics": symbolic_ics_used,
        "verified": verified,
        "steps": steps,
    }


def _pretty_s_vars(latex_str: str, dep_vars: list[str]) -> str:
    """Reemplaza los nombres internos X_s / Y_s por X(s) / Y(s) en LaTeX."""
    out = latex_str
    for v in dep_vars:
        V = v.upper()
        out = out.replace(rf"{V}_{{s}}", rf"{V}(s)")
        out = out.replace(rf"{V}_s", rf"{V}(s)")
    return out


def _pretty_ode_latex(expr, dep_vars: list[str]) -> str:
    """Formatea derivadas e integrales de una EDO a notación limpia y'(t), y''(t)."""
    out = sp.latex(expr)
    for v in dep_vars:
        out = re.sub(rf"\\frac\{{d\^\{{\s*(\d+)\s*\}}\}}{{dt\^\1\}}\s*{v}\\left\(t\\right\)", lambda m: f"{v}^{{({m.group(1)})}}(t)" if int(m.group(1)) > 3 else f"{v}{chr(39)*int(m.group(1))}(t)", out)
        out = out.replace(rf"\frac{{d}}{{dt}} {v}\left(t\right)", rf"{v}'(t)")
        out = out.replace(rf"{v}\left(t\right)", rf"{v}(t)")
    return out


def _verify_ode_solution(parsed_eqs, t_solutions, ic_values, dep_vars):
    """Comprueba que las soluciones satisfagan las ecuaciones y las condiciones iniciales."""
    try:
        subs_funcs = {sp.Function(v)(t): t_solutions[v] for v in dep_vars}
        has_discontinuity = any(
            sol.has(sp.Heaviside, sp.DiracDelta) for sol in t_solutions.values()
        )

        for lhs, rhs, _, _, _ in parsed_eqs:
            diff_expr = (lhs - rhs).subs(subs_funcs)
            for v in dep_vars:
                diff_expr = diff_expr.subs(sp.Function(v)(tau), t_solutions[v].subs(t, tau))

            if has_discontinuity or diff_expr.has(sp.Heaviside, sp.DiracDelta):
                # Evaluar por tramos lejos de los saltos/impulsos (donde delta=0 y Heaviside es constante)
                eval_expr = diff_expr.doit()
                delays = [0.0]
                for h in eval_expr.atoms(sp.Heaviside, sp.DiracDelta):
                    try:
                        sols = sp.solve(h.args[0], t)
                        for pt in sols:
                            if pt.is_real:
                                delays.append(float(pt.evalf()))
                    except Exception:
                        pass
                delays = sorted(set(delays))
                test_points = []
                for i in range(len(delays) - 1):
                    if delays[i + 1] - delays[i] > 1e-3:
                        test_points.append(0.5 * (delays[i] + delays[i + 1]))
                test_points.append(delays[-1] + 1.5)

                clean_eval = eval_expr.replace(sp.DiracDelta, lambda *args: sp.Integer(0))
                for pt in test_points:
                    val = complex(clean_eval.subs(t, sp.Float(pt)).evalf())
                    if abs(val) > 1e-6:
                        return False
            else:
                eval_diff = sp.simplify(diff_expr.doit())
                if eval_diff != 0:
                    return False

        # Verificar condiciones iniciales numéricas en t -> 0+
        for (v, k), expected_ic in ic_values.items():
            if expected_ic.free_symbols:
                continue
            sol_v = t_solutions[v]
            if sol_v.has(sp.DiracDelta):
                continue
            # Para t -> 0+, Heaviside(t - a) con a > 0 vale 0
            local_sol = sol_v
            for h in local_sol.atoms(sp.Heaviside):
                try:
                    pts = sp.solve(h.args[0], t)
                    if pts and pts[0].is_real and float(pts[0].evalf()) > 0:
                        local_sol = local_sol.subs(h, 0)
                except Exception:
                    pass
            deriv_k = sp.diff(local_sol, t, k) if k > 0 else local_sol
            val_0 = sp.limit(deriv_k, t, 0, "+")
            if sp.simplify(val_0 - expected_ic) != 0:
                return False
        return True
    except Exception:
        return False


def _build_ode_steps(
    parsed_eqs, dep_vars, ic_values, symbolic_ics,
    s_eqs_latex, s_solutions, apart_forms, t_solutions, verified
):
    steps = []

    # Paso 1: Planteamiento
    eqs_latex = r" \\ ".join(
        f"{_pretty_ode_latex(lhs, dep_vars)} = {_pretty_ode_latex(rhs, dep_vars)}"
        for lhs, rhs, _, _, _ in parsed_eqs
    )
    ics_latex = ", \quad ".join(
        f"{v}{chr(39)*k}(0) = {sp.latex(val)}"
        for (v, k), val in sorted(ic_values.items())
    )
    steps.append({
        "title": "Planteamiento del Problema de Valor Inicial (PVI)",
        "math": rf"\begin{{cases}} {eqs_latex} \end{{cases}}" if len(parsed_eqs) > 1 else eqs_latex,
        "detail": (
            f"Condiciones iniciales: $${ics_latex}$$"
            if ics_latex
            else "Sin condiciones iniciales numéricas."
        ) + (" (Se asignaron símbolos para las condiciones faltantes)." if symbolic_ics else ""),
    })

    # Paso 2: Propiedad de la derivada / integral
    steps.append({
        "title": "Aplicar Transformada de Laplace a derivadas e integrales",
        "math": r"\mathcal{L}\{y^{(n)}(t)\} = s^n Y(s) - \sum_{k=0}^{n-1} s^{n-1-k} y^{(k)}(0), \quad \mathcal{L}\left\{\int_0^t y(\tau)d\tau\right\} = \frac{Y(s)}{s}",
        "detail": "Transformamos cada término usando las condiciones iniciales conocidas.",
    })

    # Paso 3: Ecuación algebraica en s
    s_eq_block = r" \\ ".join(s_eqs_latex)
    steps.append({
        "title": "Ecuación algebraica en el dominio s" if len(parsed_eqs) == 1 else "Sistema algebraico en el dominio s",
        "math": rf"\begin{{cases}} {s_eq_block} \end{{cases}}" if len(parsed_eqs) > 1 else s_eq_block,
        "detail": "La ecuación diferencial se transforma en una ecuación algebraica lineal en s.",
    })

    # Paso 4: Despeje de Y(s) / X(s), Y(s)
    sol_s_latex = r", \qquad ".join(
        f"{v.upper()}(s) = {sp.latex(s_solutions[v])}" for v in dep_vars
    )
    steps.append({
        "title": "Despejar la(s) función(es) en el dominio s",
        "math": sol_s_latex,
        "detail": "Resolvemos algebraicamente para encontrar la transformada de cada incógnita.",
    })

    # Paso 5: Fracciones parciales (si cambia la forma)
    changed_apart = any(apart_forms[v] != s_solutions[v] for v in dep_vars)
    if changed_apart:
        apart_latex = r", \qquad ".join(
            f"{v.upper()}(s) = {sp.latex(apart_forms[v])}" for v in dep_vars
        )
        steps.append({
            "title": "Descomposición en fracciones parciales",
            "math": apart_latex,
            "detail": "Separamos en fracciones simples para aplicar las fórmulas inversas de Laplace.",
        })

    # Paso 6: Transformada inversa final
    sol_t_latex = r", \qquad ".join(
        f"{v}(t) = {sp.latex(t_solutions[v])}" for v in dep_vars
    )
    steps.append({
        "title": "Aplicar Transformada Inversa de Laplace",
        "math": rf"{sol_t_latex} \quad (t \ge 0)",
        "detail": (
            "Verificación simbólica exitosa: la solución satisface la ecuación y sus condiciones iniciales."
            if verified
            else "Solución obtenida mediante transformada inversa de Laplace."
        ),
    })

    return steps
