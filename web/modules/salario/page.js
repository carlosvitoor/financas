/**
 * Tela Salário: /api/salario/resumo (líquido, real + previsto). A conciliação com a conta fica no Extrato explicado
 * ligado ao holerite que o explica: salário, hora extra, 13º, férias, PLR e descontos).
 */

import { columnsChart } from "/assets/js/core/charts.js";
import { h } from "/assets/js/core/dom.js";
import { compact, competence, dateBr, dayMonth, dayParts, money, monthShort, percent } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  breakdown,
  button,
  catColor,
  chip,
  chips,
  disclosure,
  dot,
  empty,
  fine,
  page,
  pageHead,
  panel,
  progress,
  projectedPill,
  realPill,
  rows,
  screen,
  segmented,
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const ORDER = ["salario", "banco_horas", "13", "ferias", "plr", "outros"];

export async function mount(root, { get }) {
  let year = null;
  const view = screen(root, {
    load: () => get(`/api/salario/resumo${year ? `?ano=${year}` : ""}`),
    draw: (data) => {
      year = data.year;
      return draw(data, {
        refresh: () => view.refresh(),
        setYear: (next) => {
          year = next;
          view.refresh();
        },
      });
    },
  });
  await view.refresh();
  return view;
}

function draw(data, ctx) {
  const label = Object.fromEntries(data.categories.map((c) => [c.id, c.label]));
  const isCurrent = data.year === Number(data.today.slice(0, 4));
  return page(
    pageHead({
      eyebrow: "Entradas",
      title: `Salário de ${data.year}`,
      sub: isCurrent
        ? `Holerites da pasta até ${dateBr(data.today)} e previsão até 31/12 · valores líquidos`
        : "Lido dos holerites da pasta · valores líquidos",
      actions: [
        data.years.length > 1
          ? segmented(
              data.years.map((y) => ({ value: y, label: String(y) })),
              data.year,
              ctx.setYear,
            )
          : null,
        stamp(),
        button("Atualizar", ctx.refresh),
      ].filter(Boolean),
    }),
    alerts(...data.warnings.map((w) => alert(w, "warn"))),
    kpis(data, isCurrent),
    panel(
      { title: "Entradas por mês", aside: isCurrent ? "colunas claras são previsão" : "" },
      columnsChart({ columns: columns(data, label), format: compact }),
      legend(data),
    ),
    panel({ title: "Entradas dinâmicas", aside: `13º, férias, PLR e banco de horas em ${data.year}` }, dynamics(data)),
    h(
      "div",
      { class: "cols" },
      panel(
        {
          title: isCurrent ? "Próximos pagamentos" : "Pagamentos do ano",
          aside: isCurrent ? `até 31/12/${data.year}` : "",
        },
        timeline(data, label, isCurrent),
      ),
      h("div", { class: "stack" }, composition(data), essentials(data)),
    ),
    data.assumptions.length
      ? disclosure(
          { title: "Como a previsão é feita" },
          h("ul", { class: "fine" }, ...data.assumptions.map((a) => h("li", {}, a))),
        )
      : null,
  );
}

// ---- KPIs ----------------------------------------------------------------------------

function kpis(data, isCurrent) {
  const k = data.kpis;
  const next = data.entries.find((e) => e.day > data.today);
  const change = data.salary_changes.at(-1);
  const raise = change?.pct ? `+${percent(change.pct, 2)} em ${competence(change.competence)}` : "";
  return tiles(
    tile({
      label: isCurrent ? `Total previsto em ${data.year}` : `Total recebido em ${data.year}`,
      value: money(k.year_total),
      variant: "hero",
      extra: isCurrent ? progress([{ value: k.received }], k.year_total) : null,
      foot: isCurrent
        ? `${percent((k.received / (k.year_total || 1)) * 100)} já na conta`
        : "todos os holerites do ano",
    }),
    tile({ label: "Já recebido", value: money(k.received), foot: isCurrent ? `até ${dateBr(data.today)}` : "no ano" }),
    tile({
      label: "A receber até 31/12",
      value: h("span", { class: k.to_receive ? "pos" : "" }, money(k.to_receive)),
      foot: next ? `próximo: ${next.label}, ${dayMonth(next.day)}` : "nada previsto",
    }),
    tile({
      label: "Salário-base",
      value: k.salary != null ? money(k.salary) : "-",
      foot: [k.hourly_rate != null ? `hora ${money(k.hourly_rate)}` : "", raise].filter(Boolean).join(" · "),
    }),
  );
}

// ---- gráfico -------------------------------------------------------------------------

function columns(data, label) {
  const current = data.today.slice(0, 7);
  return data.months.map((m) => {
    const segments = ORDER.flatMap((id) => [
      { id, value: m.by_category[id] ?? 0 },
      { id, value: m.projected_by_category[id] ?? 0, projected: true },
    ]);
    const lines = ORDER.filter((id) => (m.by_category[id] ?? 0) + (m.projected_by_category[id] ?? 0) > 0).map((id) => {
      const real = m.by_category[id] ?? 0,
        plan = m.projected_by_category[id] ?? 0;
      return `${label[id]}: ${money(real + plan)}${plan ? " (previsto)" : ""}`;
    });
    return {
      label: monthShort(m.month),
      current: m.month === current,
      segments,
      title: [`${competence(m.month)}: ${money(m.actual + m.projected)}`, ...lines].join("\n"),
    };
  });
}

