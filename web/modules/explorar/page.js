/**
 * Visão geral · Monte sua visão: escolha a fonte (ponto, holerites, cartão, conta...), agrupe, filtre,
 * meça e salve. Todo cálculo é feito no backend (/api/explorar); aqui só se monta a pergunta e se desenha.
 * Links diretos: #/explorar/<id da visão>
 */
import { del } from "/assets/js/core/api.js";
import { columnsChart, lineChart } from "/assets/js/core/charts.js";
import { clear, h } from "/assets/js/core/dom.js";
import { compact, competence, dateBr, dayMonth, hm, money, percent } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  chip,
  dataTable,
  empty,
  fine,
  page,
  pageHead,
  panel,
  segmented,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/explorar";
const DRAFT_KEY = "explorar.rascunho";
const WEEKDAYS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
const COLORS = Array.from({ length: 12 }, (_, i) => `var(--exp-${i + 1})`);
const BUCKETS = {
  date: [
    ["day", "Dia"],
    ["week", "Semana"],
    ["month", "Mês"],
    ["quarter", "Trimestre"],
    ["year", "Ano"],
    ["weekday", "Dia da semana"],
  ],
  month: [
    ["month", "Mês"],
    ["quarter", "Trimestre"],
    ["year", "Ano"],
  ],
};
const AGGS = [
  ["sum", "Soma"],
  ["avg", "Média"],
  ["min", "Mínimo"],
  ["max", "Máximo"],
  ["count", "Quantidade de linhas"],
  ["count_distinct", "Valores distintos"],
  ["ratio", "Razão (A ÷ B)"],
  ["share", "% do total"],
];
const OPS = {
  text: [
    ["in", "é um de"],
    ["not_in", "não é"],
    ["contains", "contém"],
  ],
  bool: [["in", "é"]],
  date: [
    ["last_days", "últimos N dias"],
    ["year", "no ano"],
    ["gte", "a partir de"],
    ["lte", "até"],
  ],
  month: [
    ["last_days", "últimos N dias"],
    ["year", "no ano"],
    ["gte", "a partir de"],
    ["lte", "até"],
  ],
  num: [
    ["gte", "maior ou igual a"],
    ["lte", "menor ou igual a"],
  ],
};
const KIND_OPS = (f) => (f.numeric ? OPS.num : (OPS[f.kind] ?? OPS.text));

// ---- formatação por tipo ------------------------------------------------------------

function formatValue(kind, v) {
  if (v == null) return "—";
  if (kind === "money") return money(v);
  if (kind === "money_per_hour") return `${money(v)}/h`;
  if (kind === "hours") return hm(v * 60);
  if (kind === "percent") return percent(v, 1);
  return v.toLocaleString("pt-BR", { maximumFractionDigits: 2 });
}

function axisFormat(kind) {
  if (kind === "money" || kind === "money_per_hour") return (v) => compact(v);
  if (kind === "hours") return (v) => `${Math.round(v)}h`;
  if (kind === "percent") return (v) => `${Math.round(v)}%`;
  return (v) => compact(v);
}

function keyLabel(key, dim) {
  if (key === "") return "(em branco)";
  if (key === "__outros__") return "Outros";
  if (!dim) return key;
  const b = dim.bucket;
  if (b === "day") return dateBr(key);
  if (b === "week") return `sem. ${dayMonth(key)}`;
  if (b === "month") return competence(key);
  if (b === "quarter") return `${key.slice(5)}/${key.slice(0, 4)}`;
  if (b === "weekday") return WEEKDAYS[Number(key)];
  return key;
}

function shortLabel(key, dim) {
  if (dim?.bucket === "month" && key.length === 7) return `${competence(key).slice(0, 3)}/${key.slice(2, 4)}`;
  if (dim?.bucket === "day") return dayMonth(key);
  const full = keyLabel(key, dim);
  return full.length > 14 ? `${full.slice(0, 13)}…` : full;
}

// ---- estado -------------------------------------------------------------------------

const blankQuery = () => ({
  measures: [{ agg: "count" }],
  group: null,
  split: null,
  filters: [],
  sort: "key",
  limit: null,
});
const copy = (v) => JSON.parse(JSON.stringify(v));

