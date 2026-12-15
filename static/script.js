let currentMode = "direct";
let lastResultLatex = "";
let lastResultSympy = "";
let activeInput = null;
let previewTimer = null;

const chartState = {
  timeSeries: [],
  freqSeries: [],
  poleZero: null,
  showDeriv: false,
  showIntegral: false,
  timeSlider: false,
  showMag: false,
  logY: false,
  showAsym: true,
  freqSlider: false,
  showDampingGrid: true,
  showRocShade: true,
  timeInspectIdx: null,
  freqInspectIdx: null,
  relayoutGuard: {originalChart: false, transformedChart: false},
  relayoutTimers: {originalChart: null, transformedChart: null},
  lastTraces: {originalChart: [], transformedChart: [], poleZeroChart: []},
  lastLayouts: {originalChart: {}, transformedChart: {}, poleZeroChart: {}}
};

const expressionInput = document.getElementById("expression");
const expression2Input = document.getElementById("expression2");
const icInput = document.getElementById("initialConditions");
const calculateButton = document.getElementById("calculateButton");
const emptyState = document.getElementById("emptyState");
const resultContent = document.getElementById("resultContent");
const errorMessage = document.getElementById("errorMessage");
const stepsContainer = document.getElementById("stepsContainer");

activeInput = expressionInput;
[expressionInput, expression2Input, icInput].forEach(el => {
  el.addEventListener("focus", () => { activeInput = el; });
});

const examples = {
  direct: [
    ["Polinomio", "3t^2 + 2t + 5"],
    ["Amortiguada", "exp(-2t)*sin(3t)"],
    ["Escalón u(t-a)", "u(t-2)*(t-2)^2"],
    ["Impulso δ(t-a)", "3*delta(t-1) + cos(2t)"],
    ["Mult. por t²", "t^2 * exp(-t) * cos(t)"],
    ["Bessel J₀(t)", "besselj(0, t)"]
  ],
  inverse: [
    ["Potencia", "6/s^3"],
    ["Fracc. Parciales", "(3s+7)/((s-1)*(s+2)*(s+3))"],
    ["Cuadrática Irred.", "(2s+5)/(s^2+4s+13)"],
    ["Polos Repetidos", "(s+1)/(s+2)^3"],
    ["Retardo exp(-as)", "exp(-2s)/(s*(s+1))"],
    ["Resonancia s/(s²+4)²", "s/(s^2+4)^2"]
  ],
  ode: [
    ["2° Orden Amortig.", "y'' + 4y' + 13y = 20exp(-t)cos(2t)", "y(0)=1, y'(0)=0"],
    ["Resonancia Pura", "y'' + 4y = 8cos(2t)", "y(0)=0, y'(0)=0"],
    ["Impulso + Escalón", "y'' + 2y' + 5y = delta(t-pi) + u(t-1)", "y(0)=0, y'(0)=0"],
    ["3° Orden", "y''' - 3y'' + 3y' - y = t^2*exp(t)", "y(0)=1, y'(0)=0, y''(0)=-2"],
    ["Integro-Diferencial", "y' + 2y + int(y) = exp(-t)", "y(0)=1"],
    ["Sistema Acoplado 2×2", "x' = 2x - y + exp(-t); y' = x + 2y", "x(0)=1, y(0)=0"]
  ],
  convolution: [
    ["exp(-t) ∗ sin(t)", "exp(-t)", "sin(t)"],
    ["t ∗ exp(-2t)", "t", "exp(-2t)"],
    ["cos(2t) ∗ sin(2t)", "cos(2t)", "sin(2t)"],
    ["u(t-1) ∗ exp(-t)", "u(t-1)", "exp(-t)"]
  ]
};

const keypads = {
  direct: ["t^2", "exp(-2t)", "sin(3t)", "cos(2t)", "u(t-2)", "delta(t-1)", "sinh(t)", "besselj(0,t)", "pi", "e"],
  inverse: ["s^2", "1/(s+2)", "s/(s^2+4)", "exp(-2s)", "(s+1)^2", "1/s^3", "pi"],
  ode: ["y''", "y'", "y", "int(y)", "x'", "x", "exp(-t)", "sin(2t)", "u(t-1)", "delta(t-pi)", "; "],
  convolution: ["t", "exp(-t)", "sin(2t)", "cos(2t)", "u(t-1)", "t^2", "pi"]
};

const referenceRows = [
  ["1", "1/s", "Re(s) > 0", "1", "1/s", "direct"],
  ["t^n", "n! / s^(n+1)", "Re(s) > 0", "t^3", "6/s^4", "direct"],
  ["e^(at)", "1 / (s - a)", "Re(s) > a", "exp(-3t)", "1/(s+3)", "direct"],
  ["sin(ωt)", "ω / (s² + ω²)", "Re(s) > 0", "sin(4t)", "4/(s^2+16)", "direct"],
  ["cos(ωt)", "s / (s² + ω²)", "Re(s) > 0", "cos(4t)", "s/(s^2+16)", "direct"],
  ["e^(at)sin(ωt)", "ω / ((s-a)² + ω²)", "1er Teorema Traslación", "exp(-2t)*sin(3t)", "3/((s+2)^2+9)", "direct"],
  ["u(t - a)", "e^(-as) / s", "2do Teorema Traslación", "u(t-2)", "exp(-2s)/s", "direct"],
  ["δ(t - a)", "e^(-as)", "Impulso unitario", "delta(t-1)", "exp(-s)", "direct"],
  ["t^n f(t)", "(-1)^n d^n/ds^n F(s)", "Derivación en s", "t*sin(2t)", "4s/(s^2+4)^2", "direct"],
  ["(f * g)(t)", "F(s) · G(s)", "Convolución", "exp(-t)", "sin(t)", "convolution"]
];

function renderKeypad() {
  const grid = document.getElementById("keypadGrid");
  grid.innerHTML = "";
  (keypads[currentMode] || []).forEach(snippet => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "keypad-btn";
    btn.textContent = snippet;
    btn.addEventListener("click", () => insertSnippet(snippet));
    grid.appendChild(btn);
  });
}

function insertSnippet(snippet) {
  const target = activeInput && !activeInput.closest(".hidden") ? activeInput : expressionInput;
  const start = target.selectionStart ?? target.value.length;
  const end = target.selectionEnd ?? target.value.length;
  const before = target.value.slice(0, start);
  const after = target.value.slice(end);
  target.value = before + snippet + after;
  target.focus();
  const newPos = start + snippet.length;
  target.setSelectionRange(newPos, newPos);
  schedulePreview();
}

