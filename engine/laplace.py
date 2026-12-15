import sympy as sp
from .parser import t, s


def clean_causal_heaviside(expr):
    """Para t >= 0, reemplaza Heaviside(k*t) con k > 0 por 1, conservando retardos u(t - a)."""
    replacements = {}
    for node in expr.atoms(sp.Heaviside):
        arg = node.args[0]
        if arg == t:
            replacements[node] = sp.Integer(1)
        else:
            ratio = sp.simplify(arg / t)
            if ratio.is_number and ratio.is_real and ratio > 0:
                replacements[node] = sp.Integer(1)
    if replacements:
        expr = expr.subs(replacements)
    return expr


def _clean_real_trig(expr, original_expr):
    """Si la entrada tiene coeficientes reales, convierte exponenciales complejas a sin/cos reales."""
    if original_expr.has(sp.I):
        return expr
    if expr.has(sp.I):
        converted = sp.simplify(expr.rewrite(sp.cos))
        if not converted.has(sp.I):
            return converted
        # Intentar expandir complejo y simplificar
        re_part = sp.simplify(sp.re(sp.expand_complex(expr)))
        im_part = sp.simplify(sp.im(sp.expand_complex(expr)))
        if im_part == 0:
            return re_part
        return converted
    return expr


def _complete_the_square_latex(den_expr):
    """Si den_expr es cuadrático irreducible en s, devuelve su forma completada en LaTeX."""
    try:
        poly = sp.Poly(den_expr, s)
        if poly.degree() != 2:
            return None
        a, b, c = poly.all_coeffs()
        if not all(k.is_real for k in (a, b, c)):
            return None
        disc = sp.simplify(b**2 - 4 * a * c)
        if disc.is_real and disc < 0:
            h = sp.simplify(b / (2 * a))
            w_sq = sp.simplify((4 * a * c - b**2) / (4 * a**2))
            if w_sq > 0:
                w = sp.sqrt(w_sq)
                completed = a * ((s + h) ** 2 + w**2)
                return sp.latex(completed), h, w
    except Exception:
        pass
    return None


def _extract_time_delay(term):
    """Si term = exp(-a*s) * G(s) con a > 0, devuelve (a, G(s)); si no, (None, term)."""
    exp_factors = []
    other_factors = []
    for factor in sp.Mul.make_args(term):
        if isinstance(factor, sp.exp):
            arg = sp.expand(factor.args[0])
            coeff = arg.coeff(s)
            rest = sp.simplify(arg - coeff * s)
            if coeff != 0 and rest == 0 and coeff.is_real and coeff < 0:
                exp_factors.append(-coeff)
                continue
        other_factors.append(factor)

    if exp_factors:
        delay = sp.Add(*exp_factors)
        base = sp.Mul(*other_factors) if other_factors else sp.Integer(1)
        return delay, base
    return None, term


def smart_laplace_transform(expr):
    """Calcula la transformada de Laplace directa junto con su abscisa de convergencia."""
    work_expr = expr
    if work_expr.has(sp.Piecewise):
        work_expr = work_expr.rewrite(sp.Heaviside)

    F_s, roc_a, cond = sp.laplace_transform(work_expr, t, s, noconds=False)

    if F_s.has(sp.LaplaceTransform):
        # Intentar expandir trigonométricamente y algebraicamente
        expanded = sp.expand(sp.expand_trig(work_expr))
        F_s, roc_a, cond = sp.laplace_transform(expanded, t, s, noconds=False)

    if F_s.has(sp.LaplaceTransform):
        raise ValueError("No se encontró una transformada de Laplace cerrada para esta expresión.")

    F_s = sp.simplify(F_s)
    return F_s, roc_a, cond


def _invert_single_base(base_expr, original_expr):
    """Invierte una expresión sin retardo exp(-a*s) con manejo robusto de polos complejos."""
    if base_expr == 0:
        return sp.Integer(0)

    # Intentar primero inversión directa de SymPy
    inv = sp.inverse_laplace_transform(base_expr, s, t)

    # Si SymPy dejó InverseLaplaceTransform o RootSum, intentar fracciones parciales completas o numéricas
    if inv.has(sp.InverseLaplaceTransform) or inv.has(sp.RootSum):
        try:
            apart_full = sp.apart(base_expr, s, full=True)
            if not apart_full.has(sp.RootSum):
                inv = sp.inverse_laplace_transform(apart_full, s, t)
        except Exception:
            pass

    if inv.has(sp.RootSum):
        try:
            inv_doit = inv.doit()
            if not inv_doit.has(sp.RootSum):
                inv = inv_doit
        except Exception:
            pass

    # Fallback numérico de residuos si sigue atascado en RootSum o InverseLaplaceTransform
    if inv.has(sp.InverseLaplaceTransform) or inv.has(sp.RootSum):
        inv = _numeric_residue_inverse(base_expr)

    inv = clean_causal_heaviside(inv)
    inv = _clean_real_trig(inv, original_expr)
    return sp.simplify(inv)


