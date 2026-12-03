/**
 * Gráficos do design system (SVG, sem dependências).
 * Colunas finas com topo arredondado, grade fina e sólida, 2px de respiro entre as partes
 * de uma pilha, e um tooltip ao passar o mouse (ou focar com o teclado).
 */
const NS = "http://www.w3.org/2000/svg";
const GAP = 2; // respiro na cor da superfície entre partes empilhadas
const RADIUS = 4; // canto do topo da coluna; a base fica reta

let patternSeq = 0;

function svg(tag, attrs = {}, text) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== "" && v != null) el.setAttribute(k, v);
  if (text != null) el.textContent = text;
  return el;
}

function html(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}

/** Topo "redondo" de uma escala: 4 divisões em números limpos. */
function niceMax(value) {
  if (value <= 0) return 1;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  const step = [1, 2, 2.5, 5, 10].find((s) => s * magnitude >= value / 4) * magnitude;
  return Math.ceil(value / step) * step;
}

/** Retângulo com só os cantos de cima arredondados (a base encosta reta na linha do zero). */
function topRounded(x, y, w, h, r) {
  const k = Math.max(0, Math.min(r, w / 2, h));
  return `M${x},${y + h}V${y + k}Q${x},${y} ${x + k},${y}H${x + w - k}Q${x + w},${y} ${x + w},${y + k}V${y + h}Z`;
}

/** Linhas de grade finas e sólidas + rótulos do eixo Y; a linha do zero um tom mais forte. */
function grid(root, { ticks, y, left, right, width, format, zero = 0 }) {
  for (const value of ticks) {
    const isZero = Math.abs(value - zero) < 1e-9;
    root.append(
      svg("line", {
        x1: left,
        x2: width - right,
        y1: y(value),
        y2: y(value),
        stroke: isZero ? "var(--border-strong)" : "var(--border)",
        "stroke-width": 1,
        "vector-effect": "non-scaling-stroke", // 1px na tela, qualquer que seja a largura do gráfico
      }),
      svg("text", { x: left - 10, y: y(value) + 4, "text-anchor": "end", class: "chart-axis" }, format(value)),
    );
  }
}

/** Hachura diagonal na cor da série: é assim que "previsto" aparece. */
function hatch(defs, color) {
  const id = `chart-hatch-${++patternSeq}`;
  const p = svg("pattern", {
    id,
    width: 6,
    height: 6,
    patternUnits: "userSpaceOnUse",
    patternTransform: "rotate(45)",
  });
  p.append(
    svg("rect", { width: 6, height: 6, fill: color, "fill-opacity": 0.18 }),
    svg("line", { x1: 0, y1: 0, x2: 0, y2: 6, stroke: color, "stroke-width": 2.4, "stroke-opacity": 0.75 }),
  );
  defs.append(p);
  return `url(#${id})`;
}

// ---- tooltip -------------------------------------------------------------------------------

/**
 * Tooltip montado a partir do `title` em texto que as telas já passam:
 * 1ª linha = cabeçalho; as demais "Nome: valor" viram linhas com o valor em destaque.
 */
function tooltipContent(tip, title, keys = []) {
  tip.replaceChildren();
  const [head, ...rows] = String(title ?? "").split("\n");
  const headMatch = head.match(/^(.*?):\s+(.+)$/);
  if (headMatch && rows.length) {
    tip.append(html("div", "chart-tip-head", headMatch[1]), html("div", "chart-tip-total", headMatch[2]));
  } else {
    tip.append(html("div", "chart-tip-head", head));
  }
  rows.forEach((row, i) => {
    const line = html("div", "chart-tip-row");
    // "Nome: valor" ou "Nome R$ 10,00" / "Nome 12h"
    const m = row.match(/^(.*?):\s+(.+)$/) ?? row.match(/^(.*?)\s+([−+-]?(?:R\$|\d).*)$/);
    const key = keys[i];
    if (key) {
      const sw = html("span", "chart-tip-key");
      sw.style.background = key;
      line.append(sw);
    }
    if (m) line.append(html("span", "chart-tip-name", m[1]), html("strong", "chart-tip-value", m[2]));
    else line.append(html("span", "chart-tip-name", row));
    tip.append(line);
  });
}

