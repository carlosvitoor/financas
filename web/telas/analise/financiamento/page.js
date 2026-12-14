/** Tela Financiamento: /api/financiamento/resumo. Amortizar abatendo as últimas parcelas: quanto falta e quanto poupa. */

import { del } from "/assets/js/core/api.js";
import { columnsChart } from "/assets/js/core/charts.js";
import { h } from "/assets/js/core/dom.js";
import { compact, dateBr, money } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  disclosure,
  empty,
  list,
  page,
  pageHead,
  panel,
  rows,
  screen,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

export async function mount(root, { get, post }) {
  const ui = { yearly: null };
  const view = screen(root, {
    load: () => get(`/api/financiamento/resumo${ui.yearly == null ? "" : `?yearly=${ui.yearly}`}`),
    draw: (data) =>
      draw(data, {
        post,
        show: (d) => view.refresh(d),
        setYearly: (v) => {
          ui.yearly = v;
          view.refresh();
        },
      }),
  });
  await view.refresh();
  return view;
}

const pct = (v) => `${(v * 100).toLocaleString("pt-BR", { maximumFractionDigits: 2 })}%`;

/** 125 -> "10 anos e 5 meses". */
function span(months) {
  const y = Math.floor(months / 12);
  const m = months % 12;
  const ys = y ? `${y} ano${y > 1 ? "s" : ""}` : "";
  const ms = m ? `${m} ${m > 1 ? "meses" : "mês"}` : "";
  return [ys, ms].filter(Boolean).join(" e ") || "0 meses";
}

function draw(data, ctx) {
  const s = data.sim;
  const t = data.track;
  const head = pageHead({
    title: "Financiamento",
    sub: t
      ? `Contrato de ${dateBr(t.date)} · ${money(t.amount)} a ${pct(t.rate_year)} ao ano em ${t.term} meses`
      : "Ainda não comprou: simulação com a meta da aba Apartamento",
  });
  if (!s) return page(head, alerts(...data.problems.map((p) => alert(p, "warn"))), panel({}, empty("Sem dados.")));
  return page(
    head,
    alerts(...data.problems.map((p) => alert(p, "warn"))),
    t ? trackTiles(t) : simTiles(s),
    t ? paidPanel(t, ctx) : null,
    simPanel(s, ctx),
    t ? null : contractForm(ctx),
  );
}

function simTiles(s) {
  return tiles(
    tile({
      label: "Amortizando, você quita em",
      value: span(s.plan.months),
      variant: "hero",
      foot: `em vez de ${span(s.base.months)}, com a mesma parcela de ${money(s.plan.payment)}`,
    }),
    tile({
      label: "Juros que deixa de pagar",
      value: h("span", { class: "pos" }, money(s.base.interest - s.plan.interest)),
      foot: `${money(s.plan.interest)} em vez de ${money(s.base.interest)}`,
    }),
  );
}

function trackTiles(t) {
  return tiles(
    tile({
      label: "Falta pagar",
      value: money(t.balance),
      variant: "hero",
      foot: `${t.left_months} parcela(s) restantes · ${t.elapsed} já paga(s)`,
    }),
    tile({
      label: "Já economizou em juros",
      value: h("span", { class: "pos" }, money(t.saved)),
      foot: t.cut ? `${span(t.cut)} a menos de contrato` : "registre a primeira amortização",
    }),
  );
}

function simPanel(s, ctx) {
  const input = h("input", { type: "text", inputmode: "decimal", value: String(s.yearly), style: "width:120px" });
  const apply = button("Simular", () => {
    const v = Number(input.value.replace(/\./g, "").replace(",", "."));
    if (Number.isFinite(v) && v >= 0) ctx.setYearly(v);
  });
  return panel(
    {
      title: "Se você amortizar todo ano",
      aside: "abatendo as últimas parcelas: a parcela fica igual e o contrato encurta",
    },
    h(
      "div",
      { class: "form-row", style: "justify-content:flex-start;align-items:flex-end;gap:12px;margin-bottom:12px" },
      h("label", { class: "field" }, "Por ano, do 13º e banco de horas (R$)", input),
      apply,
    ),
    rows([
      ["Sem amortizar nada", `${span(s.base.months)} · ${money(s.base.interest)} de juros`],
      [
        `${money(s.yearly)} por ano + FGTS a cada ${s.fgts_every / 12} anos (${money(s.fgts_amount)})`,
        `${span(s.plan.months)} · ${money(s.plan.interest)} de juros`,
      ],
      ["Você coloca por fora no total", money(s.plan.extra)],
    ]),
    chart(s),
    h(
      "p",
      { class: "fine gap-top" },
      "Saldo devedor no fim de cada ano: cinza sem amortizar, azul com a estratégia. Quanto mais cedo amortizar, mais juros some: no começo quase toda a parcela é juros.",
    ),
  );
}