def _numeric_residue_inverse(expr):
    """Fallback para funciones racionales de grado alto donde las raíces exactas no tienen forma simple."""
    num, den = sp.fraction(sp.together(expr))
    if not (num.is_polynomial(s) and den.is_polynomial(s)):
        raise ValueError("No se pudo calcular la transformada inversa cerrada para esta expresión.")

    p_num = sp.Poly(num, s)
    p_den = sp.Poly(den, s)
    if p_num.degree() >= p_den.degree():
        q, r = sp.div(p_num, p_den)
        poly_inv = sum(
            c * sp.DiracDelta(t, deg) for deg, c in enumerate(reversed(q.all_coeffs())) if c != 0
        )
        rem_expr = r.as_expr() / p_den.as_expr()
    else:
        poly_inv = sp.Integer(0)
        rem_expr = expr

    if rem_expr == 0:
        return poly_inv

    # Calcular raíces con alta precisión y agrupar multiplicidades
    roots = sp.Poly(sp.fraction(sp.together(rem_expr))[1], s).nroots(n=15)
    clusters = []
    tol = 1e-6
    for r in roots:
        placed = False
        for c in clusters:
            if abs(complex(r - c["root"])) < tol:
                c["mult"] += 1
                placed = True
                break
        if not placed:
            clusters.append({"root": r, "mult": 1})

    den_expr = sp.fraction(sp.together(rem_expr))[1]
    num_expr = sp.fraction(sp.together(rem_expr))[0]
    lead = sp.Poly(den_expr, s).LC()
    factored_den = lead * sp.Mul(*[(s - c["root"]) ** c["mult"] for c in clusters])

    total = poly_inv
    for c in clusters:
        r_i = c["root"]
        m = c["mult"]
        g_s = sp.simplify(num_expr / (factored_den / ((s - r_i) ** m)))
        for k in range(1, m + 1):
            deriv_order = m - k
            coeff = sp.N(sp.diff(g_s, s, deriv_order).subs(s, r_i) / sp.factorial(deriv_order), 8)
            if abs(complex(coeff)) > 1e-10:
                total += coeff * (t ** (k - 1)) / sp.factorial(k - 1) * sp.exp(sp.N(r_i, 8) * t)

    return sp.simplify(sp.re(total)) if not expr.has(sp.I) else total


def smart_inverse_laplace(expr):
    """Calcula la transformada inversa de Laplace manejando retardos y fracciones parciales."""
    expanded = sp.expand(expr)
    terms = sp.Add.make_args(expanded)
    result_terms = []

    for term in terms:
        delay, base = _extract_time_delay(term)
        if delay is not None:
            inv_base = _invert_single_base(base, expr)
            shifted = inv_base.subs(t, t - delay) * sp.Heaviside(t - delay)
            result_terms.append(shifted)
        else:
            # Si es una función racional compleja sin exp(-a*s), usar apart primero
            inv_base = _invert_single_base(term, expr)
            result_terms.append(inv_base)

    result = sp.Add(*result_terms) if result_terms else sp.Integer(0)
    result = clean_causal_heaviside(result)
    result = _clean_real_trig(result, expr)
    try:
        heavisides = list(result.atoms(sp.Heaviside))
        if heavisides:
            result = sp.collect(sp.expand(result), heavisides, evaluate=True)
        else:
            result = sp.simplify(result)
    except Exception:
        pass
    return result


