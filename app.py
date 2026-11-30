from flask import Flask, render_template, request, jsonify
import ast
import math
import numpy as np
import sympy as sp

app = Flask(__name__)

t, s = sp.symbols("t s", real=True)
ALLOWED_NAMES = {
    "t": t, "s": s,
    "pi": sp.pi, "E": sp.E,
    "sin": sp.sin, "cos": sp.cos, "tan": sp.tan,
    "asin": sp.asin, "acos": sp.acos, "atan": sp.atan,
    "sinh": sp.sinh, "cosh": sp.cosh, "tanh": sp.tanh,
    "exp": sp.exp, "log": sp.log, "sqrt": sp.sqrt,
    "Abs": sp.Abs
}
ALLOWED_BINARY = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a ** b
}


def safe_parse(expression, variable):
    """Parser limitado: acepta operaciones y funciones matemáticas conocidas."""
    if not isinstance(expression, str) or not expression.strip():
        raise ValueError("Escribe una expresión matemática.")

    # Permite multiplicación implícita sencilla: 2t no se admite; escribe 2*t.
    try:
        tree = ast.parse(expression.replace("^", "**"), mode="eval")
    except SyntaxError:
        raise ValueError("No se pudo interpretar la expresión. Revisa su sintaxis.")

    def convert(node):
        if isinstance(node, ast.Expression):
            return convert(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return sp.sympify(node.value)
        if isinstance(node, ast.Name):
            if node.id not in ALLOWED_NAMES:
                raise ValueError(f"Símbolo no permitido: {node.id}. Usa t o s según la operación.")
            return ALLOWED_NAMES[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in ALLOWED_BINARY:
            left, right = convert(node.left), convert(node.right)
            if isinstance(node.op, ast.Div):
                return left / right
            return ALLOWED_BINARY[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = convert(node.operand)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            name = node.func.id
            if name not in ALLOWED_NAMES or not callable(ALLOWED_NAMES[name]):
                raise ValueError(f"Función no permitida: {name}")
            if node.keywords or len(node.args) != 1:
                raise ValueError("Las funciones deben tener exactamente un argumento.")
            return ALLOWED_NAMES[name](convert(node.args[0]))
        raise ValueError("La expresión contiene una operación no permitida.")

    result = convert(tree)
    if variable not in result.free_symbols and result.free_symbols:
        raise ValueError(f"Para esta operación utiliza la variable {variable}.")
    if result.free_symbols - {variable}:
        raise ValueError(f"Solo se permite la variable {variable}.")
    return result


def latex(expr):
    return sp.latex(expr)


def make_steps(expr, result, mode):
    steps = []
    variable = t if mode == "direct" else s
    terms = sp.Add.make_args(sp.expand(expr))

    if mode == "direct":
        steps.append({
            "title": "1. Identificar la función",
            "math": rf"f(t)={latex(expr)}",
            "detail": "Esta es la función que vamos a transformar."
        })
        if len(terms) > 1:
            steps.append({
                "title": "2. Aplicar la propiedad de linealidad",
                "math": rf"\mathcal{{L}}\{{{latex(expr)}\}}="
                        + r"\sum \mathcal{L}\{\text{cada término}\}",
                "detail": "Separamos la suma o resta en transformadas individuales."
            })
        else:
            steps.append({
                "title": "2. Aplicar la definición o fórmula conocida",
                "math": rf"\mathcal{{L}}\{{{latex(expr)}\}}",
                "detail": "Identificamos la forma de la función y aplicamos su fórmula de Laplace."
            })
        for term in terms:
            try:
                term_result = sp.laplace_transform(term, t, s, noconds=True)
                steps.append({
                    "title": f"Transformar el término: {sp.sstr(term)}",
                    "math": rf"\mathcal{{L}}\{{{latex(term)}\}}={latex(term_result)}",
                    "detail": "Aplicamos la fórmula correspondiente a este término."
                })
            except Exception:
                pass
        steps.append({
            "title": "Resultado final",
            "math": rf"F(s)={latex(result)}",
            "detail": "Combinamos los resultados y simplificamos."
        })
    else:
        steps.append({
            "title": "1. Identificar la expresión",
            "math": rf"F(s)={latex(expr)}",
            "detail": "Esta es la expresión cuya transformada inversa buscamos."
        })
        if len(terms) > 1:
            steps.append({
                "title": "2. Aplicar la propiedad de linealidad",
                "math": r"\mathcal{L}^{-1}\{A(s)+B(s)\}"
                        r"=\mathcal{L}^{-1}\{A(s)\}+\mathcal{L}^{-1}\{B(s)\}",
                "detail": "Separamos la expresión en términos más sencillos."
            })
        else:
            steps.append({
                "title": "2. Identificar una fórmula conocida",
                "math": rf"\mathcal{{L}}^{{-1}}\{{{latex(expr)}\}}",
                "detail": "Comparamos la expresión con las fórmulas de la tabla de transformadas inversas."
            })
        for term in terms:
            try:
                term_result = sp.inverse_laplace_transform(term, s, t)
                steps.append({
                    "title": f"Invertir el término: {sp.sstr(term)}",
                    "math": rf"\mathcal{{L}}^{{-1}}\{{{latex(term)}\}}={latex(term_result)}",
                    "detail": "Aplicamos la fórmula inversa correspondiente."
                })
            except Exception:
                pass
        steps.append({
            "title": "Resultado final",
            "math": rf"f(t)={latex(result)}",
            "detail": "Sumamos los términos obtenidos y presentamos la función original."
        })
    return steps


def sample_curve(expr, variable, start, stop, count=180):
    x_values = np.linspace(start, stop, count)
    fn = sp.lambdify(variable, expr, modules=["numpy"])
    y_values = []
    for x in x_values:
        try:
            value = complex(fn(float(x)))
            if abs(value.imag) > 1e-7 or not math.isfinite(value.real):
                y_values.append(None)
            else:
                y_values.append(float(value.real))
        except Exception:
            y_values.append(None)
    return {"x": x_values.tolist(), "y": y_values}


@app.route("/")
def index():
    return render_template("index.html")


@app.post("/api/calculate")
def calculate():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode")
    expression = data.get("expression", "")

    if mode not in ("direct", "inverse"):
        return jsonify({"error": "Selecciona transformada directa o inversa."}), 400

    try:
        if mode == "direct":
            expr = safe_parse(expression, t)
            result = sp.simplify(sp.laplace_transform(expr, t, s, noconds=True))
            steps = make_steps(expr, result, mode)
            curves = {
                "original": sample_curve(expr, t, 0, 10),
                "transformed": sample_curve(result, s, 0.15, 10)
            }
            original_label, transformed_label = "f(t)", "F(s)"
        else:
            expr = safe_parse(expression, s)
            result = sp.simplify(sp.inverse_laplace_transform(expr, s, t))
            steps = make_steps(expr, result, mode)
            curves = {
                "original": sample_curve(expr, s, 0.15, 10),
                "transformed": sample_curve(result, t, 0, 10)
            }
            original_label, transformed_label = "F(s)", "f(t)"

        return jsonify({
            "input_latex": latex(expr),
            "result_latex": latex(result),
            "steps": steps,
            "curves": curves,
            "labels": {"original": original_label, "transformed": transformed_label}
        })
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except Exception:
        return jsonify({
            "error": "No se pudo resolver esta expresión. Comprueba la sintaxis o prueba con una función más sencilla."
        }), 400


if __name__ == "__main__":
    app.run(debug=True)