function renderExamples() {
  const list = document.getElementById("exampleList");
  list.innerHTML = "";
  examples[currentMode].forEach(item => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "example-chip";
    button.textContent = item[0];
    button.addEventListener("click", () => {
      expressionInput.value = item[1];
      if (currentMode === "ode") {
        icInput.value = item[2] || "";
      } else if (currentMode === "convolution") {
        expression2Input.value = item[2] || "";
      }
      schedulePreview();
    });
    list.appendChild(button);
  });
}

function setMode(mode) {
  currentMode = mode;
  document.querySelectorAll(".mode-button").forEach(button => {
    button.classList.toggle("active", button.dataset.mode === mode);
  });

  const secondGroup = document.getElementById("secondExpressionGroup");
  const icGroup = document.getElementById("icGroup");
  const prefix = document.getElementById("expressionPrefix");
  const mainLabel = document.getElementById("mainInputLabel");
  const hint = document.getElementById("inputHint");
  const btnText = calculateButton.querySelector("span:first-child");

  secondGroup.classList.toggle("hidden", mode !== "convolution");
  icGroup.classList.toggle("hidden", mode !== "ode");

  if (mode === "direct") {
    mainLabel.textContent = "FUNCIÓN EN EL TIEMPO";
    prefix.textContent = "f(t) =";
    expressionInput.placeholder = "3t^2 + 2exp(-t)sin(4t)";
    hint.textContent = "Usa la variable t. Admite multiplicación implícita, u(t-a) y delta(t-a).";
    btnText.textContent = "Calcular transformada directa";
  } else if (mode === "inverse") {
    mainLabel.textContent = "FUNCIÓN EN EL DOMINIO s";
    prefix.textContent = "F(s) =";
    expressionInput.placeholder = "(3s+7)/((s-1)*(s+2)*(s+3))";
    hint.textContent = "Usa la variable s. Incluye fracciones parciales automáticas y completación de cuadrados.";
    btnText.textContent = "Calcular transformada inversa";
  } else if (mode === "ode") {
    mainLabel.textContent = "ECUACIÓN DIFERENCIAL O SISTEMA (SEPARAR CON ;)";
    prefix.textContent = "EDO:";
    expressionInput.placeholder = "y'' + 4y' + 13y = 20exp(-t)cos(2t)";
    hint.textContent = "Soporta orden n, int(y), escalones/impulsos y sistemas acoplados (ej. x'=2x-y; y'=x+2y).";
    btnText.textContent = "Resolver ecuación por Laplace";
  } else {
    mainLabel.textContent = "PRIMERA FUNCIÓN f(t)";
    prefix.textContent = "f(t) =";
    expressionInput.placeholder = "exp(-t)";
    hint.textContent = "Calcula (f * g)(t) usando H(s) = F(s)·G(s) y transformada inversa.";
    btnText.textContent = "Calcular convolución";
  }

  renderKeypad();
  renderExamples();
  resetOutput();
  schedulePreview();
}

document.querySelectorAll(".mode-button").forEach(button => {
  button.addEventListener("click", () => setMode(button.dataset.mode));
});

function resetOutput() {
  emptyState.classList.remove("hidden");
  resultContent.classList.add("hidden");
  errorMessage.classList.add("hidden");
  document.getElementById("verifiedBadge").classList.add("hidden");
  document.getElementById("rocPill").classList.add("hidden");
  document.getElementById("secondaryEquation").classList.add("hidden");
  document.getElementById("resultStatus").textContent = "EN ESPERA";
  document.getElementById("resultStatus").classList.remove("ready");
  document.getElementById("stepsCount").textContent = "0 PASOS";
  stepsContainer.innerHTML = '<div class="steps-placeholder">Aquí aparecerá el procedimiento matemático detallado de tu ejercicio.</div>';
  document.getElementById("originalChart").innerHTML = '<div class="chart-placeholder">La gráfica aparecerá después del cálculo.</div>';
  document.getElementById("transformedChart").innerHTML = '<div class="chart-placeholder">La gráfica aparecerá después del cálculo.</div>';
  document.getElementById("poleZeroChart").innerHTML = '<div class="chart-placeholder">El mapa de polos, ceros y estabilidad aparecerá cuando la función en s sea racional.</div>';
  document.getElementById("pzSummary").classList.add("hidden");
  document.getElementById("timeInspector").classList.add("hidden");
  document.getElementById("freqInspector").classList.add("hidden");
  document.getElementById("pzDetailBar").classList.add("hidden");
  chartState.timeSeries = [];
  chartState.freqSeries = [];
  chartState.poleZero = null;
  chartState.timeInspectIdx = null;
  chartState.freqInspectIdx = null;
  const stab = document.getElementById("stabilityTag");
  stab.textContent = "SIN ANÁLISIS";
  stab.className = "stability-tag";
}

function showError(message) {
  emptyState.classList.add("hidden");
  resultContent.classList.add("hidden");
  document.getElementById("verifiedBadge").classList.add("hidden");
  errorMessage.textContent = message;
  errorMessage.classList.remove("hidden");
  document.getElementById("resultStatus").textContent = "ERROR";
  document.getElementById("resultStatus").classList.remove("ready");
}

function schedulePreview() {
  clearTimeout(previewTimer);
  previewTimer = setTimeout(updateLivePreview, 280);
}

async function updateLivePreview() {
  const previewBox = document.getElementById("previewBox");
  const previewMath = document.getElementById("previewMath");
  const expr = expressionInput.value.trim();

  if (!expr) {
    previewBox.classList.remove("invalid");
    previewMath.classList.remove("error-text");
    previewMath.textContent = "Escribe una expresión para previsualizarla...";
    return;
  }

  try {
    const resp = await fetch("/api/preview", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        mode: currentMode,
        expression: expr,
        expression2: expression2Input.value.trim(),
        initial_conditions: icInput.value.trim()
      })
    });
    const data = await resp.json();
    if (data.valid && data.latex) {
      previewBox.classList.remove("invalid");
      previewMath.classList.remove("error-text");
      previewMath.innerHTML = `\\(${data.latex}\\)`;
      if (window.MathJax && MathJax.typesetPromise) {
        MathJax.typesetPromise([previewMath]);
      }
    } else if (!data.valid) {
      previewBox.classList.add("invalid");
      previewMath.classList.add("error-text");
      previewMath.textContent = data.error || "Sintaxis incompleta";
    }
  } catch {
    // Silenciar errores de red durante vista previa
  }
}

