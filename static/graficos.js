// Gráficos de barras da visão semanal e mensal.
const css = getComputedStyle(document.documentElement);
const cor = (nome) => css.getPropertyValue(`--${nome}`).trim();
const numero = new Intl.NumberFormat("pt-BR");
const nomesFaixas = { ouro: "Ouro", azul: "Azul", verde: "Verde", amarelo: "Amarelo" };

const linhaMeta = {
  id: "linhaMeta",
  afterDatasetsDraw(grafico, _args, opcoes) {
    const { ctx, chartArea: area, scales } = grafico;
    const y = scales.y.getPixelForValue(opcoes.valor);
    ctx.save();
    ctx.strokeStyle = cor("texto-fraco");
    ctx.lineWidth = 1.5;
    ctx.setLineDash([6, 4]);
    ctx.beginPath();
    ctx.moveTo(area.left, y);
    ctx.lineTo(area.right, y);
    ctx.stroke();
    ctx.fillStyle = cor("texto");
    ctx.font = "12px system-ui, sans-serif";
    ctx.textBaseline = "middle";
    ctx.fillText("Meta", area.right + 6, y - 7);
    ctx.fillText(numero.format(opcoes.valor), area.right + 6, y + 7);
    ctx.restore();
  },
};

for (const g of JSON.parse(document.getElementById("dados").textContent)) {
  new Chart(document.getElementById(`g-${g.chave}`), {
    type: "bar",
    plugins: [linhaMeta],
    data: {
      labels: g.rotulos,
      datasets: [{
        data: g.valores,
        backgroundColor: g.faixas.map((f) => (f ? cor(f) : "transparent")),
        borderRadius: 4,
        maxBarThickness: 24,
      }],
    },
    options: {
      maintainAspectRatio: false,
      animation: false,
      locale: "pt-BR",
      layout: { padding: { right: 52 } },
      interaction: { mode: "index", intersect: false },
      scales: {
        x: { grid: { display: false }, ticks: { color: cor("texto-fraco") } },
        y: {
          beginAtZero: true,
          suggestedMax: g.meta * 1.2,
          border: { display: false },
          grid: { color: cor("linha") },
          ticks: { color: cor("texto-fraco"), maxTicksLimit: 6 },
        },
      },
      plugins: {
        legend: { display: false },
        linhaMeta: { valor: g.meta },
        tooltip: {
          displayColors: false,
          callbacks: {
            title: ([item]) => g.datas[item.dataIndex],
            label: (item) => [
              `${numero.format(item.raw)} ${g.unidade} (${nomesFaixas[g.faixas[item.dataIndex]]})`,
              `Meta: ${numero.format(g.meta)} ${g.unidade}`,
            ],
          },
        },
      },
    },
  });
}
