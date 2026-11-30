/** Tela FGTS: /api/fgts (depósitos, saldo informado e previsão), no padrão do design system. */

import { columnsChart } from "/assets/js/core/charts.js";
import { h } from "/assets/js/core/dom.js";
import { compact, competence, dateBr, dayParts, money, monthShort, percent } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  chip,
  chips,
  disclosure,
  dot,
  empty,
  page,
  pageHead,
  panel,
  projectedPill,
  realPill,
  rows,
  screen,
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const PARTS = [
  ["salario", "Salário"],
  ["banco_horas", "Banco de horas"],
  ["13", "13º salário"],
];

export async function mount(root, { get, post }) {
  let saved = null;
  const view = screen(root, {
    load: () => get("/api/fgts/resumo"),
    draw: (data) =>
      draw(data, {
        post,
        saved,
        refresh: () => view.refresh(),
        show: (fresh) => {
          saved = fresh.anchor;
          view.refresh(fresh);
        },
      }),
    auto: false, // a tela tem formulário
  });
  await view.refresh();
  return view;
}

function draw(data, ctx) {
  return page(
    pageHead({
      eyebrow: "Patrimônio",
      title: "FGTS",
      sub: "Depósitos de 8% lidos dos holerites · rendimento calculado a partir do saldo que você informa",
      actions: [stamp(), button("Atualizar", ctx.refresh)],
    }),
    alerts(
      ctx.saved ? alert(`Saldo de ${money(ctx.saved.balance)} em ${dateBr(ctx.saved.date)} salvo.`, "ok") : null,
      ...data.warnings.map((w) => alert(w, "warn")),
    ),
    kpis(data),
    panel(
      { title: "Depósitos por competência", aside: "8% de cada holerite · colunas claras são previsão" },
      columnsChart({ columns: columns(data), format: compact, labelSize: 10 }),
      chips(
        ...PARTS.filter(([id]) => data.deposits.some((d) => d.parts[id])).map(([id, label]) => chip(id, label)),
        chip(null, "previsto", { ghost: true }),
      ),
    ),
    h(
      "div",
      { class: "cols" },
      h("div", { class: "stack" }, informPanel(data, ctx), historyPanel(data)),
      h("div", { class: "stack" }, upcoming(data), essentials(data)),
    ),
    disclosure(
      { title: "Como é calculado" },
      h(
        "ul",
        { class: "fine" },
        h(
          "li",
          {},
          'Depósito: o "FGTS do Mês" de cada holerite (8% da base), somado por competência. Vence no dia 20 do mês seguinte (ou no dia útil anterior).',
        ),
        h(
          "li",
          {},
          "Rendimento: saldo informado menos os depósitos já vencidos naquela data. Inclui JAM (3% a.a.), TR e distribuição de lucros.",
        ),
        h(
          "li",
          {},
          "Taxa efetiva: a taxa mensal que leva os depósitos exatamente ao saldo informado. É usada na previsão, com crédito todo dia 10.",
        ),
        h(
          "li",
          {},
          "Previstos: 8% do salário-base, do banco de horas previsto e da 2ª parcela do 13º (mesma estimativa da aba Salário).",
        ),
        h(
          "li",
          {},
          "Multa de 40%: só em demissão sem justa causa; a Caixa calcula sobre os depósitos corrigidos. Aqui é uma aproximação sobre o saldo.",
        ),
      ),
    ),
  );
}

function kpis(data) {
  const a = data.anchor;
  const competences = data.deposits.filter((d) => !d.projected).length;
  const informedToday = a && a.date === data.today;
  return tiles(
    tile({
      label: informedToday ? "Saldo hoje" : "Saldo estimado hoje",
      value: money(data.estimate_today),
      variant: "hero",
      foot: !a
        ? "sem saldo informado"
        : informedToday
          ? "informado hoje, do app FGTS"
          : `informado ${money(a.balance)} em ${dateBr(a.date)}`,
    }),
    tile({
      label: "Depositado pela empresa",
      value: money(data.deposited_total),
      foot: `${competences} competências · ${money(data.deposited_in_year)} em ${data.year}`,
    }),
    tile({
      label: "Rendimento acumulado",
      value: a ? h("span", { class: "pos" }, money(a.gain)) : "-",
      foot:
        data.annual_rate_pct != null
          ? `≈ ${percent(data.annual_rate_pct, 2)} a.a. efetivo`
          : "informe o saldo para calcular",
    }),
    tile({
      label: `Previsto em 31/12/${data.year}`,
      value: money(data.estimate_year_end),
      foot: data.pending_after_year ? `+ ${money(data.pending_after_year)} caem até 20/01` : "",
    }),
  );
}

