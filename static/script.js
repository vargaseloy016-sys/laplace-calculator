let currentMode = "direct";
let lastResultLatex = "";

const expressionInput = document.getElementById("expression");
const calculateButton = document.getElementById("calculateButton");
const emptyState = document.getElementById("emptyState");
const resultContent = document.getElementById("resultContent");
const errorMessage = document.getElementById("errorMessage");
const stepsContainer = document.getElementById("stepsContainer");

const examples = {
  direct: [
    ["Polinomio", "3*t**2 + 2*t + 5"],
    ["Seno", "sin(2*t)"],
    ["Exponencial", "exp(-3*t)"]
  ],
  inverse: [
    ["Potencia", "6/s**3"],
    ["Racional", "2/(s+3)"],
    ["Seno", "2/(s**2+4)"]
  ]
};

function renderExamples() {
  const list = document.getElementById("exampleList");
  list.innerHTML = "";
  examples[currentMode].forEach(([label, value]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "example-chip";
    button.textContent = label;
    button.addEventListener("click", () => expressionInput.value = value);
    list.appendChild(button);
  });
}

function setMode(mode) {
  currentMode = mode;
  document.querySelectorAll(".mode-button").forEach(button => {
    button.classList.toggle("active", button.dataset.mode === mode);
  });
  document.getElementById("expressionPrefix").textContent = mode === "direct" ? "f(t) =" : "F(s) =";
  document.getElementById("inputHint").textContent = mode === "direct"
    ? "Escribe la función usando la variable t."
    : "Escribe la expresión usando la variable s.";
  expressionInput.placeholder = mode === "direct" ? "3*t**2 + 2*t + 5" : "6/s**3";
  renderExamples();
  resetOutput();
}

document.querySelectorAll(".mode-button").forEach(button => {
  button.addEventListener("click", () => setMode(button.dataset.mode));
});

function resetOutput() {
  emptyState.classList.remove("hidden");
  resultContent.classList.add("hidden");
  errorMessage.classList.add("hidden");
  document.getElementById("resultStatus").textContent = "EN ESPERA";
  document.getElementById("resultStatus").classList.remove("ready");
  document.getElementById("stepsCount").textContent = "0 PASOS";
  stepsContainer.innerHTML = '<div class="steps-placeholder">Aquí aparecerá el procedimiento matemático de tu ejercicio.</div>';
  document.getElementById("originalChart").innerHTML = '<div class="chart-placeholder">La gráfica aparecerá después del cálculo.</div>';
  document.getElementById("transformedChart").innerHTML = '<div class="chart-placeholder">La gráfica aparecerá después del cálculo.</div>';
}

function showError(message) {
  emptyState.classList.add("hidden");
  resultContent.classList.add("hidden");
  errorMessage.textContent = message;
  errorMessage.classList.remove("hidden");
  document.getElementById("resultStatus").textContent = "ERROR";
  document.getElementById("resultStatus").classList.remove("ready");
}

async function calculate() {
  const expression = expressionInput.value.trim();
  if (!expression) {
    showError("Primero escribe una expresión matemática.");
    return;
  }

  calculateButton.disabled = true;
  calculateButton.querySelector("span:first-child").textContent = "Calculando...";
  errorMessage.classList.add("hidden");

  try {
    const response = await fetch("/api/calculate", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({mode: currentMode, expression})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Ocurrió un error al calcular.");

    displayResult(data);
  } catch (error) {
    showError(error.message || "No se pudo conectar con el servidor.");
  } finally {
    calculateButton.disabled = false;
    calculateButton.querySelector("span:first-child").textContent = "Calcular transformación";
  }
}

function displayResult(data) {
  emptyState.classList.add("hidden");
  errorMessage.classList.add("hidden");
  resultContent.classList.remove("hidden");
  document.getElementById("resultStatus").textContent = "RESUELTO";
  document.getElementById("resultStatus").classList.add("ready");

  const isDirect = currentMode === "direct";
  document.getElementById("resultCaption").textContent = isDirect
    ? "TRANSFORMADA DE LAPLACE"
    : "TRANSFORMADA INVERSA DE LAPLACE";

  const resultVariable = isDirect ? "F(s)" : "f(t)";
  lastResultLatex = data.result_latex;
  document.getElementById("resultEquation").innerHTML =
    `\\[${resultVariable} = ${data.result_latex}\\]`;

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
    detail.textContent = step.detail;

    body.append(heading, math, detail);
    card.append(number, body);
    stepsContainer.appendChild(card);
  });
  document.getElementById("stepsCount").textContent = `${data.steps.length} PASOS`;

  document.getElementById("originalGraphTitle").textContent = isDirect ? "Función original" : "Expresión en s";
  document.getElementById("transformedGraphTitle").textContent = isDirect ? "Función transformada" : "Función inversa";
  document.getElementById("originalVariable").textContent = data.labels.original;
  document.getElementById("transformedVariable").textContent = data.labels.transformed;

  if (window.MathJax && MathJax.typesetPromise) {
    MathJax.typesetPromise([resultContent, stepsContainer]);
  }
  drawChart("originalChart", data.curves.original, data.labels.original, isDirect ? "t" : "s");
  drawChart("transformedChart", data.curves.transformed, data.labels.transformed, isDirect ? "s" : "t");
}

function drawChart(elementId, curve, label, xLabel) {
  const trace = {
    x: curve.x, y: curve.y, type: "scatter", mode: "lines",
    name: label, connectgaps: false,
    line: {color: "#8299ff", width: 3},
    hovertemplate: `${xLabel}: %{x:.3f}<br>${label}: %{y:.4f}<extra></extra>`
  };
  const layout = {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    margin: {l: 48, r: 15, t: 15, b: 42},
    font: {family: "DM Sans", color: "#8796ad", size: 10},
    xaxis: {title: xLabel, gridcolor: "rgba(148,163,184,.12)", zerolinecolor: "rgba(148,163,184,.25)"},
    yaxis: {title: label, gridcolor: "rgba(148,163,184,.12)", zerolinecolor: "rgba(148,163,184,.25)", automargin: true},
    showlegend: false
  };
  Plotly.newPlot(elementId, [trace], layout, {
    responsive: true, displaylogo: false,
    modeBarButtonsToRemove: ["select2d", "lasso2d"]
  });
}

calculateButton.addEventListener("click", calculate);
expressionInput.addEventListener("keydown", event => {
  if (event.key === "Enter") calculate();
});
document.getElementById("clearButton").addEventListener("click", () => {
  expressionInput.value = "";
  resetOutput();
});
document.getElementById("copyButton").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(lastResultLatex);
    document.getElementById("copyButton").textContent = "¡Copiado!";
    setTimeout(() => document.getElementById("copyButton").textContent = "Copiar resultado", 1400);
  } catch {
    document.getElementById("copyButton").textContent = "No se pudo copiar";
  }
});

renderExamples();