function readDraft() {
  try {
    return JSON.parse(localStorage.getItem(DRAFT_KEY) ?? "null");
  } catch {
    return null;
  }
}

function writeDraft(view) {
  try {
    localStorage.setItem(DRAFT_KEY, JSON.stringify(view));
  } catch {
    /* navegação privada: tudo bem, só não lembra */
  }
}

export async function mount(root, { get, post, path = [] }) {
  const [sources, views] = await Promise.all([get(`${API}/fontes`), get(`${API}/visoes`)]);
  const meta = new Map(); // fonte -> campos
  const ui = {
    sources,
    views,
    view: null, // { id?, name, dataset, chart, query, suggested? }
    dirty: false,
    result: null,
    error: null,
    rows: null,
    messages: [],
    busy: false,
  };
  const all = () => [...ui.views.saved, ...ui.views.suggestions];
  const wanted = all().find((v) => v.id === path[0]);
  ui.view = copy(wanted ?? readDraft() ?? ui.views.saved[0] ?? ui.views.suggestions[0]);
  if (!sources.some((s) => s.id === ui.view.dataset)) ui.view = copy(ui.views.suggestions[0]);

  const container = h("div");
  root.append(container);
  let timer = null;
  let ticket = 0;

  async function fields(id) {
    if (!meta.has(id)) meta.set(id, await get(`${API}/fontes/${id}`));
    return meta.get(id);
  }

  async function run() {
    const my = ++ticket;
    ui.busy = true;
    drawResult();
    try {
      await fields(ui.view.dataset);
      const result = await post(`${API}/consulta`, { dataset: ui.view.dataset, query: ui.view.query });
      if (my !== ticket) return;
      Object.assign(ui, { result, error: null });
      if (ui.rows)
        ui.rows = await post(`${API}/linhas`, { dataset: ui.view.dataset, filters: ui.view.query.filters, limit: 300 });
    } catch (error) {
      if (my !== ticket) return;
      Object.assign(ui, { result: null, error: error.message });
    }
    ui.busy = false;
    drawResult(); // só o resultado: os campos ficam como estão (lista aberta, foco, texto digitado)
  }

  const act = {
    /** Mudou algo na pergunta: redesenha já e consulta logo em seguida. */
    change(mutate) {
      mutate(ui.view);
      ui.dirty = true;
      ui.messages = [];
      writeDraft(ui.view);
      clearTimeout(timer);
      timer = setTimeout(run, 120);
      drawTop();
      drawBuilder();
    },
    async open(view) {
      ui.view = copy(view);
      Object.assign(ui, { dirty: false, rows: null, messages: [] });
      writeDraft(ui.view);
      history.replaceState(null, "", `#/explorar/${view.id}`);
      await fields(ui.view.dataset);
      draw();
      await run();
    },
    async source(id) {
      await fields(id);
      act.change((v) => {
        v.dataset = id;
        v.query = blankQuery();
        v.id = null;
        v.name = "";
        v.suggested = false;
      });
    },
    async save(asNew) {
      const name = (ui.view.name ?? "").trim() || prompt("Nome da visão:", "");
      if (!name) return;
      try {
        const body = { ...ui.view, name, id: asNew || ui.view.suggested ? null : ui.view.id };
        const saved = await post(`${API}/visoes`, body);
        ui.views = await get(`${API}/visoes`);
        ui.view = copy(saved);
        ui.dirty = false;
        ui.messages = [alert(`Visão "${saved.name}" salva. Ela aparece em "Suas visões".`, "ok")];
        history.replaceState(null, "", `#/explorar/${saved.id}`);
        writeDraft(ui.view);
      } catch (error) {
        ui.messages = [alert(error.message, "error")];
      }
      draw();
    },
    async remove() {
      if (!ui.view.id || ui.view.suggested || !confirm(`Apagar a visão "${ui.view.name}"?`)) return;
      try {
        await del(`${API}/visoes/${encodeURIComponent(ui.view.id)}`);
        ui.views = await get(`${API}/visoes`);
        ui.messages = [alert("Visão apagada.", "ok")];
        ui.view.id = null;
        ui.view.suggested = false;
      } catch (error) {
        ui.messages = [alert(error.message, "error")];
      }
      draw();
    },
    async toggleRows() {
      ui.rows = ui.rows
        ? null
        : await post(`${API}/linhas`, { dataset: ui.view.dataset, filters: ui.view.query.filters, limit: 300 });
      drawResult();
    },
    csv() {
      const text = toCsv(ui.result, ui.view);
      const link = h("a", {
        href: URL.createObjectURL(new Blob([`﻿${text}`], { type: "text/csv;charset=utf-8" })),
        download: `${ui.view.name || "visao"}.csv`,
      });
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    },
  };

  // A página tem partes fixas, redesenhadas só quando o que elas mostram muda. Em especial:
  // os campos do montador NUNCA são trocados quando o resultado chega. Trocar um campo com a lista
  // de opções aberta deixa a lista "fantasma": o cursor some em cima dela e a tela parece congelada.
  const parts = { top: h("div", { class: "stack" }), builder: h("div"), result: h("div", { class: "stack" }) };
  container.append(
    page(
      pageHead({
        eyebrow: "Visão geral",
        title: "Monte sua visão",
        sub: "Escolha a fonte, como agrupar e o que medir. Salve a visão para abrir de novo com os dados atualizados.",
      }),
      parts.top,
      parts.builder,
      parts.result,
    ),
  );

  function drawTop() {
    const info = meta.get(ui.view.dataset);
    clear(parts.top).append(
      viewList(ui, act),
      alerts(...ui.messages, ...(info?.warnings ?? []).map((w) => alert(w, "warn"))),
    );
  }

  /** Redesenha o montador (só depois de uma ação sua) e devolve o foco ao mesmo campo. */
  function drawBuilder() {
    const controls = () => [...parts.builder.querySelectorAll("select, input, button")];
    const focused = controls().indexOf(document.activeElement);
    clear(parts.builder).append(builder(ui, meta.get(ui.view.dataset), act));
    if (focused >= 0) controls()[focused]?.focus({ preventScroll: true });
  }

  function drawResult() {
    const info = meta.get(ui.view.dataset);
    clear(parts.result).append(
      resultPanel(ui, info, act),
      ui.rows ? rowsPanel(ui.rows) : null,
      info?.notes?.length
        ? panel({ title: "Como ler esta fonte" }, h("ul", { class: "fine" }, ...info.notes.map((n) => h("li", {}, n))))
        : null,
    );
  }

  function draw() {
    drawTop();
    drawBuilder();
    drawResult();
  }

  try {
    await fields(ui.view.dataset);
  } catch (error) {
    ui.messages = [alert(error.message, "error")];
  }
  draw();
  await run();
  return { dispose: () => clearTimeout(timer) };
}