[expressionInput, expression2Input, icInput].forEach(el => {
  el.addEventListener("input", schedulePreview);
});

async function calculate(saveToHistory = true) {
  const expression = expressionInput.value.trim();
  if (!expression) {
    showError("Primero escribe una expresión o ecuación matemática.");
    return;
  }
  if (currentMode === "convolution" && !expression2Input.value.trim()) {
    showError("Escribe la segunda función g(t) para calcular la convolución.");
    return;
  }

  calculateButton.disabled = true;
  const labelSpan = calculateButton.querySelector("span:first-child");
  const prevText = labelSpan.textContent;
  labelSpan.textContent = "Calculando...";
  errorMessage.classList.add("hidden");

  const payload = {
    mode: currentMode,
    expression,
    expression2: expression2Input.value.trim(),
    initial_conditions: icInput.value.trim(),
    t_min: parseFloat(document.getElementById("tMinInput").value) || 0,
    t_max: parseFloat(document.getElementById("tMaxInput").value) || 10,
    s_min: parseFloat(document.getElementById("sMinInput").value) || -4,
    s_max: parseFloat(document.getElementById("sMaxInput").value) || 10
  };

  try {
    const response = await fetch("/api/calculate", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Ocurrió un error al calcular.");

    displayResult(data);
    if (saveToHistory) {
      pushHistory({
        mode: currentMode,
        expression,
        expression2: payload.expression2,
        initial_conditions: payload.initial_conditions,
        timestamp: new Date().toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"})
      });
    }
  } catch (error) {
    showError(error.message || "No se pudo conectar con el servidor.");
  } finally {
    calculateButton.disabled = false;
    labelSpan.textContent = prevText;
  }
}

function displayResult(data) {
  emptyState.classList.add("hidden");
  errorMessage.classList.add("hidden");
  resultContent.classList.remove("hidden");

  document.getElementById("resultStatus").textContent = "RESUELTO";
  document.getElementById("resultStatus").classList.add("ready");
  document.getElementById("verifiedBadge").classList.toggle("hidden", !data.verified);

  document.getElementById("resultCaption").textContent = data.result_caption || "RESULTADO";
  const rocPill = document.getElementById("rocPill");
  if (data.roc_latex) {
    rocPill.innerHTML = `ROC: \\(${data.roc_latex}\\)`;
    rocPill.classList.remove("hidden");
  } else {
    rocPill.classList.add("hidden");
  }

  lastResultLatex = data.result_latex;
  lastResultSympy = data.result_sympy || "";

  const lhsPrefix = data.result_lhs ? `${data.result_lhs} = ` : "";
  document.getElementById("resultEquation").innerHTML = `\\[${lhsPrefix}${data.result_latex}\\]`;

  const secEq = document.getElementById("secondaryEquation");
  if (data.secondary_latex) {
    secEq.innerHTML = `Dominio s: \\(${data.secondary_latex}\\)`;
    secEq.classList.remove("hidden");
  } else {
    secEq.classList.add("hidden");
  }

  const rtBtn = document.getElementById("roundTripButton");
  if (currentMode === "direct" && lastResultSympy) {
    rtBtn.textContent = "Invertir resultado (ℒ⁻¹)";
    rtBtn.classList.remove("hidden");
  } else if (currentMode === "inverse" && lastResultSympy) {
    rtBtn.textContent = "Transformar resultado (ℒ)";
    rtBtn.classList.remove("hidden");
  } else {
    rtBtn.classList.add("hidden");
  }

  stepsContainer.innerHTML = "";
  data.steps.forEach((step, index) => {
    const card = document.createElement("article");
    card.className = "step-card";
    const number = document.createElement("div");
    number.className = "step-number";
    number.textContent = String(index + 1).padStart(2, "0");

    const body = document.createElement("div");
    body.className = "step-body";
    const heading = document.createElement("h3");
    heading.textContent = step.title;
    const math = document.createElement("div");
    math.className = "step-math";
    math.innerHTML = `\\[${step.math}\\]`;
    const detail = document.createElement("p");
    detail.innerHTML = step.detail;

    body.append(heading, math, detail);
    card.append(number, body);
    stepsContainer.appendChild(card);
  });
  document.getElementById("stepsCount").textContent = `${data.steps.length} PASOS`;

  if (window.MathJax && MathJax.typesetPromise) {
    MathJax.typesetPromise([resultContent, stepsContainer]);
  }

  // Graficar tiempo y frecuencia de forma interactiva
  chartState.timeSeries = data.curves.time || [];
  chartState.freqSeries = data.curves.freq || [];
  chartState.poleZero = data.pole_zero || null;
  chartState.timeInspectIdx = null;
  chartState.freqInspectIdx = null;

  document.getElementById("originalVariable").textContent = chartState.timeSeries.map(c => c.name).join(", ");
  document.getElementById("transformedVariable").textContent = chartState.freqSeries.map(c => c.name).join(", ");

  renderTimeChart();
  renderFreqChart();
  drawPoleZeroChart(chartState.poleZero);
}

const palette = ["#8299ff", "#54d6e8", "#59d6a2", "#fbbf24"];

function computeNumericDerivative(x, y) {
  const dy = new Array(x.length).fill(null);
  for (let i = 1; i < x.length - 1; i++) {
    if (y[i - 1] !== null && y[i] !== null && y[i + 1] !== null) {
      const dx = x[i + 1] - x[i - 1];
      if (dx !== 0) {
        const val = (y[i + 1] - y[i - 1]) / dx;
        if (Math.abs(val) < 1e4) dy[i] = val;
      }
    }
  }
  return dy;
}

function computeNumericIntegral(x, y) {
  const iy = new Array(x.length).fill(null);
  let acc = 0;
  let started = false;
  for (let i = 0; i < x.length; i++) {
    if (y[i] === null) {
      iy[i] = null;
      continue;
    }
    if (!started) {
      iy[i] = 0;
      started = true;
    } else if (y[i - 1] !== null) {
      acc += 0.5 * (y[i] + y[i - 1]) * (x[i] - x[i - 1]);
      iy[i] = acc;
    } else {
      iy[i] = acc;
    }
  }
  return iy;
}

function renderTimeChart() {
  const seriesList = chartState.timeSeries;
  const container = document.getElementById("originalChart");
  const inspector = document.getElementById("timeInspector");

  if (!seriesList.length || seriesList.every(s => s.data.symbolic)) {
    inspector.classList.add("hidden");
    container.innerHTML = '<div class="chart-placeholder">Gráfica no disponible con condiciones iniciales simbólicas. Especifica valores numéricos (ej. y(0)=1).</div>';
    return;
  }

  const traces = [];
  seriesList.forEach((item, idx) => {
    const color = palette[idx % palette.length];
    traces.push({
      x: item.data.x,
      y: item.data.y,
      type: "scatter",
      mode: "lines",
      name: item.name,
      connectgaps: false,
      line: {color, width: 2.8},
      hovertemplate: `t: %{x:.4f}<br>${item.name}: %{y:.4f}<extra></extra>`
    });

    if (item.data.impulses && item.data.impulses.length) {
      item.data.impulses.forEach(imp => {
        traces.push({
          x: [imp.t, imp.t],
          y: [0, imp.weight],
          type: "scatter",
          mode: "lines+markers",
          name: `δ(t-${imp.t.toFixed(2)}) peso=${imp.weight.toFixed(2)}`,
          line: {color: "#fbbf24", width: 3, dash: "dot"},
          marker: {size: [4, 11], symbol: ["circle", "triangle-up"], color: "#fbbf24"},
          hovertemplate: `Impulso en t=${imp.t.toFixed(3)}<br>Peso: ${imp.weight.toFixed(3)}<extra></extra>`
        });
      });
    }
  });

  // Superponer derivada e integral numérica de la curva principal
  const primary = seriesList[0];
  let derivY = null;
  if (primary && primary.data.x.length > 4) {
    derivY = computeNumericDerivative(primary.data.x, primary.data.y);
    if (chartState.showDeriv) {
      traces.push({
        x: primary.data.x,
        y: derivY,
        type: "scatter",
        mode: "lines",
        name: `d/dt ${primary.name}`,
        connectgaps: false,
        line: {color: "#f472b6", width: 2, dash: "dash"},
        hovertemplate: `t: %{x:.4f}<br>Derivada: %{y:.4f}<extra></extra>`
      });
    }
    if (chartState.showIntegral) {
      traces.push({
        x: primary.data.x,
        y: computeNumericIntegral(primary.data.x, primary.data.y),
        type: "scatter",
        mode: "lines",
        name: `∫ ${primary.name} dt`,
        connectgaps: false,
        line: {color: "#34d399", width: 2, dash: "dot"},
        hovertemplate: `t: %{x:.4f}<br>Integral: %{y:.4f}<extra></extra>`
      });
    }
  }

  // Marcador interactivo del punto inspeccionado
  if (primary && primary.data.x.length) {
    const scrubber = document.getElementById("timeScrubber");
    scrubber.max = primary.data.x.length - 1;
    if (chartState.timeInspectIdx === null || chartState.timeInspectIdx >= primary.data.x.length) {
      chartState.timeInspectIdx = Math.floor(primary.data.x.length * 0.25);
    }
    scrubber.value = chartState.timeInspectIdx;
    const idx = chartState.timeInspectIdx;
    const tx = primary.data.x[idx];
    const ty = primary.data.y[idx];
    const td = derivY ? derivY[idx] : null;
    updateReadout("timeReadout", "t", tx, primary.name, ty, td);
    inspector.classList.remove("hidden");

    if (ty !== null && ty !== undefined) {
      traces.push({
        x: [tx],
        y: [ty],
        type: "scatter",
        mode: "markers",
        name: "Inspector",
        showlegend: false,
        marker: {size: 10, color: "#fbbf24", line: {width: 2, color: "#fff"}},
        hoverinfo: "skip"
      });
    }
  } else {
    inspector.classList.add("hidden");
  }

  const layout = {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    margin: {l: 50, r: 16, t: 18, b: chartState.timeSlider ? 24 : 42},
    font: {family: "DM Sans", color: "#8796ad", size: 11},
    hovermode: "x unified",
    dragmode: "pan",
    xaxis: {
      title: "t",
      gridcolor: "rgba(148,163,184,.12)",
      zerolinecolor: "rgba(148,163,184,.35)",
      showspikes: true,
      spikemode: "across",
      spikethickness: 1,
      spikedash: "dot",
      spikecolor: "#54d6e8",
      rangeslider: {visible: chartState.timeSlider, bgcolor: "#0b1220", bordercolor: "rgba(148,163,184,.2)"}
    },
    yaxis: {
      gridcolor: "rgba(148,163,184,.12)",
      zerolinecolor: "rgba(148,163,184,.35)",
      automargin: true
    },
    showlegend: traces.filter(t => t.showlegend !== false).length > 1,
    legend: {orientation: "h", y: 1.13, font: {size: 10, color: "#cbd5e8"}}
  };

  chartState.lastTraces.originalChart = traces;
  chartState.lastLayouts.originalChart = layout;
  chartState.relayoutGuard.originalChart = true;
  Plotly.react("originalChart", traces, layout, {
    responsive: true,
    scrollZoom: true,
    displaylogo: false,
    modeBarButtonsToRemove: ["select2d", "lasso2d"]
  }).then(gd => {
    chartState.relayoutGuard.originalChart = false;
    attachInteractiveHooks(gd, "originalChart", "t");
  });
}

function renderFreqChart() {
  const seriesList = chartState.freqSeries;
  const container = document.getElementById("transformedChart");
  const inspector = document.getElementById("freqInspector");

  if (!seriesList.length || seriesList.every(s => s.data.symbolic)) {
    inspector.classList.add("hidden");
    container.innerHTML = '<div class="chart-placeholder">Gráfica no disponible con condiciones iniciales simbólicas.</div>';
    return;
  }

  const traces = [];
  seriesList.forEach((item, idx) => {
    const color = palette[idx % palette.length];
    const yValues = item.data.y.map(v => {
      if (v === null) return null;
      const val = (chartState.showMag || chartState.logY) ? Math.abs(v) : v;
      if (chartState.logY && val <= 1e-12) return null;
      return val;
    });
    const labelName = chartState.showMag ? `|${item.name}|` : item.name;
    traces.push({
      x: item.data.x,
      y: yValues,
      type: "scatter",
      mode: "lines",
      name: labelName,
      connectgaps: false,
      line: {color, width: 2.8},
      hovertemplate: `s: %{x:.4f}<br>${labelName}: %{y:.4f}<extra></extra>`
    });
  });

  // Inspector en frecuencia
  const primary = seriesList[0];
  if (primary && primary.data.x.length) {
    const scrubber = document.getElementById("freqScrubber");
    scrubber.max = primary.data.x.length - 1;
    if (chartState.freqInspectIdx === null || chartState.freqInspectIdx >= primary.data.x.length) {
      chartState.freqInspectIdx = Math.floor(primary.data.x.length * 0.6);
    }
    scrubber.value = chartState.freqInspectIdx;
    const idx = chartState.freqInspectIdx;
    const sx = primary.data.x[idx];
    const rawSy = primary.data.y[idx];
    const sy = rawSy === null ? null : ((chartState.showMag || chartState.logY) ? Math.abs(rawSy) : rawSy);
    updateReadout("freqReadout", "s", sx, chartState.showMag ? `|${primary.name}|` : primary.name, sy, null);
    inspector.classList.remove("hidden");

    if (sy !== null && !(chartState.logY && sy <= 1e-12)) {
      traces.push({
        x: [sx],
        y: [sy],
        type: "scatter",
        mode: "markers",
        name: "Inspector",
        showlegend: false,
        marker: {size: 10, color: "#54d6e8", line: {width: 2, color: "#fff"}},
        hoverinfo: "skip"
      });
    }
  } else {
    inspector.classList.add("hidden");
  }

  // Líneas verticales de asíntotas en polos reales dentro del rango visible
  const shapes = [];
  const annotations = [];
  if (chartState.showAsym && chartState.poleZero && chartState.poleZero.poles.length) {
    const xArr = primary ? primary.data.x : [];
    const xMin = xArr.length ? xArr[0] : -4;
    const xMax = xArr.length ? xArr[xArr.length - 1] : 10;
    chartState.poleZero.poles
      .filter(p => Math.abs(p.im) < 1e-5 && p.re >= xMin && p.re <= xMax)
      .forEach(p => {
        shapes.push({
          type: "line",
          xref: "x", yref: "paper",
          x0: p.re, x1: p.re, y0: 0, y1: 1,
          line: {color: "rgba(251, 113, 133, 0.55)", width: 1.5, dash: "dash"}
        });
        annotations.push({
          x: p.re, y: 0.96, xref: "x", yref: "paper",
          text: `polo s=${p.re}`,
          showarrow: false,
          font: {size: 9.5, color: "#fda4af"},
          bgcolor: "rgba(9,13,22,0.75)"
        });
      });
  }

  const layout = {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    margin: {l: 52, r: 16, t: 18, b: chartState.freqSlider ? 24 : 42},
    font: {family: "DM Sans", color: "#8796ad", size: 11},
    hovermode: "x unified",
    dragmode: "pan",
    xaxis: {
      title: "s",
      gridcolor: "rgba(148,163,184,.12)",
      zerolinecolor: "rgba(148,163,184,.35)",
      showspikes: true,
      spikemode: "across",
      spikethickness: 1,
      spikedash: "dot",
      spikecolor: "#8299ff",
      rangeslider: {visible: chartState.freqSlider, bgcolor: "#0b1220", bordercolor: "rgba(148,163,184,.2)"}
    },
    yaxis: {
      type: chartState.logY ? "log" : "linear",
      gridcolor: "rgba(148,163,184,.12)",
      zerolinecolor: "rgba(148,163,184,.35)",
      automargin: true
    },
    shapes,
    annotations,
    showlegend: traces.filter(t => t.showlegend !== false).length > 1,
    legend: {orientation: "h", y: 1.13, font: {size: 10, color: "#cbd5e8"}}
  };

  chartState.lastTraces.transformedChart = traces;
  chartState.lastLayouts.transformedChart = layout;
  chartState.relayoutGuard.transformedChart = true;
  Plotly.react("transformedChart", traces, layout, {
    responsive: true,
    scrollZoom: true,
    displaylogo: false,
    modeBarButtonsToRemove: ["select2d", "lasso2d"]
  }).then(gd => {
    chartState.relayoutGuard.transformedChart = false;
    attachInteractiveHooks(gd, "transformedChart", "s");
  });
}

function updateReadout(elId, varName, xVal, fnName, yVal, derivVal) {
  const el = document.getElementById(elId);
  const yText = (yVal === null || yVal === undefined) ? "indef." : yVal.toFixed(4);
  let text = `${varName} = ${xVal.toFixed(3)}  |  ${fnName} = ${yText}`;
  if (derivVal !== null && derivVal !== undefined) {
    text += `  |  d/dt = ${derivVal.toFixed(3)}`;
  }
  el.textContent = text;
}

function attachInteractiveHooks(gd, chartId, variable) {
  if (gd._laplaceHooked) return;
  gd._laplaceHooked = true;

  // Click en gráfica para fijar punto en el inspector
  gd.on("plotly_click", ev => {
    if (!ev.points || !ev.points.length) return;
    const pt = ev.points[0];
    const series = variable === "t" ? chartState.timeSeries[0] : chartState.freqSeries[0];
    if (!series || !series.data.x.length) return;
    let bestIdx = 0;
    let bestDist = Infinity;
    series.data.x.forEach((xv, i) => {
      const d = Math.abs(xv - pt.x);
      if (d < bestDist) { bestDist = d; bestIdx = i; }
    });
    if (variable === "t") {
      chartState.timeInspectIdx = bestIdx;
      renderTimeChart();
    } else {
      chartState.freqInspectIdx = bestIdx;
      renderFreqChart();
    }
  });

  // Zoom / Pan dinámico con remuestreo desde /api/sample
  gd.on("plotly_relayout", ev => {
    if (chartState.relayoutGuard[chartId]) return;
    let x0 = ev["xaxis.range[0]"];
    let x1 = ev["xaxis.range[1]"];
    if (Array.isArray(ev["xaxis.range"])) {
      [x0, x1] = ev["xaxis.range"];
    }
    if (typeof x0 !== "number" || typeof x1 !== "number" || x0 >= x1) return;

    clearTimeout(chartState.relayoutTimers[chartId]);
    chartState.relayoutTimers[chartId] = setTimeout(async () => {
      const sourceSeries = variable === "t" ? chartState.timeSeries : chartState.freqSeries;
      if (!sourceSeries.length || !sourceSeries.some(s => s.expr)) return;
      try {
        const resp = await fetch("/api/sample", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            variable,
            start: Math.max(-450, x0),
            stop: Math.min(450, x1),
            count: 320,
            curves: sourceSeries.map(s => ({name: s.name, expr: s.expr}))
          })
        });
        if (!resp.ok) return;
        const json = await resp.json();
        if (json.curves && json.curves.length) {
          if (variable === "t") {
            chartState.timeSeries = json.curves;
            chartState.timeInspectIdx = Math.floor(json.curves[0].data.x.length * 0.5);
            renderTimeChart();
          } else {
            chartState.freqSeries = json.curves;
            chartState.freqInspectIdx = Math.floor(json.curves[0].data.x.length * 0.5);
            renderFreqChart();
          }
        }
      } catch {
        // Ignorar errores transitorios en pan/zoom
      }
    }, 220);
  });
}

