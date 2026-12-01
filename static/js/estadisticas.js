// Gráficos del panel de estadísticas (Chart.js 4).
// Colores: los tres primeros de la paleta categórica validada (azul, naranja, aqua) y un gris neutro.
// Cada entidad conserva su color en todos los gráficos: perdidos = azul, encontrados = naranja.
(() => {
  const nodo = document.getElementById("datos-graficos");
  if (!nodo || !window.Chart) return;
  const d = JSON.parse(nodo.textContent);

  const COLOR = { perdidos: "#2a78d6", encontrados: "#eb6834", devueltos: "#1baf7a", total: "#8a94a3" };
  const TINTA = "#4b5563";
  const REJILLA = "#eef0f3";

  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.font.size = 12;
  Chart.defaults.color = TINTA;
  Chart.defaults.plugins.legend.position = "top";
  Chart.defaults.plugins.legend.align = "start";
  Chart.defaults.plugins.legend.labels.boxWidth = 10;
  Chart.defaults.plugins.legend.labels.boxHeight = 10;
  Chart.defaults.plugins.legend.labels.useBorderRadius = true;
  Chart.defaults.plugins.legend.labels.borderRadius = 2;
  Chart.defaults.plugins.tooltip.backgroundColor = "#111827";
  Chart.defaults.plugins.tooltip.padding = 8;
  Chart.defaults.plugins.tooltip.boxPadding = 4;
  Chart.defaults.maintainAspectRatio = false;

  const ejeValores = { beginAtZero: true, ticks: { precision: 0 }, grid: { color: REJILLA }, border: { display: false } };
  const ejeCategorias = { grid: { display: false }, border: { color: "#d1d5db" } };

  // Barras finas con extremos redondeados y una separación del color de la superficie.
  const barra = (etiqueta, datos, color, extra = {}) => ({
    label: etiqueta, data: datos, backgroundColor: color, borderColor: "#fff", borderWidth: 1,
    borderRadius: 4, borderSkipped: "start", maxBarThickness: 18, ...extra,
  });

  // 1. Publicaciones en el tiempo: dos líneas en un solo eje.
  const linea = (etiqueta, datos, color) => ({
    label: etiqueta, data: datos, borderColor: color, backgroundColor: color, borderWidth: 2,
    pointRadius: 0, pointHoverRadius: 5, pointHitRadius: 12, tension: 0,
  });
  new Chart(document.getElementById("g-tiempo"), {
    type: "line",
    data: {
      labels: d.tiempo.etiquetas,
      datasets: [linea("Perdidos", d.tiempo.perdidos, COLOR.perdidos),
                 linea("Encontrados", d.tiempo.encontrados, COLOR.encontrados)],
    },
    options: {
      interaction: { mode: "index", intersect: false },
      scales: { y: ejeValores, x: { ...ejeCategorias, ticks: { maxRotation: 0, autoSkipPadding: 16 } } },
    },
  });

  // 2. Por facultad: barras horizontales apiladas.
  new Chart(document.getElementById("g-facultad"), {
    type: "bar",
    data: {
      labels: d.facultad.etiquetas,
      datasets: [barra("Perdidos", d.facultad.perdidos, COLOR.perdidos),
                 barra("Encontrados", d.facultad.encontrados, COLOR.encontrados, { borderSkipped: false })],
    },
    options: {
      indexAxis: "y",
      interaction: { mode: "index", intersect: false },
      plugins: { tooltip: { callbacks: { title: (items) => d.facultad.nombres[items[0].dataIndex] } } },
      scales: { x: { ...ejeValores, stacked: true }, y: { ...ejeCategorias, stacked: true } },
    },
  });

  // 3. Por categoría: publicaciones y devueltos, lado a lado (misma unidad, un solo eje).
  new Chart(document.getElementById("g-categoria"), {
    type: "bar",
    data: {
      labels: d.categoria.etiquetas,
      datasets: [barra("Publicaciones", d.categoria.total, COLOR.total),
                 barra("Devueltos", d.categoria.devueltos, COLOR.devueltos)],
    },
    options: {
      indexAxis: "y",
      interaction: { mode: "index", intersect: false },
      plugins: { tooltip: { callbacks: { footer: (items) => `Tasa de devolución: ${d.categoria.tasas[items[0].dataIndex]} %` } } },
      scales: { x: ejeValores, y: ejeCategorias },
    },
  });
})();
