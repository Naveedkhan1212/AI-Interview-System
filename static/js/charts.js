// Draws every <canvas data-chart="ID"> using the JSON found in <script id="ID">.
// Supported types: "bar" (default), "line" and "radar". Optional "max" fixes the top of the score scale.
function themeColors() {
  var css = getComputedStyle(document.documentElement);
  var get = function (name, fallback) { return (css.getPropertyValue(name) || "").trim() || fallback; };
  var primary = get("--ui-primary", "#4f46e5");
  return { text: get("--ui-muted", "#566178"), grid: get("--ui-border", "#e1e4ee"), primary: primary };
}
function hexToRgba(hex, alpha) {
  var h = hex.replace("#", "");
  if (h.length === 3) { h = h.split("").map(function (c) { return c + c; }).join(""); }
  return "rgba(" + parseInt(h.slice(0, 2), 16) + "," + parseInt(h.slice(2, 4), 16) + "," + parseInt(h.slice(4, 6), 16) + "," + alpha + ")";
}
var drawnCharts = [];
function paint(chart, type) {
  var c = themeColors();
  var ds = chart.data.datasets[0];
  ds.borderColor = c.primary;
  ds.pointBackgroundColor = c.primary;
  ds.backgroundColor = hexToRgba(c.primary, type === "radar" ? 0.25 : 0.7);
  var scales = chart.options.scales;
  Object.keys(scales).forEach(function (key) {
    var axis = scales[key];
    axis.ticks = Object.assign(axis.ticks || {}, { color: c.text, backdropColor: "transparent" });
    axis.grid = Object.assign(axis.grid || {}, { color: c.grid });
    if (key === "r") {
      axis.angleLines = { color: c.grid };
      axis.pointLabels = { color: c.text };
    }
  });
  chart.update("none");
}
document.addEventListener("themechange", function () { drawnCharts.forEach(function (d) { paint(d.chart, d.type); }); });

document.querySelectorAll("canvas[data-chart]").forEach(function (canvas) {
  var cfg = JSON.parse(document.getElementById(canvas.dataset.chart).textContent);
  var type = cfg.type || "bar";
  var options = { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } };
  if (type === "radar") {
    options.scales = { r: { min: 0, max: cfg.max || 10, ticks: { stepSize: 2, precision: 0 } } };
  } else {
    options.scales = { y: { beginAtZero: true, max: cfg.max, ticks: { precision: 0 } } };
  }
  var chart = new Chart(canvas, {
    type: type,
    data: {
      labels: cfg.labels,
      datasets: [{
        label: cfg.label,
        data: cfg.values,
        backgroundColor: type === "radar" ? "rgba(37, 99, 235, 0.25)" : "rgba(37, 99, 235, 0.65)",
        borderColor: "#2563eb",
        borderWidth: 2,
        borderRadius: type === "bar" ? 6 : 0,
        tension: 0.3,
        fill: type === "radar",
        pointRadius: type === "bar" ? 0 : 4
      }]
    },
    options: options
  });
  drawnCharts.push({ chart: chart, type: type });
  paint(chart, type);
});
