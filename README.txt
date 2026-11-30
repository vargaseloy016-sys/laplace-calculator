LAPLACE CALCULATOR - PRIMERA VERSION
====================================

REQUISITOS
- Python 3.10 o superior
- Visual Studio Code (recomendado)
- Conexión a Internet para cargar MathJax, Plotly.js y Google Fonts desde CDN.

INSTALACIÓN EN WINDOWS
1. Descomprime laplace-calculator.zip.
2. Abre la carpeta laplace-calculator en Visual Studio Code.
3. Abre la terminal integrada.
4. Crea un entorno virtual:

   py -m venv venv

5. Activa el entorno:

   venv\Scripts\activate

6. Instala las dependencias:

   pip install -r requirements.txt

7. Ejecuta la aplicación:

   py app.py

8. Abre en el navegador:

   http://127.0.0.1:5000

SINTAXIS DE LAS EXPRESIONES
- Multiplicación: 3*t
- Potencia: t**2
- División: 1/(s+2)
- Exponencial: exp(-3*t)
- Seno: sin(2*t)
- Coseno: cos(3*t)
- Raíz: sqrt(t)
- Logaritmo natural: log(t)
- Constante pi: pi
- Constante de Euler: E

IMPORTANTE
Esta es una primera versión educativa para transformadas directas e inversas.
El desarrollo de pasos es explicativo y automático, pero todavía no equivale
a una demostración formal completa para todos los tipos de ejercicios.
Las gráficas muestran una ventana numérica limitada y pueden presentar cortes
en singularidades o discontinuidades.

SEGURIDAD Y PUBLICACIÓN
El parser limita los símbolos y operaciones admitidos. Aun así, antes de
publicar esta aplicación para uso público, configura un servidor de producción,
desactiva debug, añade límites de peticiones y validación adicional, y revisa
la seguridad del despliegue. No uses el servidor de desarrollo de Flask
como servidor público.