function columns(data) {
  const current = data.today.slice(0, 7);
  return data.deposits.map((d) => ({
    label: `${monthShort(d.competence)}/${d.competence.slice(2, 4)}`,
    current: d.competence === current,
    segments: PARTS.map(([id]) => ({ id, value: d.parts[id] ?? 0, projected: d.projected })),
    title: [
      `${competence(d.competence)}: ${money(d.amount)}${d.projected ? " (previsto)" : ""}`,
      `vence ${dateBr(d.due)}`,
      ...PARTS.filter(([id]) => d.parts[id]).map(([id, label]) => `${label}: ${money(d.parts[id])}`),
    ].join("\n"),
  }));
}

function informPanel(data, ctx) {
  const value = h("input", { type: "text", inputmode: "decimal", placeholder: "16.070,83", autocomplete: "off" });
  const day = h("input", { type: "date", value: data.today, max: data.today });
  const error = h("div");
  const submit = button("Salvar saldo", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    h(
      "div",
      { class: "form-row" },
      h("label", { class: "field" }, "Saldo no app FGTS", value),
      h("label", { class: "field" }, "Data", day),
      submit,
    ),
    error,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.replaceChildren();
    if (!value.value.trim()) {
      error.append(h("div", { style: "margin-top:10px" }, alert("Digite o saldo.", "error")));
      return;
    }
    submit.disabled = true;
    try {
      ctx.show(await ctx.post("/api/fgts/saldo", { balance: value.value, date: day.value || null }));
    } catch (err) {
      error.append(h("div", { style: "margin-top:10px" }, alert(err.message, "error")));
      submit.disabled = false;
    }
  });
  return panel({ title: "Atualizar saldo", aside: "consulte no app FGTS" }, form);
}

function historyPanel(data) {
  if (!data.informed.length) return panel({ title: "Saldos informados" }, empty("Nenhum saldo informado ainda."));
  return panel(
    { title: "Saldos informados" },
    h(
      "ol",
      { class: "timeline" },
      ...[...data.informed].reverse().map((b) => {
        const d = dayParts(b.date);
        return h(
          "li",
          { class: "tl" },
          h("div", { class: "tl-date" }, h("b", {}, d.day), h("small", {}, `${d.month}/${b.date.slice(2, 4)}`)),
          h(
            "div",
            { class: "tl-body" },
            h("div", { class: "tl-title" }, money(b.balance)),
            h("div", { class: "tl-detail" }, `depósitos ${money(b.deposited)} + rendimento ${money(b.gain)}`),
          ),
          h("div", { class: "tl-amount pos" }, `+${money(b.gain)}`),
        );
      }),
    ),
  );
}

function upcoming(data) {
  const list = data.deposits.filter((d) => d.due > data.today);
  if (!list.length) return panel({ title: "Próximos depósitos" }, empty("Nenhum depósito pendente."));
  return panel(
    { title: "Próximos depósitos" },
    h(
      "ol",
      { class: "timeline" },
      ...list.map((d) => {
        const p = dayParts(d.due);
        return h(
          "li",
          { class: `tl${d.projected ? " tl--projected" : ""}` },
          h("div", { class: "tl-date" }, h("b", {}, p.day), h("small", {}, p.month)),
          h(
            "div",
            { class: "tl-body" },
            h(
              "div",
              { class: "tl-title" },
              dot(d.parts["13"] ? "13" : "salario"),
              `Competência ${competence(d.competence)}`,
              d.projected ? projectedPill() : realPill(),
            ),
            h(
              "div",
              { class: "tl-detail" },
              PARTS.filter(([id]) => d.parts[id])
                .map(([, label]) => label)
                .join(" + "),
            ),
          ),
          h("div", { class: "tl-amount" }, money(d.amount)),
        );
      }),
    ),
  );
}

function essentials(data) {
  const items = [];
  if (data.regular_deposit != null) items.push(["Depósito mensal (8% do salário)", money(data.regular_deposit)]);
  if (data.monthly_rate_pct != null) items.push(["Rendimento efetivo", `${percent(data.monthly_rate_pct, 3)} ao mês`]);
  items.push([`Depositado em ${data.year}`, money(data.deposited_in_year)]);
  items.push(["Multa de 40% (demissão sem justa causa)", `≈ ${money(data.fine_estimate)}`]);
  return panel({ title: "Números de apoio" }, rows(items));
}