function legend(data) {
  const present = data.categories.filter((c) => c.actual + c.projected > 0);
  return chips(
    ...present.map((c) => chip(c.id, c.label)),
    present.some((c) => c.projected > 0) ? chip(null, "previsto", { ghost: true }) : null,
  );
}

// ---- entradas dinâmicas --------------------------------------------------------------

function dynamics(data) {
  const of = (id) => data.entries.filter((e) => e.category === id);
  return h(
    "div",
    { class: "dyn-grid" },
    thirteenth(of("13"), data),
    vacation(of("ferias"), data),
    plr(of("plr")),
    bank(of("banco_horas")),
  );
}

const dynCard = (id, title, value, ...content) =>
  h(
    "article",
    { class: "dyn", style: catColor(id) },
    h("div", { class: "dyn-title" }, dot(id), title),
    h("div", { class: "dyn-value" }, value),
    ...content,
  );

const entryRows = (entries) =>
  rows(entries.map((e) => [[`${e.label} · ${dayMonth(e.day)} `, e.projected ? projectedPill() : null], money(e.net)]));
const sum = (entries) => entries.reduce((s, e) => s + e.net, 0);

function thirteenth(entries, data) {
  if (!entries.length) return dynCard("13", "13º salário", money(0), fine("Nenhuma parcela neste ano."));
  const paid = sum(entries.filter((e) => !e.projected));
  const all = sum(entries);
  return dynCard(
    "13",
    "13º salário",
    money(all),
    progress(
      [
        { value: paid, id: "13" },
        { value: all - paid, id: "13", ghost: true },
      ],
      all,
    ),
    entryRows(entries),
    data.thirteenth_note ? fine(data.thirteenth_note) : null,
  );
}

function vacation(entries, data) {
  const v = data.vacation;
  const items = [];
  if (v.leave_start && v.leave_end) items.push(["Gozo", `${dayMonth(v.leave_start)} a ${dateBr(v.leave_end)}`]);
  if (v.paid_on) items.push(["Recibo pago em", dateBr(v.paid_on)]);
  if (v.next_right) items.push(["Próximas férias a partir de", dateBr(v.next_right)]);
  if (v.deadline) items.push(["Limite para tirar", dateBr(v.deadline)]);
  return dynCard(
    "ferias",
    "Férias",
    money(sum(entries)),
    items.length ? rows(items) : fine("Nenhum recibo de férias na pasta."),
    fine("Inclui o 1/3 e o abono pecuniário. Férias futuras não entram na previsão."),
  );
}

function plr(entries) {
  return dynCard(
    "plr",
    "PLR",
    money(sum(entries)),
    entries.length ? entryRows(entries) : fine("Nenhuma PLR neste ano."),
    entries.some((e) => e.projected) ? null : fine("Sem PLR prevista até dezembro."),
  );
}

function bank(entries) {
  const planned = entries.some((e) => e.projected);
  return dynCard(
    "banco_horas",
    "Banco de horas",
    money(sum(entries)),
    entries.length ? entryRows(entries) : fine("Nenhum pagamento de banco neste ano."),
    h(
      "p",
      { class: "fine" },
      planned ? "Previsão no seu ritmo recente. " : "Líquido estimado na faixa de IR de cada holerite. ",
      h("a", { href: "#/banco-horas" }, "Ver banco de horas"),
    ),
  );
}

// ---- pagamentos, composição e apoio --------------------------------------------------

function timeline(data, label, isCurrent) {
  const list = isCurrent ? data.entries.filter((e) => e.day > data.today) : data.entries;
  if (!list.length) return empty("Nenhum pagamento a mostrar.");
  return h(
    "ol",
    { class: "timeline" },
    ...list.map((e) => {
      const d = dayParts(e.day);
      return h(
        "li",
        { class: `tl${e.projected ? " tl--projected" : ""}` },
        h("div", { class: "tl-date" }, h("b", {}, d.day), h("small", {}, d.month)),
        h(
          "div",
          { class: "tl-body" },
          h("div", { class: "tl-title" }, dot(e.category), e.label, e.projected ? projectedPill() : realPill()),
          h("div", { class: "tl-detail", title: e.detail }, e.detail || label[e.category]),
        ),
        h("div", { class: "tl-amount" }, money(e.net)),
      );
    }),
  );
}

function composition(data) {
  const items = data.categories.map((c) => ({ id: c.id, label: c.label, value: c.actual + c.projected }));
  return panel(
    { title: "De onde vem o ano", aside: money(items.reduce((s, i) => s + i.value, 0)) },
    breakdown(items, money),
  );
}

function essentials(data) {
  const fixed = data.kpis.fixed_month;
  const items = fixed
    ? [
        ["Adiantamento (dia 15)", money(fixed.advance)],
        ["Folha (fim do mês)", money(fixed.folha)],
        ["Fixo por mês, sem extras", money(fixed.total)],
      ]
    : [];
  items.push(
    [`INSS retido em ${data.year}`, money(data.taxes.inss ?? 0)],
    [`IR retido em ${data.year}`, money(data.taxes.irrf ?? 0)],
  );
  return panel({ title: "Números de apoio" }, rows(items));
}