// ---- lista de visões ----------------------------------------------------------------

function viewList(ui, act) {
  const item = (v) =>
    button(v.name, () => act.open(v), { small: true, variant: v.id === ui.view.id ? "primary" : undefined });
  return h(
    "div",
    { class: "stack" },
    ui.views.saved.length
      ? h("div", { class: "view-list" }, h("span", { class: "nav-label" }, "Suas visões"), ...ui.views.saved.map(item))
      : null,
    h("div", { class: "view-list" }, h("span", { class: "nav-label" }, "Prontas"), ...ui.views.suggestions.map(item)),
  );
}

// ---- montador -----------------------------------------------------------------------

function select(options, current, onChange, { placeholder, multiple = false, size } = {}) {
  const el = h(
    "select",
    {
      multiple,
      size,
      onchange: (e) => onChange(multiple ? [...e.target.selectedOptions].map((o) => o.value) : e.target.value),
    },
    placeholder != null ? h("option", { value: "" }, placeholder) : null,
    ...options.map((o) =>
      o.group
        ? h(
            "optgroup",
            { label: o.group },
            ...o.items.map(([value, label]) =>
              h("option", { value, selected: multiple ? current?.includes(value) : value === current }, label),
            ),
          )
        : h("option", { value: o[0], selected: multiple ? current?.includes(o[0]) : o[0] === current }, o[1]),
    ),
  );
  return el;
}