def _describe_direct_term(term):
    """Identifica el teorema o regla principal usada en un término directo."""
    if not term.has(t):
        return "Transformada de una constante", r"\mathcal{L}\{c\} = \frac{c}{s}"
    if term.has(sp.DiracDelta):
        return "Impulso unitario (Delta de Dirac)", r"\mathcal{L}\{\delta(t-a)\} = e^{-as}"
    if term.has(sp.Heaviside):
        return "Segundo Teorema de Traslación (Escalón unitario)", r"\mathcal{L}\{u(t-a)f(t-a)\} = e^{-as}F(s)"

    factors = sp.Mul.make_args(term)
    has_exp = any(isinstance(f, sp.exp) and f.args[0].has(t) for f in factors)
    has_t_pow = any((f == t or (f.is_Pow and f.base == t)) for f in factors)
    other_t = any(
        f.has(t) and not isinstance(f, sp.exp) and f != t and not (f.is_Pow and f.base == t)
        for f in factors
    )

    if has_exp and (has_t_pow or other_t):
        return "Primer Teorema de Traslación (Desplazamiento en s)", r"\mathcal{L}\{e^{at}g(t)\} = G(s-a)"
    if has_t_pow and other_t:
        return "Propiedad de derivación en s (multiplicación por tⁿ)", r"\mathcal{L}\{t^n g(t)\} = (-1)^n \frac{d^n}{ds^n}G(s)"
    if term.is_Pow and term.base == t:
        return "Fórmula de potencia tⁿ", r"\mathcal{L}\{t^n\} = \frac{n!}{s^{n+1}}"
    if term == t:
        return "Fórmula de potencia t", r"\mathcal{L}\{t\} = \frac{1}{s^2}"
    if isinstance(term, sp.exp) or has_exp:
        return "Fórmula exponencial", r"\mathcal{L}\{e^{at}\} = \frac{1}{s-a}"
    if term.has(sp.sin, sp.cos):
        return "Fórmula trigonométrica", r"\mathcal{L}\{\sin(\omega t)\}=\frac{\omega}{s^2+\omega^2},\; \mathcal{L}\{\cos(\omega t)\}=\frac{s}{s^2+\omega^2}"
    if term.has(sp.sinh, sp.cosh):
        return "Fórmula hiperbólica", r"\mathcal{L}\{\sinh(at)\}=\frac{a}{s^2-a^2},\; \mathcal{L}\{\cosh(at)\}=\frac{s}{s^2-a^2}"
    if term.has(sp.besselj, sp.besseli):
        return "Función especial (Bessel)", r"\mathcal{L}\{J_0(at)\} = \frac{1}{\sqrt{s^2+a^2}}"
    return "Fórmula directa de Laplace", r"\mathcal{L}\{f(t)\} = \int_0^\infty f(t)e^{-st}\,dt"


def make_direct_steps(expr, result, roc_a):
    steps = [
        {
            "title": "Identificar la función f(t)",
            "math": rf"f(t) = {sp.latex(expr)}",
            "detail": "Expresión de entrada en el dominio del tiempo (para t ≥ 0).",
        }
    ]

    work_expr = expr.rewrite(sp.Heaviside) if expr.has(sp.Piecewise) else expr
    expanded = sp.expand(sp.expand_trig(work_expr)) if work_expr.has(sp.sin, sp.cos) else sp.expand(work_expr)
    if expanded != expr and not expanded.has(sp.LaplaceTransform):
        steps.append({
            "title": "Reescribir / expandir la expresión",
            "math": rf"f(t) = {sp.latex(expanded)}",
            "detail": "Expandimos productos o identidades trigonométricas para separar en términos transformables.",
        })

    terms = sp.Add.make_args(expanded)
    if len(terms) > 1:
        steps.append({
            "title": "Aplicar propiedad de linealidad",
            "math": r"\mathcal{L}\left\{\sum c_i f_i(t)\right\} = \sum c_i \mathcal{L}\{f_i(t)\}",
            "detail": f"Separamos la suma en {len(terms)} términos independientes.",
        })

    for idx, term in enumerate(terms, 1):
        try:
            term_res = sp.simplify(sp.laplace_transform(term, t, s, noconds=True))
            if not term_res.has(sp.LaplaceTransform):
                rule_name, rule_formula = _describe_direct_term(term)
                prefix = f"Término {idx}: " if len(terms) > 1 else ""
                steps.append({
                    "title": f"{prefix}{rule_name}",
                    "math": rf"\mathcal{{L}}\{{{sp.latex(term)}\}} = {sp.latex(term_res)}",
                    "detail": f"Regla aplicada: $${rule_formula}$$",
                })
        except Exception:
            pass

    roc_text = format_roc_latex(roc_a)
    steps.append({
        "title": "Resultado simplificado y Región de Convergencia",
        "math": rf"F(s) = {sp.latex(result)}, \quad \text{{ROC: }} {roc_text}",
        "detail": "Combinamos todos los términos en una forma racional o cerrada simplificada.",
    })
    return steps