function drawPoleZeroChart(pz) {
  const container = document.getElementById("poleZeroChart");
  const summary = document.getElementById("pzSummary");
  const stabTag = document.getElementById("stabilityTag");
  const detailBar = document.getElementById("pzDetailBar");

  if (!pz || (!pz.poles.length && !pz.zeros.length)) {
    summary.classList.add("hidden");
    detailBar.classList.add("hidden");
    stabTag.textContent = pz ? "SIN POLOS FINITOS" : "NO RACIONAL";
    stabTag.className = "stability-tag";
    container.innerHTML = '<div class="chart-placeholder">El mapa de polos y ceros se genera para funciones racionales en el dominio s.</div>';
    return;
  }

  stabTag.textContent = pz.stability === "stable" ? "ESTABLE" : pz.stability === "marginal" ? "MARGINAL" : "INESTABLE";
  stabTag.className = `stability-tag ${pz.stability}`;

  summary.innerHTML = "";
  const desc = document.createElement("span");
  desc.textContent = pz.stability_label;
  summary.appendChild(desc);

  pz.poles.forEach(p => {
    const chip = document.createElement("span");
    chip.className = "pz-chip pole";
    const sign = p.im >= 0 ? "+" : "-";
    const mult = p.mult > 1 ? ` (×${p.mult})` : "";
    chip.textContent = `Polo: ${p.re} ${sign} ${Math.abs(p.im)}j${mult}`;
    summary.appendChild(chip);
  });
  pz.zeros.forEach(z => {
    const chip = document.createElement("span");
    chip.className = "pz-chip zero";
    const sign = z.im >= 0 ? "+" : "-";
    const mult = z.mult > 1 ? ` (×${z.mult})` : "";
    chip.textContent = `Cero: ${z.re} ${sign} ${Math.abs(z.im)}j${mult}`;
    summary.appendChild(chip);
  });
  summary.classList.remove("hidden");
  detailBar.classList.remove("hidden");
  detailBar.textContent = "Haz clic en cualquier polo (×) o cero (○) del plano s para inspeccionar ωₙ, amortiguamiento ζ y constante de tiempo τ.";

  const allRe = [...pz.poles.map(p => p.re), ...pz.zeros.map(z => z.re), 0];
  const allIm = [...pz.poles.map(p => p.im), ...pz.zeros.map(z => z.im), 0];
  const minRe = Math.min(...allRe) - 1.5;
  const maxRe = Math.max(...allRe) + 1.5;
  const maxAbsIm = Math.max(2, ...allIm.map(Math.abs)) + 1.2;

  const traces = [];
  if (pz.poles.length) {
    traces.push({
      x: pz.poles.map(p => p.re),
      y: pz.poles.map(p => p.im),
      customdata: pz.poles.map(p => ({kind: "Polo", ...p})),
      text: pz.poles.map(p => `Polo (mult. ${p.mult})`),
      type: "scatter",
      mode: "markers",
      name: "Polos (×)",
      marker: {symbol: "x", size: 14, color: "#fb7185", line: {width: 2, color: "#fb7185"}},
      hovertemplate: "%{text}<br>Re(s): %{x:.4f}<br>Im(s): %{y:.4f}j<extra></extra>"
    });
  }
  if (pz.zeros.length) {
    traces.push({
      x: pz.zeros.map(z => z.re),
      y: pz.zeros.map(z => z.im),
      customdata: pz.zeros.map(z => ({kind: "Cero", ...z})),
      text: pz.zeros.map(z => `Cero (mult. ${z.mult})`),
      type: "scatter",
      mode: "markers",
      name: "Ceros (○)",
      marker: {symbol: "circle-open", size: 14, color: "#54d6e8", line: {width: 2.5, color: "#54d6e8"}},
      hovertemplate: "%{text}<br>Re(s): %{x:.4f}<br>Im(s): %{y:.4f}j<extra></extra>"
    });
  }

  const shapes = [{
    type: "rect",
    xref: "x", yref: "paper",
    x0: minRe, x1: 0, y0: 0, y1: 1,
    fillcolor: "rgba(89, 214, 162, 0.055)",
    line: {width: 0},
    layer: "below"
  }];

  const annotations = [{
    x: minRe + 0.12, y: maxAbsIm * 0.88,
    text: "Semiplano Estable (Re(s) < 0)",
    showarrow: false,
    xanchor: "left",
    font: {size: 10, color: "rgba(89, 214, 162, 0.8)"}
  }];

  // Sombreado ROC: Re(s) > max Re(polos)
  if (chartState.showRocShade && pz.roc_re !== null) {
    shapes.push({
      type: "rect",
      xref: "x", yref: "paper",
      x0: pz.roc_re, x1: maxRe, y0: 0, y1: 1,
      fillcolor: "rgba(84, 214, 232, 0.06)",
      line: {color: "rgba(84, 214, 232, 0.35)", width: 1, dash: "dot"},
      layer: "below"
    });
    annotations.push({
      x: maxRe - 0.12, y: -maxAbsIm * 0.86,
      text: `ROC: Re(s) > ${pz.roc_re}`,
      showarrow: false,
      xanchor: "right",
      font: {size: 10, color: "rgba(84, 214, 232, 0.85)"}
    });
  }

  // Malla ζ / ωₙ
  if (chartState.showDampingGrid) {
    const maxR = Math.max(Math.abs(minRe), maxAbsIm);
    const stepR = Math.max(1, Math.round(maxR / 3));
    for (let r = stepR; r <= maxR * 1.1; r += stepR) {
      shapes.push({
        type: "circle",
        xref: "x", yref: "y",
        x0: -r, y0: -r, x1: r, y1: r,
        line: {color: "rgba(148, 163, 184, 0.14)", width: 1, dash: "dot"},
        layer: "below"
      });
    }
    [0.2, 0.5, 0.707].forEach(zeta => {
      const slope = Math.sqrt(1 - zeta * zeta) / zeta;
      const xEnd = minRe;
      const yEnd = Math.abs(xEnd) * slope;
      shapes.push(
        {type: "line", x0: 0, y0: 0, x1: xEnd, y1: yEnd, line: {color: "rgba(130, 153, 255, 0.18)", width: 1, dash: "dot"}, layer: "below"},
        {type: "line", x0: 0, y0: 0, x1: xEnd, y1: -yEnd, line: {color: "rgba(130, 153, 255, 0.18)", width: 1, dash: "dot"}, layer: "below"}
      );
    });
  }

  const layout = {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    margin: {l: 52, r: 20, t: 20, b: 44},
    font: {family: "DM Sans", color: "#8796ad", size: 11},
    dragmode: "pan",
    xaxis: {
      title: "Eje Real Re(s) — σ",
      range: [minRe, maxRe],
      gridcolor: "rgba(148,163,184,.12)",
      zerolinecolor: "rgba(251,191,36,.45)",
      zerolinewidth: 1.5
    },
    yaxis: {
      title: "Eje Imaginario Im(s) — jω",
      range: [-maxAbsIm, maxAbsIm],
      scaleanchor: "x",
      scaleratio: 1,
      gridcolor: "rgba(148,163,184,.12)",
      zerolinecolor: "rgba(148,163,184,.3)"
    },
    shapes,
    annotations,
    legend: {orientation: "h", y: 1.12, font: {size: 11, color: "#dbe6ff"}}
  };

  chartState.lastTraces.poleZeroChart = traces;
  chartState.lastLayouts.poleZeroChart = layout;

  Plotly.react("poleZeroChart", traces, layout, {
    responsive: true,
    scrollZoom: true,
    displaylogo: false,
    modeBarButtonsToRemove: ["select2d", "lasso2d"]
  }).then(gd => {
    if (!gd._pzHooked) {
      gd._pzHooked = true;
      gd.on("plotly_click", ev => {
        if (!ev.points || !ev.points.length) return;
        const info = ev.points[0].customdata;
        if (!info) return;
        const wn = Math.hypot(info.re, info.im);
        const zeta = wn > 1e-9 ? (-info.re / wn) : 0;
        const tauVal = info.re < -1e-7 ? (-1 / info.re).toFixed(4) + " s" : "∞ (no decae)";
        const sign = info.im >= 0 ? "+" : "-";
        let regime = "Neutro / Oscilatorio";
        if (info.re > 1e-7) regime = "Inestable (crecimiento exponencial)";
        else if (Math.abs(info.re) <= 1e-7 && Math.abs(info.im) > 1e-7) regime = "Oscilación sostenida (ζ = 0)";
        else if (zeta >= 0.999) regime = "Sobreamortiguado / Real";
        else if (zeta > 0) regime = "Subamortiguado (oscilatorio decaimiento)";

        detailBar.innerHTML =
          `<strong>${info.kind} (mult. ${info.mult}):</strong> <code>s = ${info.re} ${sign} ${Math.abs(info.im)}j</code> &nbsp;|&nbsp; ` +
          `<strong>ωₙ:</strong> <code>${wn.toFixed(4)} rad/s</code> &nbsp;|&nbsp; ` +
          `<strong>ζ:</strong> <code>${zeta.toFixed(4)}</code> &nbsp;|&nbsp; ` +
          `<strong>τ:</strong> <code>${tauVal}</code> &nbsp;|&nbsp; <em>${regime}</em>`;
      });
    }
  });
}