function withTooltip(root) {
  const wrap = html("div", "chart-wrap");
  const tip = html("div", "chart-tip");
  tip.setAttribute("role", "tooltip");
  tip.hidden = true;
  wrap.append(root, tip);

  /** Mostra perto de (vx, vy), em coordenadas do viewBox, sem sair da área do gráfico. */
  function show(vx, vy, title, keys) {
    tooltipContent(tip, title, keys);
    tip.hidden = false;
    const box = root.getBoundingClientRect();
    const vb = root.viewBox.baseVal;
    const scale = box.width / vb.width;
    const px = vx * scale;
    const py = vy * (box.height / vb.height);
    const w = tip.offsetWidth;
    const h = tip.offsetHeight;
    let left = px + 14;
    if (left + w > box.width) left = px - w - 14;
    tip.style.left = `${Math.max(0, left)}px`;
    tip.style.top = `${Math.max(0, Math.min(py - h / 2, box.height - h))}px`;
  }
  function hide() {
    tip.hidden = true;
  }
  return { wrap, show, hide };
}

// ---- colunas -------------------------------------------------------------------------------

/** Desenha as partes de uma pilha a partir da base; só a de cima tem o topo arredondado. */
function drawStack(group, defs, { segments, x, width, y }) {
  const ordered = [...segments.filter((s) => !s.projected), ...segments.filter((s) => s.projected)].filter(
    (s) => s.value > 0,
  );
  let base = 0;
  ordered.forEach((s, k) => {
    const color = s.color ?? `var(--cat-${s.id})`;
    const top = y(base + s.value);
    const bottom = y(base) - (k ? GAP : 0);
    const h = Math.max(1, bottom - top);
    const fill = s.projected ? hatch(defs, color) : color;
    const last = k === ordered.length - 1;
    group.append(
      last
        ? svg("path", { d: topRounded(x, top, width, h, RADIUS), fill, class: "chart-mark" })
        : svg("rect", { x, y: top, width, height: h, fill, class: "chart-mark" }),
    );
    base += s.value;
  });
}

/**
 * Colunas empilhadas; o previsto aparece hachurado.
 * columns: [{ label, title, current?, valueLabel?, valueColor?, segments: [{ id?, color?, value, projected? }] }]
 *   ou, para comparar lado a lado no mesmo mês: { label, bars: [{ segments }, { segments }], ... }
 *   cor do segmento: `color` ou var(--cat-<id>).
 * title: texto do tooltip ("Cabeçalho: total" na 1ª linha, "Nome: valor" nas seguintes).
 * format: rótulos do eixo (e do topo, se a coluna não trouxer valueLabel).
 * limit: { value, label } desenha uma linha de referência.
 */