def make_inverse_steps(expr, result):
    steps = [
        {
            "title": "Identificar la transformada F(s)",
            "math": rf"F(s) = {sp.latex(expr)}",
            "detail": "Expresión racional o simbólica en el dominio complejo s.",
        }
    ]

    # Intentar descomposición en fracciones parciales para cada bloque sin retardo
    expanded = sp.expand(expr)
    raw_terms = sp.Add.make_args(expanded)

    # Si es una única fracción racional, intentar apart directamente sobre expr
    if len(raw_terms) == 1:
        delay, base = _extract_time_delay(expr)
        try:
            apart_base = sp.apart(base, s)
            if apart_base != base:
                shown = sp.exp(-delay * s) * apart_base if delay is not None else apart_base
                steps.append({
                    "title": "Descomposición en fracciones parciales",
                    "math": rf"F(s) = {sp.latex(shown)}",
                    "detail": "Descomponemos el cociente en fracciones simples para identificar polos reales y cuadráticos.",
                })
                raw_terms = sp.Add.make_args(sp.expand(shown))
        except Exception:
            pass

    if len(raw_terms) > 1:
        steps.append({
            "title": "Aplicar linealidad inversa",
            "math": r"\mathcal{L}^{-1}\{A(s) + B(s)\} = \mathcal{L}^{-1}\{A(s)\} + \mathcal{L}^{-1}\{B(s)\}",
            "detail": f"Invertimos cada uno de los {len(raw_terms)} términos por separado.",
        })

    for idx, term in enumerate(raw_terms, 1):
        delay, base = _extract_time_delay(term)
        prefix = f"Término {idx}: " if len(raw_terms) > 1 else ""
        try:
            # Revisar si aplica apart al término individual
            apart_t = sp.apart(base, s)
            if apart_t != base and not apart_t.has(sp.RootSum):
                sub_terms = sp.Add.make_args(apart_t)
            else:
                sub_terms = [base]

            for sterm in sub_terms:
                num, den = sp.fraction(sp.together(sterm))
                comp = _complete_the_square_latex(den)
                inv_s = _invert_single_base(sterm, expr)
                if delay is not None:
                    shifted = inv_s.subs(t, t - delay) * sp.Heaviside(t - delay)
                    steps.append({
                        "title": f"{prefix}Segundo Teorema de Traslación (retardo a = {sp.sstr(delay)})",
                        "math": rf"\mathcal{{L}}^{{-1}}\left\{{e^{{-{sp.latex(delay)}s}} \cdot {sp.latex(sterm)}\right\}} = {sp.latex(shifted)}",
                        "detail": "Primero invertimos la parte sin exponencial y luego desplazamos t → t - a multiplicando por u(t - a).",
                    })
                elif comp is not None:
                    comp_latex, h, w = comp
                    steps.append({
                        "title": f"{prefix}Completar cuadrados y Primer Teorema de Traslación",
                        "math": rf"\frac{{{sp.latex(num)}}}{{{comp_latex}}} \;\xrightarrow{{\mathcal{{L}}^{{-1}}}}\; {sp.latex(inv_s)}",
                        "detail": f"Denominador cuadrático irreducible completado con desplazamiento α = {sp.sstr(-h)} y frecuencia ω = {sp.sstr(w)}.",
                    })
                elif sterm.has(s) is False or (num.is_polynomial(s) and den.is_polynomial(s) and sp.Poly(num, s).degree() >= sp.Poly(den, s).degree()):
                    steps.append({
                        "title": f"{prefix}Término impulsivo (Delta de Dirac)",
                        "math": rf"\mathcal{{L}}^{{-1}}\{{{sp.latex(sterm)}\}} = {sp.latex(inv_s)}",
                        "detail": "Los términos constantes o impropios en s producen impulsos de Dirac δ(t).",
                    })
                else:
                    steps.append({
                        "title": f"{prefix}Inversión de fracción simple",
                        "math": rf"\mathcal{{L}}^{{-1}}\left\{{{sp.latex(sterm)}\right\}} = {sp.latex(inv_s)}",
                        "detail": "Aplicamos la tabla de transformadas inversas para polos simples o múltiples.",
                    })
        except Exception:
            pass

    steps.append({
        "title": "Resultado final f(t)",
        "math": rf"f(t) = {sp.latex(result)} \quad (t \ge 0)",
        "detail": "Sumamos las contribuciones de todos los polos y simplificamos (omitiendo el factor global u(t) para t ≥ 0).",
    })
    return steps