const field = (label, input, cls = "") => h("label", { class: `field ${cls}` }, label, input);

// ---- regras do montador (funções puras) -----------------------------------------------

/** Ao trocar o tipo de métrica, escolhe campos que façam sentido para o novo tipo. */
function retargetMeasure(measure, agg, { dims, nums, fieldsById }) {
  const next = { ...measure, agg };
  if (agg === "count") {
    delete next.field;
  } else if (agg !== "count_distinct" && !fieldsById[next.field]?.numeric) {
    next.field = nums[0]?.[0];
  } else if (!next.field) {
    next.field = (agg === "count_distinct" ? dims : nums)[0]?.[0];
  }
  if (agg === "ratio" && !next.field2) {
    next.field2 = nums.find(([id]) => id !== next.field)?.[0] ?? nums[0]?.[0];
  }
  return next;
}

/** Valor inicial de um filtro ao escolher a operação. */
function initialFilterValue(op) {
  if (op === "last_days") return 90;
  if (op === "year") return new Date().getFullYear();
  if (op === "in" || op === "not_in") return [];
  return "";
}

/** Tipo da caixa de texto do filtro: data, mês ou número. */
function filterInputType(fieldInfo, op) {
  if (op !== "gte" && op !== "lte") return "number";
  if (fieldInfo.kind === "date") return "date";
  if (fieldInfo.kind === "month") return "month";
  return "number";
}

/** Caixa onde se digita (ou escolhe) o valor do filtro. */
function filterValueInput(fieldInfo, flt, set) {
  if (flt.op === "in" || flt.op === "not_in") {
    const values = fieldInfo.values.map((val) => [val, val]);
    return field(
      flt.op === "in" ? "valores (Ctrl para vários)" : "valores",
      select(values, flt.value ?? [], (vals) => set({ value: vals }), {
        multiple: true,
        size: Math.min(6, Math.max(2, values.length)),
      }),
    );
  }
  const input = h("input", {
    type: filterInputType(fieldInfo, flt.op),
    value: flt.value ?? "",
    step: "any",
    onchange: (e) => set({ value: e.target.value }),
  });
  return field("valor", input, "field--narrow");
}

