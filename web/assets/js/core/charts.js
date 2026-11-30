/** Gráfico de colunas empilhadas do design system (SVG, sem dependências). */
const NS = "http://www.w3.org/2000/svg";

function svg(tag, attrs = {}, text) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== "" && v != null) el.setAttribute(k, v);
  if (text != null) el.textContent = text;
  return el;
}

function niceMax(value) {
  if (value <= 0) return 1;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  const step = [1, 2, 2.5, 5, 10].find((s) => s * magnitude >= value / 4) * magnitude;
  return Math.ceil(value / step) * step;
}

/**
 * Colunas empilhadas; o previsto fica claro e tracejado.
 * columns: [{ label, title, current?, valueLabel?, valueColor?, segments: [{ id?, color?, value, projected? }] }]
 *   ou, para comparar lado a lado no mesmo mês: { label, bars: [{ segments }, { segments }], ... }
 *   cor do segmento: `color` ou var(--cat-<id>).
 * format: rótulos do eixo (e do topo, se a coluna não trouxer valueLabel).
 * limit: { value, label } desenha uma linha de referência.
 */
export function columnsChart({ columns, format, limit, width = 760, height = 290, labelSize = 11.5 }) {
  const left = 52,
    right = limit ? 64 : 8,
    top = 22,
    bottom = 30;
  const plot = height - top - bottom;
  // coluna simples: segments; coluna em par (ex.: entrada x saída): bars = [{ segments }, { segments }]
  const stacks = (c) => (c.bars ? c.bars.map((b) => b.segments) : [c.segments]);
  const totals = columns.map((c) => Math.max(...stacks(c).map((segs) => segs.reduce((sum, s) => sum + s.value, 0))));
  const max = niceMax(Math.max(...totals, limit?.value ?? 0, 1) * (limit ? 1.08 : 1));
  const slot = (width - left - right) / Math.max(columns.length, 1);
  const barWidth = Math.min(columns.length <= 6 ? 64 : 38, slot * 0.62);
  const y = (v) => top + plot - (v / max) * plot;
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, class: "chart", role: "img" });

  for (let i = 0; i <= 4; i++) {
    const value = (max / 4) * i;
    root.append(
      svg("line", {
        x1: left,
        x2: width - right,
        y1: y(value),
        y2: y(value),
        stroke: "var(--border)",
        "stroke-dasharray": i ? "2 4" : "",
      }),
      svg(
        "text",
        { x: left - 8, y: y(value) + 4, "text-anchor": "end", "font-size": 11, fill: "var(--muted)" },
        format(value),
      ),
    );
  }

  columns.forEach((column, i) => {
    const cx = left + slot * i + slot / 2;
    const x = cx - barWidth / 2;
    const group = svg("g");
    if (column.current) {
      group.append(
        svg("rect", {
          x: left + slot * i + 2,
          y: top - 14,
          width: slot - 4,
          height: plot + 14 + bottom - 4,
          rx: 8,
          fill: "var(--surface-2)",
        }),
      );
    }
    const bars = stacks(column);
    const width = bars.length > 1 ? Math.min(20, (slot * 0.7) / bars.length) : barWidth;
    bars.forEach((segments, k) => {
      const bx = bars.length > 1 ? cx - (width * bars.length) / 2 + k * width + (k ? 1 : -1) : x;
      let base = 0;
      const ordered = [...segments.filter((s) => !s.projected), ...segments.filter((s) => s.projected)];
      for (const s of ordered) {
        if (s.value <= 0) continue;
        const color = s.color ?? `var(--cat-${s.id})`;
        const attrs = {
          x: bx,
          y: y(base + s.value),
          width,
          height: Math.max(1, y(base) - y(base + s.value)),
          fill: color,
          rx: 3,
        };
        if (s.projected)
          Object.assign(attrs, { "fill-opacity": 0.28, stroke: color, "stroke-dasharray": "3 2", "stroke-width": 1.2 });
        group.append(svg("rect", attrs));
        base += s.value;
      }
    });
    if (totals[i] > 0 && column.valueLabel !== "") {
      group.append(
        svg(
          "text",
          {
            x: cx,
            y: y(totals[i]) - 6,
            "text-anchor": "middle",
            "font-size": 11,
            "font-weight": 700,
            fill: column.valueColor ?? "var(--text)",
          },
          column.valueLabel ?? format(totals[i]),
        ),
      );
    }
    group.append(
      svg(
        "text",
        {
          x: cx,
          y: height - 10,
          "text-anchor": "middle",
          "font-size": labelSize,
          "font-weight": column.current ? 700 : 400,
          fill: column.current ? "var(--text)" : "var(--muted)",
        },
        column.label,
      ),
      svg("title", {}, column.title ?? column.label),
    );
    root.append(group);
  });

  if (limit) {
    root.append(
      svg("line", {
        x1: left,
        x2: width - right,
        y1: y(limit.value),
        y2: y(limit.value),
        stroke: "var(--danger)",
        "stroke-dasharray": "5 4",
      }),
      svg("text", { x: width - right + 6, y: y(limit.value) + 4, "font-size": 11, fill: "var(--danger)" }, limit.label),
    );
  }
  return root;
}