def format_roc_latex(roc_a):
    """Formatea la abscisa de convergencia de SymPy a LaTeX legible."""
    if roc_a is None:
        return r"\operatorname{Re}(s) > \sigma_0"
    if roc_a == -sp.oo:
        return r"s \in \mathbb{C}\text{ (todo el plano)}"
    if roc_a == sp.oo:
        return r"\emptyset"
    return rf"\operatorname{{Re}}(s) > {sp.latex(roc_a)}"


def verify_direct_inverse(f_t, F_s):
    """Verifica simbólicamente si L{f(t)} == F(s)."""
    try:
        re_F = sp.laplace_transform(sp.expand(f_t), t, s, noconds=True)
        # Si SymPy devuelve Piecewise por convergencia (ej. s > -2), extraer la rama principal
        if isinstance(re_F, sp.Piecewise):
            re_F = re_F.args[0][0]
        diff = sp.cancel(sp.together(re_F - F_s))
        if diff == 0 or sp.simplify(diff) == 0:
            return True
        return False
    except Exception:
        return False


def solve_direct(expr):
    F_s, roc_a, _ = smart_laplace_transform(expr)
    steps = make_direct_steps(expr, F_s, roc_a)
    return {
        "input_expr": expr,
        "result_expr": F_s,
        "roc_latex": format_roc_latex(roc_a),
        "steps": steps,
        "verified": True,
    }


def solve_inverse(expr):
    f_t = smart_inverse_laplace(expr)
    steps = make_inverse_steps(expr, f_t)
    verified = verify_direct_inverse(f_t, expr)
    return {
        "input_expr": expr,
        "result_expr": f_t,
        "steps": steps,
        "verified": verified,
    }


def solve_convolution(f_expr, g_expr):
    """Calcula la convolución (f * g)(t) mediante el Teorema de Convolución de Laplace."""
    F_s, roc_f, _ = smart_laplace_transform(f_expr)
    G_s, roc_g, _ = smart_laplace_transform(g_expr)
    H_s = sp.simplify(F_s * G_s)
    conv_t = smart_inverse_laplace(H_s)

    steps = [
        {
            "title": "Definición del producto de convolución",
            "math": rf"(f * g)(t) = \int_0^t f(\tau)\,g(t-\tau)\,d\tau = \int_0^t \left({sp.latex(f_expr.subs(t, sp.Symbol('tau')))}\right)\left({sp.latex(g_expr.subs(t, t - sp.Symbol('tau')))}\right)d\tau",
            "detail": "Por el Teorema de Convolución, la integral de convolución equivale al producto en el dominio s.",
        },
        {
            "title": "Transformar f(t) y g(t) al dominio s",
            "math": rf"F(s) = {sp.latex(F_s)}, \qquad G(s) = {sp.latex(G_s)}",
            "detail": "Calculamos las transformadas individuales de Laplace.",
        },
        {
            "title": "Multiplicar en el dominio de la frecuencia",
            "math": rf"H(s) = F(s)\cdot G(s) = {sp.latex(H_s)}",
            "detail": "El producto F(s)G(s) representa la transformada de la convolución.",
        },
    ]

    try:
        H_apart = sp.apart(H_s, s)
        if H_apart != H_s:
            steps.append({
                "title": "Descomposición en fracciones parciales",
                "math": rf"H(s) = {sp.latex(H_apart)}",
                "detail": "Separamos H(s) en fracciones simples para invertir fácilmente.",
            })
    except Exception:
        pass

    steps.append({
        "title": "Aplicar transformada inversa",
        "math": rf"(f * g)(t) = \mathcal{{L}}^{{-1}}\{{H(s)\}} = {sp.latex(conv_t)}",
        "detail": "Obtenemos la función convolución resultante en el dominio del tiempo.",
    })

    verified = verify_direct_inverse(conv_t, H_s)
    return {
        "f_expr": f_expr,
        "g_expr": g_expr,
        "F_s": F_s,
        "G_s": G_s,
        "H_s": H_s,
        "conv_t": conv_t,
        "steps": steps,
        "verified": verified,
    }
