LAPLACE CALCULATOR - VERSION 2.0
=================================

FUNCIONALIDADES PRINCIPALES
- Transformada Directa de Laplace L{f(t)} con Región de Convergencia (ROC) y explicación de teoremas.
- Transformada Inversa de Laplace L⁻¹{F(s)} con fracciones parciales, completación de cuadrados, polos complejos/repetidos y retardos e^(-as).
- Resolvedor de Ecuaciones Diferenciales (EDOs) de orden n, ecuaciones integro-diferenciales (int(y)) y sistemas acoplados (separados por ';') con verificación simbólica automática.
- Producto de Convolución (f * g)(t) mediante el Teorema de Convolución.
- Gráficas interactivas en Plotly: zoom/pan con remuestreo dinámico (/api/sample), inspector de puntos con deslizador, derivada f'(t) e integral acumulada, escala logarítmica, asíntotas en polos reales, impulsos δ(t-a), vista ampliada y descarga PNG.
- Diagrama interactivo de Polos y Ceros en el plano complejo s con malla ζ/ωₙ, sombreado ROC, análisis de estabilidad y detalle al hacer clic en cada polo o cero.
- Vista previa LaTeX en tiempo real, teclado matemático rápido, tabla de transformadas clicable e historial local.

REQUISITOS
- Python 3.10 o superior
- Conexión a Internet para cargar MathJax, Plotly.js y Google Fonts desde CDN.

EJECUCIÓN EN WINDOWS
1. Activa el entorno virtual:
   venv\Scripts\activate
2. Instala dependencias (si es necesario):
   pip install -r requirements.txt
3. Ejecuta la aplicación:
   python app.py
4. Abre en el navegador:
   http://127.0.0.1:5000

SINTAXIS ADMITIDA
- Multiplicación implícita y explícita: 2t, 3sin(2t), (s+1)(s+2), 3*t
- Potencias: t^2 o t**2
- Escalón unitario: u(t-2) o Heaviside(t-2)
- Impulso unitario (Delta de Dirac): delta(t-1) o DiracDelta(t-1)
- Funciones: sin/sen, cos, tan/tg, sinh, cosh, exp, log/ln, sqrt, besselj, erf, gamma, Piecewise
- Constantes: pi, e/E, I
- EDOs y Sistemas: y'' + 4y' + 13y = 20exp(-t)cos(2t), y' + 2y + int(y) = exp(-t), x' = 2x - y; y' = x + 2y
