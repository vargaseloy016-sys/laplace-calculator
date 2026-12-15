import ast
import io
import re
import tokenize
import sympy as sp

t = sp.Symbol("t", real=True)
tau = sp.Symbol("tau", real=True)
s = sp.Symbol("s")

# Constantes simbólicas permitidas
ALLOWED_CONSTANTS = {
    "pi": sp.pi,
    "E": sp.E,
    "e": sp.E,
    "I": sp.I,
    "oo": sp.oo,
    "True": sp.true,
    "False": sp.false,
}

# Funciones permitidas: nombre -> (callable, min_args, max_args)
ALLOWED_FUNCTIONS = {
    "sin": (sp.sin, 1, 1),
    "sen": (sp.sin, 1, 1),
    "cos": (sp.cos, 1, 1),
    "tan": (sp.tan, 1, 1),
    "tg": (sp.tan, 1, 1),
    "cot": (sp.cot, 1, 1),
    "sec": (sp.sec, 1, 1),
    "csc": (sp.csc, 1, 1),
    "asin": (sp.asin, 1, 1),
    "arcsin": (sp.asin, 1, 1),
    "arcsen": (sp.asin, 1, 1),
    "acos": (sp.acos, 1, 1),
    "arccos": (sp.acos, 1, 1),
    "atan": (sp.atan, 1, 1),
    "arctan": (sp.atan, 1, 1),
    "arctg": (sp.atan, 1, 1),
    "sinh": (sp.sinh, 1, 1),
    "cosh": (sp.cosh, 1, 1),
    "tanh": (sp.tanh, 1, 1),
    "coth": (sp.coth, 1, 1),
    "sech": (sp.sech, 1, 1),
    "csch": (sp.csch, 1, 1),
    "asinh": (sp.asinh, 1, 1),
    "acosh": (sp.acosh, 1, 1),
    "atanh": (sp.atanh, 1, 1),
    "exp": (sp.exp, 1, 1),
    "log": (sp.log, 1, 2),
    "ln": (sp.log, 1, 1),
    "sqrt": (sp.sqrt, 1, 1),
    "root": (sp.root, 2, 2),
    "Abs": (sp.Abs, 1, 1),
    "abs": (sp.Abs, 1, 1),
    "sign": (sp.sign, 1, 1),
    "floor": (sp.floor, 1, 1),
    "ceiling": (sp.ceiling, 1, 1),
    "erf": (sp.erf, 1, 1),
    "erfc": (sp.erfc, 1, 1),
    "gamma": (sp.gamma, 1, 1),
    "factorial": (sp.factorial, 1, 1),
    "Heaviside": (sp.Heaviside, 1, 2),
    "u": (sp.Heaviside, 1, 2),
    "H": (sp.Heaviside, 1, 2),
    "DiracDelta": (sp.DiracDelta, 1, 2),
    "delta": (sp.DiracDelta, 1, 2),
    "besselj": (sp.besselj, 2, 2),
    "bessely": (sp.bessely, 2, 2),
    "besseli": (sp.besseli, 2, 2),
    "besselk": (sp.besselk, 2, 2),
    "Max": (sp.Max, 2, 10),
    "Min": (sp.Min, 2, 10),
    "Piecewise": (sp.Piecewise, 1, 10),
}

ALLOWED_BINARY = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a ** b,
}

MAX_EXPR_LENGTH = 500


def normalize_unicode(text: str) -> str:
    """Reemplaza caracteres matemáticos Unicode comunes por equivalentes ASCII."""
    replacements = {
        "−": "-",
        "–": "-",
        "—": "-",
        "×": "*",
        "·": "*",
        "÷": "/",
        "π": "pi",
        "δ": "delta",
        "′": "'",
        "″": "''",
        "‴": "'''",
        "^": "**",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text


def insert_implicit_multiplication(expr_str: str, extra_callables=None) -> str:
    """Inserta multiplicación implícita segura usando el tokenizador de Python."""
    callable_names = set(ALLOWED_FUNCTIONS.keys())
    if extra_callables:
        callable_names.update(extra_callables)

    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(expr_str).readline))
    except tokenize.TokenError:
        return expr_str

    result = []
    prev_tok = None
    for tok in tokens:
        if tok.type in (tokenize.ENDMARKER, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT):
            continue

        if prev_tok is not None:
            p_type, p_str = prev_tok.type, prev_tok.string
            c_type, c_str = tok.type, tok.string

            need_mul = False
            # 2t, 2sin(t), 2(t+1)
            if p_type == tokenize.NUMBER and (c_type == tokenize.NAME or c_str == "("):
                need_mul = True
            # (s+1)(s+2), (s+1)t, (s+1)2
            elif p_str == ")" and (c_str == "(" or c_type in (tokenize.NAME, tokenize.NUMBER)):
                need_mul = True
            # t exp(t), pi t, y' sin(t)
            elif p_type == tokenize.NAME and c_type == tokenize.NAME:
                need_mul = True
            # t(t+1) cuando 't' no es una función conocida
            elif p_type == tokenize.NAME and c_str == "(" and p_str not in callable_names:
                need_mul = True

            if need_mul:
                result.append("*")

        result.append(tok.string)
        prev_tok = tok

    return " ".join(result)