function builder(ui, info, act) {
  const v = ui.view;
  const q = v.query;
  if (!info) return panel({ title: "Montar" }, empty("Carregando campos..."));
  const fieldsById = Object.fromEntries(info.fields.map((f) => [f.id, f]));
  const dims = info.fields.filter((f) => !f.numeric).map((f) => [f.id, f.label]);
  const nums = info.fields.filter((f) => f.numeric).map((f) => [f.id, f.label]);
  const byModule = [];
  for (const s of ui.sources) {
    const g = byModule.find((x) => x.group === s.module) ?? byModule[byModule.push({ group: s.module, items: [] }) - 1];
    g.items.push([s.id, s.label]);
  }
  const description = ui.sources.find((s) => s.id === v.dataset)?.description;

  const dimension = (key, label, placeholder) => {
    const dim = q[key];
    const f = dim ? fieldsById[dim.field] : null;
    return [
      field(
        label,
        select(
          dims,
          dim?.field ?? "",
          (id) =>
            act.change((x) => {
              x.query[key] = id ? { field: id, bucket: BUCKETS[fieldsById[id].kind] ? "month" : null } : null;
            }),
          { placeholder },
        ),
      ),
      f && BUCKETS[f.kind]
        ? field(
            "por",
            select(BUCKETS[f.kind], dim.bucket ?? "month", (b) =>
              act.change((x) => {
                x.query[key].bucket = b;
              }),
            ),
            "field--narrow",
          )
        : null,
    ];
  };

  const measureRow = (m, i) =>
    h(
      "div",
      { class: "builder-row" },
      field(
        i ? "e" : "Medir",
        select(AGGS, m.agg, (agg) =>
          act.change((x) => {
            x.query.measures[i] = retargetMeasure(x.query.measures[i], agg, { dims, nums, fieldsById });
          }),
        ),
      ),
      m.agg !== "count"
        ? field(
            m.agg === "ratio" ? "A" : "de",
            select(m.agg === "count_distinct" ? [...dims, ...nums] : nums, m.field, (id) =>
              act.change((x) => {
                x.query.measures[i].field = id;
              }),
            ),
          )
        : null,
      m.agg === "ratio"
        ? field(
            "÷ B",
            select(nums, m.field2, (id) =>
              act.change((x) => {
                x.query.measures[i].field2 = id;
              }),
            ),
          )
        : null,
      q.measures.length > 1
        ? button("Tirar", () => act.change((x) => x.query.measures.splice(i, 1)), { small: true })
        : null,
    );

  const filterRow = (flt, i) => {
    const f = fieldsById[flt.field];
    const ops = f ? KIND_OPS(f) : [];
    const set = (patch) => act.change((x) => Object.assign(x.query.filters[i], patch));
    const input = f ? filterValueInput(f, flt, set) : null;
    return h(
      "div",
      { class: "builder-row" },
      field(
        i ? "e" : "Só onde",
        select(
          info.fields.map((x) => [x.id, x.label]),
          flt.field,
          (id) => {
            const op = KIND_OPS(fieldsById[id])[0][0];
            set({ field: id, op, value: initialFilterValue(op) });
          },
        ),
      ),
      f
        ? field(
            "",
            select(ops, flt.op, (op) => set({ op, value: initialFilterValue(op) })),
            "field--narrow",
          )
        : null,
      input,
      button("Tirar", () => act.change((x) => x.query.filters.splice(i, 1)), { small: true }),
    );
  };

  return panel(
    { title: "Montar", aside: description },
    h(
      "div",
      { class: "builder-row" },
      field(
        "Fonte de dados",
        select(byModule, v.dataset, (id) => act.source(id)),
      ),
      ...dimension("group", "Agrupar por", "Nada (total geral)"),
      ...dimension("split", "Separar em séries por", "Não separar"),
    ),
    h(
      "div",
      { class: "builder-block" },
      ...q.measures.map(measureRow),
      h(
        "div",
        { class: "builder-row" },
        button(
          "+ Métrica",
          () =>
            act.change((x) =>
              x.query.measures.push(nums.length ? { agg: "sum", field: nums[0][0] } : { agg: "count" }),
            ),
          { small: true },
        ),
      ),
    ),
    h(
      "div",
      { class: "builder-block" },
      ...q.filters.map(filterRow),
      h(
        "div",
        { class: "builder-row" },
        button(
          "+ Filtro",
          () =>
            act.change((x) =>
              x.query.filters.push({
                field: info.fields[0].id,
                op: KIND_OPS(info.fields[0])[0][0],
                value: KIND_OPS(info.fields[0])[0][0] === "last_days" ? 90 : [],
              }),
            ),
          { small: true },
        ),
      ),
    ),
    h(
      "div",
      { class: "builder-row builder-block" },
      field(
        "Ordenar",
        select(
          [
            ["key", "Ordem natural"],
            ["desc", "Maior primeiro"],
            ["asc", "Menor primeiro"],
          ],
          q.sort,
          (s) =>
            act.change((x) => {
              x.query.sort = s;
            }),
        ),
      ),
      field(
        "Mostrar no máximo",
        h("input", {
          type: "number",
          min: 1,
          placeholder: "todos",
          value: q.limit ?? "",
          onchange: (e) =>
            act.change((x) => {
              x.query.limit = e.target.value ? Number(e.target.value) : null;
            }),
        }),
        "field--narrow",
      ),
      field(
        "Nome da visão",
        h("input", {
          type: "text",
          value: v.name ?? "",
          placeholder: "ex.: Minhas horas em 2026",
          onchange: (e) => {
            v.name = e.target.value;
          },
        }),
      ),
      button(v.id && !v.suggested ? "Salvar" : "Salvar visão", () => act.save(false), { variant: "primary" }),
      v.id && !v.suggested ? button("Salvar como nova", () => act.save(true)) : null,
      v.id && !v.suggested ? button("Apagar", () => act.remove()) : null,
    ),
  );
}

// ---- resultado ----------------------------------------------------------------------