export function columnsChart({ columns, format, limit, width = 760, height = 280, labelSize = 11.5 }) {
  const left = 52,
    right = limit ? 64 : 12,
    top = 24,
    bottom = 32;
  const plot = height - top - bottom;
  const stacks = (c) => (c.bars ? c.bars.map((b) => b.segments) : [c.segments]);
  const totals = columns.map((c) => Math.max(0, ...stacks(c).map((segs) => segs.reduce((sum, s) => sum + s.value, 0))));
  const peak = Math.max(...totals, limit?.value ?? 0, 0);
  const max = niceMax(peak * (limit ? 1.08 : 1));
  const slot = (width - left - right) / Math.max(columns.length, 1);
  const barWidth = Math.min(26, slot * 0.5);
  const y = (v) => top + plot - (v / max) * plot;
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, class: "chart", role: "img" });
  const defs = svg("defs");
  root.append(defs);
  const { wrap, show, hide } = withTooltip(root);

  grid(root, {
    ticks: peak > 0 ? [0, 1, 2, 3, 4].map((i) => (max / 4) * i) : [0],
    y,
    left,
    right,
    width,
    format,
  });

  const groups = [];
  columns.forEach((column, i) => {
    const cx = left + slot * i + slot / 2;
    const group = svg("g", { class: "chart-col" });
    const hover = svg("rect", {
      x: left + slot * i + 2,
      y: top - 18,
      width: slot - 4,
      height: plot + 18,
      rx: 6,
      class: "chart-hover",
    });
    group.append(hover);

    const bars = stacks(column);
    const pairWidth = bars.length > 1 ? Math.min(14, (slot * 0.6) / bars.length) : barWidth;
    bars.forEach((segments, k) => {
      const x =
        bars.length > 1
          ? cx - (pairWidth * bars.length + GAP * (bars.length - 1)) / 2 + k * (pairWidth + GAP)
          : cx - barWidth / 2;
      drawStack(group, defs, { segments, x, width: pairWidth, y });
    });

    if (totals[i] > 0 && column.valueLabel !== "") {
      group.append(
        svg(
          "text",
          { x: cx, y: y(totals[i]) - 7, "text-anchor": "middle", class: "chart-value", fill: column.valueColor ?? "" },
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
          class: column.current ? "chart-label chart-label-current" : "chart-label",
        },
        column.label,
      ),
    );

    // alvo de mouse/teclado = a faixa inteira do mês, não só a coluna pintada
    const hit = svg("rect", {
      x: left + slot * i,
      y: top - 18,
      width: slot,
      height: plot + 18 + bottom,
      fill: "transparent",
      tabindex: 0,
      "aria-label": String(column.title ?? column.label).replaceAll("\n", ", "),
      class: "chart-hit",
    });
    const keys = segmentKeys(column);
    const enter = () => {
      root.classList.add("is-hovering");
      group.classList.add("is-active");
      show(cx + slot / 2 - 6, y(totals[i]) || top + plot / 2, column.title ?? column.label, keys);
    };
    const leave = () => {
      root.classList.remove("is-hovering");
      group.classList.remove("is-active");
      hide();
    };
    hit.addEventListener("pointerenter", enter);
    hit.addEventListener("focus", enter);
    hit.addEventListener("pointerleave", leave);
    hit.addEventListener("blur", leave);
    groups.push([group, hit]);
  });

  if (limit) {
    root.append(
      svg("line", {
        x1: left,
        x2: width - right,
        y1: y(limit.value),
        y2: y(limit.value),
        stroke: "var(--danger)",
        "stroke-width": 1.5,
        "stroke-dasharray": "6 4",
      }),
      svg(
        "text",
        { x: width - right + 8, y: y(limit.value) + 4, class: "chart-axis", fill: "var(--danger)" },
        limit.label,
      ),
    );
  }
  for (const [group] of groups) root.append(group);
  for (const [, hit] of groups) root.append(hit);
  return wrap;
}

/**
 * Cor de cada linha do tooltip, quando dá para casar com segurança:
 * uma cor por linha só se a coluna tiver exatamente uma parte com valor por linha listada.
 */
function segmentKeys(column) {
  const lines = String(column.title ?? "").split("\n").length - 1;
  const colors = (column.bars ? column.bars.map((b) => b.segments) : [column.segments])
    .flat()
    .filter((s) => s.value > 0 && !s.projected)
    .map((s) => s.color ?? `var(--cat-${s.id})`);
  return colors.length === lines ? colors : [];
}

/** Nome antigo, mantido para as telas que já o usam. */
export const monthColumns = columnsChart;

// ---- linhas --------------------------------------------------------------------------------

/**
 * Linhas: uma por série, sobre os mesmos rótulos do eixo X.
 * labels: ["Nov", ...]; series: [{ label, color, values: [número | null] }]; format: rótulos do eixo Y.
 * Valor null deixa um buraco na linha (mês sem dado). Aceita negativos.
 * Ao passar o mouse, uma linha vertical acha o ponto mais próximo e o tooltip lista todas as séries.
 */