def _eval_ast(node, symbols_map, extra_funcs=None, depth=0):
    if depth > 60:
        raise ValueError("La expresión es demasiado profunda o compleja.")

    if isinstance(node, ast.Expression):
        return _eval_ast(node.body, symbols_map, extra_funcs, depth + 1)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return sp.true if node.value else sp.false
        if isinstance(node.value, int):
            return sp.Integer(node.value)
        if isinstance(node.value, float):
            return sp.nsimplify(node.value, rational=True, tolerance=1e-10) if abs(node.value) < 1e9 else sp.Float(node.value)
        raise ValueError("Constante no permitida en la expresión.")

    if isinstance(node, ast.Name):
        if node.id in symbols_map:
            return symbols_map[node.id]
        if node.id in ALLOWED_CONSTANTS:
            return ALLOWED_CONSTANTS[node.id]
        raise ValueError(f"Símbolo no reconocido: '{node.id}'.")

    if isinstance(node, ast.BinOp) and type(node.op) in ALLOWED_BINARY:
        left = _eval_ast(node.left, symbols_map, extra_funcs, depth + 1)
        right = _eval_ast(node.right, symbols_map, extra_funcs, depth + 1)
        if isinstance(node.op, ast.Pow):
            if isinstance(right, sp.Number) and abs(right) > 50:
                raise ValueError("Exponente demasiado grande (máximo ±50).")
        return ALLOWED_BINARY[type(node.op)](left, right)

    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        val = _eval_ast(node.operand, symbols_map, extra_funcs, depth + 1)
        return val if isinstance(node.op, ast.UAdd) else -val

    if isinstance(node, ast.Tuple):
        return tuple(_eval_ast(el, symbols_map, extra_funcs, depth + 1) for el in node.elts)

    if isinstance(node, ast.Compare):
        if len(node.ops) != 1 or len(node.comparators) != 1:
            raise ValueError("Las comparaciones deben ser simples (ej. t < 2).")
        left = _eval_ast(node.left, symbols_map, extra_funcs, depth + 1)
        right = _eval_ast(node.comparators[0], symbols_map, extra_funcs, depth + 1)
        op = node.ops[0]
        if isinstance(op, ast.Lt):
            return sp.Lt(left, right)
        if isinstance(op, ast.LtE):
            return sp.Le(left, right)
        if isinstance(op, ast.Gt):
            return sp.Gt(left, right)
        if isinstance(op, ast.GtE):
            return sp.Ge(left, right)
        raise ValueError("Operador de comparación no permitido.")

    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        name = node.func.id
        if node.keywords:
            raise ValueError("No se admiten argumentos con nombre en funciones.")
        if extra_funcs and name in extra_funcs:
            args = [_eval_ast(arg, symbols_map, extra_funcs, depth + 1) for arg in node.args]
            return extra_funcs[name](*args)
        if name not in ALLOWED_FUNCTIONS:
            raise ValueError(f"Función no permitida: '{name}'.")
        func, min_args, max_args = ALLOWED_FUNCTIONS[name]
        if not (min_args <= len(node.args) <= max_args):
            raise ValueError(f"La función '{name}' espera entre {min_args} y {max_args} argumento(s).")
        args = [_eval_ast(arg, symbols_map, extra_funcs, depth + 1) for arg in node.args]
        return func(*args)

    raise ValueError("La expresión contiene una sintaxis u operación no permitida.")