/** Nome antigo, mantido para as telas que já o usam. */
export const monthColumns = columnsChart;

/**
 * Linhas: uma por série, sobre os mesmos rótulos do eixo X.
 * labels: ["Nov", ...]; series: [{ label, color, values: [número | null] }]; format: rótulos do eixo Y.
 * Valor null deixa um buraco na linha (mês sem dado). Aceita negativos.
 */
export function lineChart({ labels, series, format, width = 760, height = 290, titles }) {
  const left = 56,
    right = 12,
    top = 18,
    bottom = 30;
  const plot = height - top - bottom;
  const all = series.flatMap((s) => s.values).filter((v) => v != null);
  const hi = niceMax(Math.max(...all, 0) || 1);
  const lo = Math.min(...all, 0) < 0 ? -niceMax(-Math.min(...all)) : 0;
  const span = hi - lo || 1;
  const slot = (width - left - right) / Math.max(labels.length, 1);
  const x = (i) => left + slot * i + slot / 2;
  const y = (v) => top + plot - ((v - lo) / span) * plot;
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, class: "chart", role: "img" });

  for (let i = 0; i <= 4; i++) {
    const value = lo + (span / 4) * i;
    root.append(
      svg("line", {
        x1: left,
        x2: width - right,
        y1: y(value),
        y2: y(value),
        stroke: "var(--border)",
        "stroke-dasharray": Math.abs(value) < 1e-9 ? "" : "2 4",
      }),
      svg(
        "text",
        { x: left - 8, y: y(value) + 4, "text-anchor": "end", "font-size": 11, fill: "var(--muted)" },
        format(value),
      ),
    );
  }
  const every = Math.ceil(labels.length / 14);
  labels.forEach((label, i) => {
    if (i % every) return;
    root.append(
      svg("text", { x: x(i), y: height - 10, "text-anchor": "middle", "font-size": 11.5, fill: "var(--muted)" }, label),
    );
  });
  for (const s of series) {
    let d = "";
    s.values.forEach((v, i) => {
      if (v == null) return;
      d += `${d && s.values[i - 1] != null ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
    });
    root.append(
      svg("path", {
        d,
        fill: "none",
        stroke: s.color,
        "stroke-width": 2.2,
        "stroke-linejoin": "round",
        "stroke-linecap": "round",
      }),
    );
    s.values.forEach((v, i) => {
      if (v == null) return;
      const dot = svg("circle", { cx: x(i), cy: y(v), r: labels.length > 40 ? 1.8 : 3.2, fill: s.color });
      dot.append(svg("title", {}, `${titles?.[i] ?? labels[i]} · ${s.label}: ${format(v, true)}`));
      root.append(dot);
    });
  }
  return root;
}
