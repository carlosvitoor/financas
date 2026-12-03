/**
 * Visão geral · Próximos meses (/api/proximos): só o que já está contratado, do mês que vem até a
 * última parcela já comprada. Sem saldo acumulado: compras novas no cartão não são conhecidas, então
 * a "sobra" de cada mês é comparada com a média das faturas.
 */

import { lineChart } from "/assets/js/core/charts.js";
import { h } from "/assets/js/core/dom.js";
import { compact, competence, money } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  chip,
  dataTable,
  disclosure,
  fine,
  insights,
  page,
  pageHead,
  panel,
  screen,
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const FREE = "var(--cat-salario)";
const CARD = "var(--cat-banco_horas)";
const tone = (value) => (value < 0 ? "loss" : "");

export async function mount(root, { get }) {
  const view = screen(root, {
    load: () => get("/api/proximos/resumo"),
    draw: (data) => draw(data, () => view.refresh()),
    auto: false,
  });
  await view.refresh();
  return view;
}

function draw(data, refresh) {
  const months = data.months;
  const range = months.length ? `${competence(months[0].month)} a ${competence(months.at(-1).month)}` : "";
  return page(
    pageHead({
      eyebrow: "Visão geral",
      title: "Próximos meses",
      sub: months.length
        ? `${range}, até a última parcela já comprada. Só o que já está contratado: compras novas não entram.`
        : "Nada contratado para os próximos meses.",
      actions: [stamp(), button("Atualizar", refresh)],
    }),
    alerts(...data.warnings.map((w) => alert(w, "warn"))),
    months.length ? summaryTiles(data) : null,
    data.insights.length ? panel({ title: "O que isso diz" }, insights(data.insights)) : null,
    months.length ? chartPanel(data) : null,
    months.length ? monthsPanel(data) : null,
    data.parcels.length ? parcelsPanel(data) : null,
  );
}

function summaryTiles(data) {
  const frees = data.months.map((m) => m.free);
  const low = Math.min(...frees);
  const high = Math.max(...frees);
  const avgFree = frees.reduce((s, v) => s + v, 0) / frees.length;
  const gap = data.card_average == null ? null : avgFree - data.card_average;
  return tiles(
    tile({
      label: "Sobra por mês",
      value: h("span", { class: tone(low) }, money(avgFree)),
      variant: "hero",
      foot: `em média · entre ${money(low)} e ${money(high)}`,
    }),
    tile({
      label: "Faturas, na média",
      value: data.card_average == null ? "-" : money(data.card_average),
      foot:
        gap == null
          ? "sem faturas para comparar"
          : gap < 0
            ? h("span", { class: "loss" }, `${money(-gap)} a mais que a sobra média`)
            : `cabe na sobra média, com ${money(gap)} de folga`,
    }),
    tile({
      label: "Falta pagar das parcelas",
      value: money(data.owed),
      foot: `${data.parcels.length} compra(s) parcelada(s)`,
    }),
    tile({
      label: "Livre das parcelas em",
      value: competence(data.months.at(-1).month),
      foot: "a última parcela já comprada",
    }),
  );
}

function chartPanel(data) {
  const months = data.months;
  const series = [{ label: "Sobra do mês", color: FREE, values: months.map((m) => m.free) }];
  if (data.card_average != null) {
    series.push({ label: "Faturas na média", color: CARD, values: months.map(() => data.card_average) });
  }
  return panel(
    {
      title: "Sobra x faturas",
      aside: "onde a linha azul fica abaixo da laranja, o cartão no ritmo de hoje não cabe",
    },
    h("div", { class: "legend-inline" }, ...series.map((s) => chip(null, s.label, { color: s.color }))),
    lineChart({
      labels: months.map((m) => competence(m.month).slice(0, 3)),
      titles: months.map((m) => competence(m.month)),
      series,
      format: (v, full) => (full ? money(v) : compact(v)),
    }),
  );
}

function monthsPanel(data) {
  return panel(
    { title: "Mês a mês", aside: "o que entra, o que já está comprometido e o que sobra" },
    dataTable(
      [
        { title: "Mês", render: (m) => competence(m.month) },
        {
          title: "Entra",
          num: true,
          render: (m) => [
            h("span", { class: "pos" }, money(m.salary + m.extra)),
            m.extra ? h("div", { class: "fine" }, `com ${money(m.extra)} de hora extra`) : null,
          ],
        },
        { title: "Contas fixas", num: true, render: (m) => money(m.fixed), muted: () => true },
        {
          title: "Cartão já comprado",
          num: true,
          render: (m) => [money(m.cards), h("div", { class: "fine" }, `${m.installments} parcela(s) + assinaturas`)],
          muted: () => true,
        },
        { title: "Sobra", num: true, strong: true, render: (m) => h("span", { class: tone(m.free) }, money(m.free)) },
        {
          title: "Última parcela de",
          render: (m) => (m.ending.length ? m.ending.join(", ") : h("span", { class: "muted" }, "-")),
        },
      ],
      data.months,
    ),
    fine("Entra: adiantamento e folha pelo salário-base, mais a hora extra já batida. Sem 13º, férias ou PLR futuros."),
  );
}

function parcelsPanel(data) {
  return panel(
    { title: "Compras parceladas" },
    disclosure(
      { title: `${data.parcels.length} compra(s) · faltam ${money(data.owed)}` },
      dataTable(
        [
          { title: "Compra", render: (p) => [p.name, h("div", { class: "fine" }, p.origin)] },
          { title: "Parcela", render: (p) => `${p.current} de ${p.total}` },
          { title: "Por mês", num: true, render: (p) => money(p.amount) },
          { title: "Falta", num: true, render: (p) => money(p.remaining_total) },
          { title: "Última", render: (p) => competence(p.ends) },
        ],
        data.parcels,
      ),
    ),
  );
}
