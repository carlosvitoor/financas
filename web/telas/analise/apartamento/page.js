/** Tela Apartamento: /api/apartamento/resumo. Quanto juntar para comprar, quando você chega lá e como fica o mês. */

import { columnsChart } from "/assets/js/core/charts.js";
import { h } from "/assets/js/core/dom.js";
import { compact, competence, money, monthShort } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  empty,
  page,
  pageHead,
  panel,
  progress,
  rows,
  screen,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

export async function mount(root, { get }) {
  const view = screen(root, { load: () => get("/api/apartamento/resumo"), draw });
  await view.refresh();
  return view;
}

const pct = (v) => `${(v * 100).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;
const monthLabel = (c) =>
  c.endsWith("-01") ? c.slice(0, 4) : ["04", "07", "10"].includes(c.slice(5)) ? monthShort(c) : "";

function draw(data) {
  const t = data.target;
  const head = pageHead({
    title: "Apartamento",
    sub: t
      ? `Imóvel de ${money(t.price)}, pronto para morar · ${t.term / 12} anos a ${pct(t.rate_year)} ao ano · confira no simulador da Caixa antes de decidir`
      : "",
  });
  if (!t) return page(head, alerts(...data.problems.map((p) => alert(p, "warn"))), panel({}, empty("Sem meta.")));
  // hoje: a mesma fonte de todas as telas (cofrinho informado + extrato, FGTS da tela de FGTS)
  const now = {
    savings: data.savings_today ?? t.months[0].savings,
    fgts: data.fgts_today ?? t.months[0].fgts,
  };
  now.total = now.savings + now.fgts;
  const missing = Math.max(t.needed - now.total, 0);
  return page(
    head,
    alerts(...data.problems.map((p) => alert(p, "warn"))),
    tiles(
      tile({
        label: "Dá para comprar em",
        value: t.ready ? competence(t.ready) : "depois do plano",
        variant: "hero",
        foot: `quando cofrinho + FGTS chegarem a ${money(t.needed)}`,
        extra: progress([{ value: Math.min(now.total, t.needed) }], t.needed),
      }),
      tile({
        label: "Você tem hoje",
        value: money(now.total),
        foot: `cofrinho ${money(now.savings)} + FGTS ${money(now.fgts)}`,
      }),
      tile({ label: "Falta juntar", value: money(missing), foot: `${pct(now.total / t.needed)} do caminho` }),
    ),
    panel(
      {
        title: "Até lá",
        aside: "linha: o que precisa ter",
        foot: "Conta só o que o Plano já prevê. Extras de 2028 (banco de horas, férias, 13º) ainda não estão lá: com eles, a data chega antes.",
      },
      chart(t),
    ),
    h("div", { class: "cols" }, purchasePanel(t), afterPanel(data, t)),
    rentPanel(data, t),
  );
}

function chart(t) {
  const columns = t.months.map((m) => {
    const on = m.competence === t.ready;
    return {
      label: monthLabel(m.competence),
      title: `${competence(m.competence)}: ${money(m.total)} (cofrinho ${money(m.savings)} + FGTS ${money(m.fgts)})`,
      valueLabel: on ? compact(m.total) : "",
      segments: [
        { id: "cofrinho", value: m.savings, color: on ? "var(--primary)" : "var(--primary-soft)" },
        { id: "fgts", value: m.fgts, color: on ? "var(--cat-ferias)" : "var(--border-strong)" },
      ],
    };
  });
  return columnsChart({ columns, format: compact, height: 240, limit: { value: t.needed, label: compact(t.needed) } });
}

function purchasePanel(t) {
  return panel(
    { title: "Como fica a compra", aside: "o maior financiamento que cabe na sua renda" },
    rows([
      ["Preço", money(t.price)],
      ["Entrada (cofrinho e FGTS)", money(t.down)],
      ["ITBI, cartório e registro (só cofrinho)", money(t.costs)],
      ["Financiado", money(t.loan.amount)],
      ["Parcela + seguros", money(t.loan.payment + t.insurance)],
    ]),
    h(
      "p",
      { class: "fine gap-top" },
      `O banco aceita parcela de até 30% da renda bruta (${money(t.gross)}). Cada R$ 10 mil a mais de entrada tira ${money(t.per_10k)} da parcela.`,
    ),
  );
}

function afterPanel(data, t) {
  const after = t.loan.payment + t.insurance + data.condo_after;
  const diff = after - data.housing_now;
  const left = data.saving_now - diff;
  return panel(
    { title: "Seu mês depois de mudar" },
    rows([
      ["Moradia hoje (aluguel + condomínio)", money(data.housing_now)],
      ["Moradia depois (parcela + seguros + condomínio)", money(after)],
      ["Diferença", `+${money(diff)}`],
    ]),
    h(
      "p",
      { class: "fine gap-top" },
      `Num mês comum o Plano guarda ${money(data.saving_now)}. Depois de mudar, sobram ${money(Math.max(left, 0))} para guardar; 13º, férias e banco de horas viram adiantamento do financiamento.`,
    ),
  );
}

function rentPanel(data, t) {
  return panel(
    { title: "Aluguel ou parcela?" },
    rows([
      ["Aluguel de hoje: não volta", money(data.rent_now)],
      ["Juros da 1ª parcela: não volta", money(t.loan.first_interest)],
      ["Da 1ª parcela, vira seu", money(t.loan.first_principal)],
    ]),
    h(
      "p",
      { class: "fine gap-top" },
      `No começo os juros passam do aluguel: o ganho de comprar é que o imóvel fica seu e o aluguel para de subir. Sem adiantar nada, o contrato soma ${money(t.loan.total_interest)} de juros. Para pagar menos: escolher SAC quando a renda permitir e adiantar com FGTS (a cada 2 anos), 13º e banco de horas, sempre reduzindo o prazo.`,
    ),
  );
}