function chart(s) {
  const n = Math.max(s.base.years.length, s.plan.years.length);
  const columns = Array.from({ length: n }, (_, k) => ({
    label: (k + 1) % 5 === 0 || k === 0 ? `${k + 1}º` : "",
    title: `Fim do ${k + 1}º ano: ${money(s.base.years[k] ?? 0)} sem amortizar · ${money(s.plan.years[k] ?? 0)} amortizando`,
    valueLabel: "",
    bars: [
      { segments: [{ id: "base", value: s.base.years[k] ?? 0, color: "var(--border-strong)" }] },
      { segments: [{ id: "plano", value: s.plan.years[k] ?? 0, color: "var(--primary)" }] },
    ],
  }));
  return columnsChart({ columns, format: compact, height: 220 });
}

function paidPanel(t, ctx) {
  const day = h("input", { type: "date", value: new Date().toISOString().slice(0, 10) });
  const value = h("input", { type: "text", inputmode: "decimal", placeholder: "8.500,00" });
  const error = h("div");
  const submit = h("button", { class: "btn btn--primary", type: "submit" }, "Registrar");
  const form = h(
    "form",
    {},
    h(
      "div",
      { class: "form-row" },
      h("label", { class: "field" }, "Data", day),
      h("label", { class: "field" }, "Valor amortizado", value),
      submit,
    ),
    error,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.replaceChildren();
    try {
      ctx.show(await ctx.post("/api/financiamento/amortizacao", { date: day.value, amount: value.value }));
    } catch (err) {
      error.append(h("div", { class: "gap-top" }, alert(err.message, "error")));
    }
  });
  return panel(
    { title: "Amortizações feitas", aside: "sempre reduzindo o prazo" },
    form,
    list(
      [...t.paid].map((p, i) => ({
        title: money(p.amount),
        sub: dateBr(p.date),
        actions: [button("Tirar", async () => ctx.show(await del(`/api/financiamento/amortizacao/${i}`)))],
      })),
      { emptyText: "Nenhuma amortização ainda." },
    ),
  );
}

function contractForm(ctx) {
  const field = (label, input) => h("label", { class: "field" }, label, input);
  const day = h("input", { type: "date" });
  const amount = h("input", { type: "text", inputmode: "decimal", placeholder: "303.235,36" });
  const rate = h("input", { type: "text", inputmode: "decimal", placeholder: "10,5", style: "width:80px" });
  const months = h("input", { type: "number", value: "420", style: "width:90px" });
  const error = h("div");
  const form = h(
    "form",
    {},
    h(
      "div",
      { class: "form-row" },
      field("Assinatura", day),
      field("Valor financiado", amount),
      field("Juros ao ano (%)", rate),
      field("Prazo (meses)", months),
      h("button", { class: "btn btn--primary", type: "submit" }, "Salvar contrato"),
    ),
    error,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.replaceChildren();
    try {
      ctx.show(
        await ctx.post("/api/financiamento/contrato", {
          date: day.value,
          amount: amount.value,
          rate_year: rate.value,
          months: Number(months.value),
        }),
      );
    } catch (err) {
      error.append(h("div", { class: "gap-top" }, alert(err.message, "error")));
    }
  });
  return disclosure(
    { title: "Já comprou? Registre o contrato", aside: "aí a tela passa a acompanhar as amortizações de verdade" },
    form,
  );
}