function resultPanel(ui, _info, act) {
  const r = ui.result;
  const v = ui.view;
  const chartSwitch = segmented(
    [
      { value: "columns", label: "Colunas" },
      { value: "lines", label: "Linhas" },
      { value: "table", label: "Tabela" },
    ],
    v.chart,
    (chart) =>
      act.change((x) => {
        x.chart = chart;
      }),
  );
  const title = v.name || "Resultado";
  if (ui.error) return panel({ title, aside: chartSwitch }, alert(ui.error, "error"));
  if (!r) return panel({ title, aside: chartSwitch }, empty(ui.busy ? "Calculando..." : "Monte a pergunta acima."));
  const foot = [
    `${r.row_count.toLocaleString("pt-BR")} linha(s) da fonte`,
    r.hidden_groups ? `${r.hidden_groups} grupo(s) fora do limite` : null,
    ui.dirty ? "alterações não salvas" : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const totals = tiles(
    ...r.measures.map((m, i) =>
      tile({
        label: m.label,
        value: formatValue(m.kind, r.total[i]),
        foot: r.groups.length > 1 ? "no período todo" : undefined,
      }),
    ),
  );
  const body = !r.groups.length
    ? empty("Nenhuma linha com esses filtros.")
    : v.chart === "table" || !r.group
      ? table(r)
      : h("div", { class: "stack" }, chart(r, v.chart), table(r));
  return h(
    "div",
    { class: "stack" },
    totals,
    panel(
      { title, aside: chartSwitch, foot },
      body,
      h(
        "div",
        { class: "form-actions" },
        button("Baixar CSV", () => act.csv(), { small: true }),
        button(ui.rows ? "Esconder linhas" : "Ver as linhas da fonte", () => act.toggleRows(), { small: true }),
      ),
    ),
  );
}

/** Séries do gráfico: as de "separar por" (1ª métrica) ou as métricas do mesmo tipo da 1ª. */
function seriesOf(r) {
  const index = new Map(r.cells.map((c) => [`${c.group}\u0000${c.split ?? ""}`, c.values]));
  if (r.splits.length) {
    return {
      kind: r.measures[0].kind,
      series: r.splits.map((s, k) => ({
        label: keyLabel(s, r.split),
        color: COLORS[k % COLORS.length],
        values: r.groups.map((g) => index.get(`${g}\u0000${s}`)?.[0] ?? null),
      })),
    };
  }
  const kind = r.measures[0].kind;
  return {
    kind,
    series: r.measures
      .map((m, i) => ({ m, i }))
      .filter(({ m }) => m.kind === kind)
      .map(({ m, i }, k) => ({
        label: m.label,
        color: COLORS[k % COLORS.length],
        values: r.groups.map((g) => index.get(`${g}\u0000`)?.[i] ?? null),
      })),
  };
}

function chart(r, type) {
  const { kind, series } = seriesOf(r);
  const fmt = axisFormat(kind);
  const titles = r.groups.map((g) => keyLabel(g, r.group));
  const labels = r.groups.map((g) => shortLabel(g, r.group));
  const legend =
    series.length > 1
      ? h("div", { class: "legend-inline" }, ...series.map((s) => chip(null, s.label, { color: s.color })))
      : null;
  const note =
    r.measures.length > series.length && !r.splits.length
      ? fine("O gráfico mostra as métricas do mesmo tipo da primeira; as outras estão na tabela.")
      : null;
  if (type === "lines") {
    return h(
      "div",
      {},
      legend,
      lineChart({ labels, titles, series, format: (v, full) => (full ? formatValue(kind, v) : fmt(v)) }),
      note,
    );
  }
  const stacked = r.splits.length > 0;
  const columns = r.groups.map((_g, i) => {
    const segs = series.map((s) => ({ value: Math.max(0, s.values[i] ?? 0), color: s.color }));
    const detail = series.map((s) => `${s.label}: ${formatValue(kind, s.values[i])}`).join("\n");
    const base = { label: labels[i], title: `${titles[i]}\n${detail}` };
    if (stacked) return { ...base, segments: segs, valueLabel: r.groups.length > 16 ? "" : undefined };
    if (series.length === 1)
      return { ...base, segments: segs, valueLabel: r.groups.length > 16 ? "" : fmt(series[0].values[i] ?? 0) };
    return { ...base, bars: segs.map((s) => ({ segments: [s] })), valueLabel: "" };
  });
  const hasNegative = series.some((s) => s.values.some((x) => x != null && x < 0));
  return h(
    "div",
    {},
    legend,
    columnsChart({ columns, format: fmt, labelSize: r.groups.length > 14 ? 9.5 : 11.5 }),
    hasNegative
      ? fine("Há valores negativos: as colunas mostram só a parte positiva. Use Linhas ou Tabela para vê-los.")
      : null,
    note,
  );
}

function table(r) {
  const index = new Map(r.cells.map((c) => [`${c.group}\u0000${c.split ?? ""}`, c.values]));
  const totals = new Map(r.group_totals.map((t) => [t.group, t.values]));
  const splitTotals = new Map((r.split_totals ?? []).map((t) => [t.split, t.values]));
  const firstCol = {
    title: r.group ? "Grupo" : "",
    render: (g) => (g === "__total__" ? "Total" : r.group ? keyLabel(g, r.group) : "Total geral"),
    strong: true,
  };
  let columns;
  if (r.splits.length) {
    const kind = r.measures[0].kind;
    columns = [
      firstCol,
      ...r.splits.map((s) => ({
        title: keyLabel(s, r.split),
        num: true,
        render: (g) =>
          formatValue(kind, g === "__total__" ? splitTotals.get(s)?.[0] : index.get(`${g}\u0000${s}`)?.[0]),
      })),
      {
        title: "Total",
        num: true,
        strong: true,
        render: (g) => formatValue(kind, g === "__total__" ? r.total[0] : totals.get(g)?.[0]),
      },
    ];
  } else {
    columns = [
      firstCol,
      ...r.measures.map((m, i) => ({
        title: m.label,
        num: true,
        render: (g) => formatValue(m.kind, g === "__total__" ? r.total[i] : totals.get(g)?.[i]),
      })),
    ];
  }
  return dataTable(columns, r.group ? r.groups : [""], {
    footer: r.group && r.groups.length > 1 ? "__total__" : undefined,
  });
}

function rowsPanel(data) {
  const fmt = (f, v) => {
    if (v == null || v === "") return "—";
    if (f.kind === "date") return dateBr(v);
    if (f.kind === "month") return competence(v);
    if (f.kind === "bool") return v ? "Sim" : "Não";
    if (f.numeric) return formatValue(f.kind, v);
    return String(v);
  };
  const columns = data.fields.map((f) => ({ title: f.label, num: f.numeric, render: (row) => fmt(f, row[f.id]) }));
  return panel(
    {
      title: "Linhas da fonte",
      aside: `${Math.min(data.rows.length, data.total)} de ${data.total.toLocaleString("pt-BR")}`,
      foot:
        data.total > data.rows.length
          ? "Mostrando as primeiras 300. Use os filtros para chegar no que quer conferir."
          : undefined,
    },
    dataTable(columns, data.rows, { emptyText: "Nenhuma linha com esses filtros." }),
  );
}

// ---- CSV ----------------------------------------------------------------------------

function toCsv(r, _view) {
  if (!r) return "";
  const cell = (v) =>
    v == null ? "" : typeof v === "number" ? String(v).replace(".", ",") : `"${String(v).replace(/"/g, '""')}"`;
  const index = new Map(r.cells.map((c) => [`${c.group}\u0000${c.split ?? ""}`, c.values]));
  const lines = [];
  if (r.splits.length) {
    lines.push(["Grupo", ...r.splits.map((s) => keyLabel(s, r.split))].map(cell).join(";"));
    for (const g of r.groups)
      lines.push([keyLabel(g, r.group), ...r.splits.map((s) => index.get(`${g}\u0000${s}`)?.[0])].map(cell).join(";"));
  } else {
    lines.push(["Grupo", ...r.measures.map((m) => m.label)].map(cell).join(";"));
    for (const g of r.groups)
      lines.push([keyLabel(g, r.group), ...(index.get(`${g}\u0000`) ?? [])].map(cell).join(";"));
  }
  return lines.join("\r\n");
}