// Historial en localStorage
const HISTORY_KEY = "laplace_calc_history_v2";
function getHistory() {
  try { return JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]"); } catch { return []; }
}
function saveHistory(items) {
  localStorage.setItem(HISTORY_KEY, JSON.stringify(items));
  document.getElementById("historyCount").textContent = items.length;
}
function pushHistory(entry) {
  const items = getHistory().filter(
    it => !(it.mode === entry.mode && it.expression === entry.expression && it.initial_conditions === entry.initial_conditions)
  );
  items.unshift(entry);
  saveHistory(items.slice(0, 25));
}
function renderHistoryModal() {
  const list = document.getElementById("historyList");
  const items = getHistory();
  list.innerHTML = "";
  if (!items.length) {
    list.innerHTML = '<div class="steps-placeholder">Aún no hay cálculos guardados en el historial.</div>';
    return;
  }
  const modeNames = {direct: "Directa", inverse: "Inversa", ode: "EDO / Sist.", convolution: "Convolución"};
  items.forEach(item => {
    const row = document.createElement("div");
    row.className = "history-item";
    const info = document.createElement("div");
    const extra = item.mode === "ode" && item.initial_conditions ? `  [${item.initial_conditions}]` :
                  item.mode === "convolution" && item.expression2 ? `  ∗  ${item.expression2}` : "";
    info.innerHTML = `<div class="history-mode">${modeNames[item.mode] || item.mode}</div>
                      <div class="history-expr">${item.expression}${extra}</div>`;
    const time = document.createElement("div");
    time.className = "history-time";
    time.textContent = item.timestamp;
    row.append(info, time);
    row.addEventListener("click", () => {
      closeModal("historyModal");
      setMode(item.mode);
      expressionInput.value = item.expression;
      expression2Input.value = item.expression2 || "";
      icInput.value = item.initial_conditions || "";
      schedulePreview();
      calculate(false);
    });
    list.appendChild(row);
  });
}