export function lineChart({ labels, series, format, width = 760, height = 280, titles }) {
  const left = 56,
    right = 16,
    top = 18,
    bottom = 32;
  const plot = height - top - bottom;
  const all = series.flatMap((s) => s.values).filter((v) => v != null);
  const hi = niceMax(Math.max(...all, 0) || 1);
  const lo = Math.min(...all, 0) < 0 ? -niceMax(-Math.min(...all)) : 0;
  const span = hi - lo || 1;
  const slot = (width - left - right) / Math.max(labels.length, 1);
  const x = (i) => left + slot * i + slot / 2;
  const y = (v) => top + plot - ((v - lo) / span) * plot;
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, class: "chart", role: "img" });
  const { wrap, show, hide } = withTooltip(root);

  grid(root, {
    ticks: [0, 1, 2, 3, 4].map((i) => lo + (span / 4) * i),
    y,
    left,
    right,
    width,
    format,
  });
  const every = Math.ceil(labels.length / 14);
  labels.forEach((label, i) => {
    if (i % every) return;
    root.append(svg("text", { x: x(i), y: height - 10, "text-anchor": "middle", class: "chart-label" }, label));
  });

  const cross = svg("line", { y1: top, y2: top + plot, class: "chart-cross", visibility: "hidden" });
  root.append(cross);
  const showDots = labels.length <= 40;
  const focusDots = [];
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
        "stroke-width": 2,
        "stroke-linejoin": "round",
        "stroke-linecap": "round",
      }),
    );
    if (showDots) {
      s.values.forEach((v, i) => {
        if (v == null) return;
        root.append(svg("circle", { cx: x(i), cy: y(v), r: 3, fill: s.color, class: "chart-dot" }));
      });
    }
    const focus = svg("circle", { r: 4.5, fill: s.color, class: "chart-dot chart-dot-focus", visibility: "hidden" });
    focusDots.push([s, focus]);
  }
  for (const [, dot] of focusDots) root.append(dot);

  const overlay = svg("rect", {
    x: left,
    y: top,
    width: width - left - right,
    height: plot,
    fill: "transparent",
    tabindex: 0,
    class: "chart-hit",
    "aria-label": "Passe o mouse ou use as setas para ver os valores",
  });
  let current = -1;
  const pointAt = (i) => {
    current = Math.max(0, Math.min(labels.length - 1, i));
    const cx = x(current);
    cross.setAttribute("x1", cx);
    cross.setAttribute("x2", cx);
    cross.setAttribute("visibility", "visible");
    let anchor = top + plot / 2;
    for (const [s, dot] of focusDots) {
      const v = s.values[current];
      dot.setAttribute("visibility", v == null ? "hidden" : "visible");
      if (v != null) {
        dot.setAttribute("cx", cx);
        dot.setAttribute("cy", y(v));
        anchor = Math.min(anchor, y(v));
      }
    }
    const rows = series.map((s) => `${s.label}: ${s.values[current] == null ? "-" : format(s.values[current], true)}`);
    show(
      cx,
      anchor,
      [titles?.[current] ?? labels[current], ...rows].join("\n"),
      series.map((s) => s.color),
    );
  };
  const clear = () => {
    current = -1;
    cross.setAttribute("visibility", "hidden");
    for (const [, dot] of focusDots) dot.setAttribute("visibility", "hidden");
    hide();
  };
  overlay.addEventListener("pointermove", (ev) => {
    const box = root.getBoundingClientRect();
    const vx = ((ev.clientX - box.left) / box.width) * width;
    pointAt(Math.round((vx - left - slot / 2) / slot));
  });
  overlay.addEventListener("pointerleave", clear);
  overlay.addEventListener("blur", clear);
  overlay.addEventListener("focus", () => pointAt(current < 0 ? labels.length - 1 : current));
  overlay.addEventListener("keydown", (ev) => {
    if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
    ev.preventDefault();
    pointAt(current + (ev.key === "ArrowLeft" ? -1 : 1));
  });
  root.append(overlay);
  return wrap;
}