def safe_parse(expression: str, variable: sp.Symbol, allow_constant: bool = True):
    """Parsea una expresión matemática de forma segura para la variable indicada."""
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("Escribe una expresión matemática.")
    if len(expression) > MAX_EXPR_LENGTH:
        raise ValueError(f"La expresión supera el límite de {MAX_EXPR_LENGTH} caracteres.")

    cleaned = normalize_unicode(expression.strip())
    prepared = insert_implicit_multiplication(cleaned)

    try:
        tree = ast.parse(prepared, mode="eval")
    except SyntaxError:
        raise ValueError("No se pudo interpretar la expresión. Revisa los paréntesis y operadores.")

    symbols_map = {variable.name: variable}
    result = _eval_ast(tree, symbols_map)

    if isinstance(result, tuple):
        raise ValueError("La expresión no puede ser una tupla.")

    other_vars = {t, s} - {variable}
    for ov in other_vars:
        if ov in result.free_symbols:
            raise ValueError(f"Para esta operación usa la variable '{variable.name}', no '{ov.name}'.")

    if not allow_constant and variable not in result.free_symbols and result.free_symbols:
        raise ValueError(f"Solo se permite la variable '{variable.name}'.")

    return result


def parse_symbolic_value(expr_str: str, extra_symbols=None):
    """Parsea un valor numérico o simbólico (ej. para condiciones iniciales como 'pi/2' o 'c1')."""
    if not isinstance(expr_str, str) or not expr_str.strip():
        raise ValueError("Valor vacío.")
    cleaned = normalize_unicode(expr_str.strip())
    prepared = insert_implicit_multiplication(cleaned)
    try:
        tree = ast.parse(prepared, mode="eval")
    except SyntaxError:
        raise ValueError(f"No se pudo interpretar '{expr_str}'.")
    symbols_map = dict(extra_symbols or {})
    return _eval_ast(tree, symbols_map)


def normalize_ode_notation(expr_str: str, dep_vars: list[str]) -> str:
    """Convierte notación diferencial (y', y'', dy/dt, d^2y/dt^2, int(y)) a llamadas internas."""
    text = normalize_unicode(expr_str)

    # Notación de Leibniz: d^2y/dt^2, d2y/dt2, dy/dt
    for v in dep_vars:
        # d**n v / dt**n (ya que ^ se convirtió en **)
        text = re.sub(
            rf"(?<![a-zA-Z_])d\s*(?:\*\*\s*(\d+)|(\d+))?\s*{re.escape(v)}\s*/\s*d\s*t(?:\s*(?:\*\*|\^)?\s*\d+)?(?![a-zA-Z0-9_])",
            lambda m: f"__DERIV_{m.group(1) or m.group(2) or '1'}({v})",
            text,
        )

    # Notación prima: y''', y''(t), y'(t), y'
    vars_pattern = "|".join(re.escape(v) for v in sorted(dep_vars, key=len, reverse=True))
    text = re.sub(
        rf"(?<![a-zA-Z_])({vars_pattern})\s*('{{1,6}})(?:\s*\(\s*t\s*\))?",
        lambda m: f"__DERIV_{len(m.group(2))}({m.group(1)})",
        text,
    )

    # y(t) -> y
    text = re.sub(
        rf"(?<![a-zA-Z_])({vars_pattern})\s*\(\s*t\s*\)",
        lambda m: m.group(1),
        text,
    )

    # int(y) o integral(y) -> __INT__(y)
    text = re.sub(r"\b(?:int|integral)\s*\(", "__INT__(", text)

    return text


def parse_ode_side(expr_str: str, dep_vars: list[str]):
    """Parsea un lado de una ecuación diferencial en t y funciones desconocidas."""
    if not isinstance(expr_str, str) or not expr_str.strip():
        raise ValueError("Falta un lado de la ecuación.")
    if len(expr_str) > MAX_EXPR_LENGTH:
        raise ValueError(f"La ecuación supera el límite de {MAX_EXPR_LENGTH} caracteres.")

    normalized = normalize_ode_notation(expr_str.strip(), dep_vars)
    deriv_names = [f"__DERIV_{k}" for k in range(1, 7)] + ["__INT__"]
    prepared = insert_implicit_multiplication(normalized, extra_callables=deriv_names)

    try:
        tree = ast.parse(prepared, mode="eval")
    except SyntaxError:
        raise ValueError(f"Error de sintaxis cerca de: '{expr_str}'.")

    func_map = {v: sp.Function(v)(t) for v in dep_vars}
    symbols_map = {"t": t, **{v: func_map[v] for v in dep_vars}}

    extra_funcs = {
        "__INT__": lambda arg: sp.Integral(arg.subs(t, tau), (tau, 0, t)),
    }
    for k in range(1, 7):
        extra_funcs[f"__DERIV_{k}"] = (lambda order: lambda arg: sp.Derivative(arg, (t, order)))(k)

    return _eval_ast(tree, symbols_map, extra_funcs=extra_funcs)