function renderReferenceTable() {
  const tbody = document.querySelector("#referenceTable tbody");
  tbody.innerHTML = "";
  referenceRows.forEach(([ft, Fs, note, ex1, ex2, mode]) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td><code>${ft}</code></td><td><code>${Fs}</code></td><td>${note}</td><td><button type="button" class="action-button">Cargar</button></td>`;
    tr.querySelector("button").addEventListener("click", () => {
      closeModal("tableModal");
      setMode(mode);
      expressionInput.value = ex1;
      if (mode === "convolution") expression2Input.value = ex2;
      schedulePreview();
    });
    tbody.appendChild(tr);
  });
}

function openModal(id) { document.getElementById(id).classList.remove("hidden"); }
function closeModal(id) { document.getElementById(id).classList.add("hidden"); }

document.getElementById("openTableBtn").addEventListener("click", () => openModal("tableModal"));
document.getElementById("openHistoryBtn").addEventListener("click", () => {
  renderHistoryModal();
  openModal("historyModal");
});
document.querySelectorAll(".modal-close").forEach(btn => {
  btn.addEventListener("click", () => closeModal(btn.dataset.close));
});
document.querySelectorAll(".modal-backdrop").forEach(backdrop => {
  backdrop.addEventListener("click", e => {
    if (e.target === backdrop) backdrop.classList.add("hidden");
  });
});
document.getElementById("clearHistoryBtn").addEventListener("click", () => {
  saveHistory([]);
  renderHistoryModal();
});

calculateButton.addEventListener("click", () => calculate(true));
document.getElementById("updateRangeBtn").addEventListener("click", () => {
  if (expressionInput.value.trim()) calculate(false);
});
[expressionInput, expression2Input, icInput].forEach(el => {
  el.addEventListener("keydown", e => {
    if (e.key === "Enter") calculate(true);
  });
});
document.getElementById("clearButton").addEventListener("click", () => {
  expressionInput.value = "";
  expression2Input.value = "";
  icInput.value = "";
  resetOutput();
  schedulePreview();
});

document.getElementById("copyButton").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(lastResultLatex);
    document.getElementById("copyButton").textContent = "¡LaTeX copiado!";
    setTimeout(() => document.getElementById("copyButton").textContent = "Copiar LaTeX", 1400);
  } catch {}
});
document.getElementById("copyTextButton").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(lastResultSympy);
    document.getElementById("copyTextButton").textContent = "¡Copiado!";
    setTimeout(() => document.getElementById("copyTextButton").textContent = "Copiar expresión", 1400);
  } catch {}
});
document.getElementById("roundTripButton").addEventListener("click", () => {
  if (!lastResultSympy) return;
  const targetMode = currentMode === "direct" ? "inverse" : "direct";
  const exprToLoad = lastResultSympy;
  setMode(targetMode);
  expressionInput.value = exprToLoad;
  schedulePreview();
  calculate(true);
});
document.getElementById("printButton").addEventListener("click", () => window.print());

// Controles interactivos de gráficas
document.querySelectorAll(".preset-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.getElementById("tMinInput").value = btn.dataset.tmin;
    document.getElementById("tMaxInput").value = btn.dataset.tmax;
    document.getElementById("sMinInput").value = btn.dataset.smin;
    document.getElementById("sMaxInput").value = btn.dataset.smax;
    if (expressionInput.value.trim()) calculate(false);
  });
});

document.getElementById("timeScrubber").addEventListener("input", e => {
  chartState.timeInspectIdx = parseInt(e.target.value, 10);
  renderTimeChart();
});
document.getElementById("freqScrubber").addEventListener("input", e => {
  chartState.freqInspectIdx = parseInt(e.target.value, 10);
  renderFreqChart();
});

function bindToggle(btnId, stateKey, rerenderFn) {
  document.getElementById(btnId).addEventListener("click", e => {
    chartState[stateKey] = !chartState[stateKey];
    e.currentTarget.classList.toggle("active", chartState[stateKey]);
    rerenderFn();
  });
}
bindToggle("toggleDerivBtn", "showDeriv", renderTimeChart);
bindToggle("toggleIntegralBtn", "showIntegral", renderTimeChart);
bindToggle("toggleTimeSliderBtn", "timeSlider", renderTimeChart);
bindToggle("toggleMagBtn", "showMag", renderFreqChart);
bindToggle("toggleLogYBtn", "logY", renderFreqChart);
bindToggle("toggleAsymBtn", "showAsym", renderFreqChart);
bindToggle("toggleFreqSliderBtn", "freqSlider", renderFreqChart);
bindToggle("toggleDampingGridBtn", "showDampingGrid", () => drawPoleZeroChart(chartState.poleZero));
bindToggle("toggleRocShadeBtn", "showRocShade", () => drawPoleZeroChart(chartState.poleZero));

document.getElementById("resetTimeZoomBtn").addEventListener("click", () => {
  if (expressionInput.value.trim()) calculate(false);
});
document.getElementById("resetFreqZoomBtn").addEventListener("click", () => {
  if (expressionInput.value.trim()) calculate(false);
});

function openExpandedChart(chartId, title) {
  const traces = chartState.lastTraces[chartId];
  const layout = chartState.lastLayouts[chartId];
  if (!traces || !traces.length) return;
  document.getElementById("chartModalTitle").textContent = title;
  openModal("chartModal");
  const clonedLayout = JSON.parse(JSON.stringify(layout));
  clonedLayout.autosize = true;
  setTimeout(() => {
    Plotly.newPlot("expandedChartArea", traces, clonedLayout, {
      responsive: true,
      scrollZoom: true,
      displaylogo: false
    });
  }, 40);
}
document.getElementById("expandTimeBtn").addEventListener("click", () => openExpandedChart("originalChart", "Dominio del tiempo — Vista ampliada"));
document.getElementById("expandFreqBtn").addEventListener("click", () => openExpandedChart("transformedChart", "Dominio de la frecuencia — Vista ampliada"));
document.getElementById("expandPzBtn").addEventListener("click", () => openExpandedChart("poleZeroChart", "Plano Complejo s (Polos y Ceros) — Vista ampliada"));

function downloadChartPng(chartId, filename) {
  if (!chartState.lastTraces[chartId] || !chartState.lastTraces[chartId].length) return;
  Plotly.downloadImage(chartId, {format: "png", width: 1200, height: 700, filename});
}
document.getElementById("downloadTimeBtn").addEventListener("click", () => downloadChartPng("originalChart", "laplace-tiempo"));
document.getElementById("downloadFreqBtn").addEventListener("click", () => downloadChartPng("transformedChart", "laplace-frecuencia"));
document.getElementById("downloadPzBtn").addEventListener("click", () => downloadChartPng("poleZeroChart", "laplace-polos-ceros"));

// Inicializar
document.getElementById("historyCount").textContent = getHistory().length;
renderKeypad();
renderExamples();
renderReferenceTable();
