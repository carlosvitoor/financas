/** Tela Plano de economia: /api/plano/resumo. Um mês por vez: quando mandar para o cofrinho e quanto gastar. */

import { columnsChart } from "/assets/js/core/charts.js";
import { h } from "/assets/js/core/dom.js";
import { compact, competence, dateBr, money, monthShort } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  breakdown,
  dot,
  empty,
  monthNav,
  page,
  pageHead,
  panel,
  pill,
  screen,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

export async function mount(root, { get }) {
  let month = null;
  let last = null; // dados já carregados: trocar de mês não busca de novo
  const view = screen(root, {
    load: () => get("/api/plano/resumo"),
    draw: (data) => {
      last = data;
      const list = data.months.map((m) => m.competence);
      const home = list.includes(data.today.slice(0, 7)) ? data.today.slice(0, 7) : list[0];
      const pick = month && list.includes(month) ? month : home;
      return draw(data, pick, home, {
        refresh: () => view.refresh(),
        go: (m) => {
          month = m;
          view.refresh(last);
        },
      });
    },
  });
  await view.refresh();
  return view;
}

function draw(data, month, home, ctx) {
  const m = data.months.find((x) => x.competence === month);
  return page(
    pageHead({
      eyebrow: "Patrimônio",
      title: "Plano de economia",
      sub: `Até ${competence(data.until).toLowerCase()} · tudo líquido, o que cai na conta`,
      actions: [
        m
          ? monthNav({
              months: data.months.map((x) => x.competence),
              month,
              home,
              label: (c) => competence(c),
              onGo: ctx.go,
            })
          : null,
      ].filter(Boolean),
    }),
    data.problems.length ? alerts(...data.problems.map((p) => alert(p, "warn"))) : null,
    data.configured && m
      ? body(data, m)
      : panel({ title: "Sem plano" }, empty("Informe o dia a dia em config/settings.json (plano.daily).")),
  );
}

function body(data, m) {
  return page(
    tiles(
      tile({
        label: `Guardar em ${competence(m.competence).toLowerCase()}`,
        value: money(m.goal),
        variant: "hero",
        foot: savedText(m),
      }),
      tile({
        label: "Para gastar no dia a dia",
        value: money(m.daily),
        foot: "do salário, no mês inteiro",
      }),
      tile({
        label: `Para o imóvel no fim de ${competence(m.competence).toLowerCase()}`,
        value: m.home_total == null ? "-" : money(m.home_total),
        foot: `cofrinho ${m.savings_end == null ? "não informado" : money(m.savings_end)} + FGTS ${m.fgts_end == null ? "-" : money(m.fgts_end)}`,
      }),
    ),
    h(
      "div",
      { style: "display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:var(--s4)" },
      sendPanel(data, m),
      panel({ title: "Para gastar" }, ...spending(m)),
    ),
    panel(
      { title: "Para onde vai o salário", aside: `${money(m.salary)} líquidos no mês` },
      m.leftover < 0
        ? alert(`O salário não cobre fixas, parcelas e dia a dia neste mês: faltam ${money(-m.leftover)}.`, "warn")
        : null,
      breakdown(
        [
          { id: "fixas", label: "Despesas fixas", value: m.fixed, color: "var(--cat-outros)" },
          { id: "parcelas", label: "Parcelas", value: m.parcels, color: "var(--warn)" },
          { id: "dia", label: "Dia a dia", value: m.daily, color: "var(--cat-ferias)" },
          { id: "guardar", label: "Guardar", value: Math.max(m.leftover, 0), color: "var(--primary)" },
        ],
        money,
      ),
    ),
    panel(
      { title: "Quanto você vai ter para o imóvel", aside: "no fim de cada mês, se seguir o plano" },
      chart(data, m),
      h(
        "ul",
        { class: "legend-list" },
        h("li", {}, dot(null, "var(--primary)"), "Cofrinho"),
        h("li", {}, dot(null, "var(--cat-ferias)"), "FGTS (estimado: 8% do salário por mês + rendimento)"),
      ),
      h(
        "p",
        { class: "fine" },
        "O FGTS só sai para comprar o imóvel (financiamento ou compra à vista pelo SFH). O mês escolhido fica em destaque.",
      ),
    ),
  );
}

function savedText(m) {
  if (m.saved == null) return "o extrato deste mês ainda não chegou";
  const part = m.read_until ? ` (extrato até ${dateBr(m.read_until)})` : "";
  if (m.saved >= m.goal) return `feito: ${money(m.saved)} foram para o cofrinho${part}`;
  return `foram ${money(m.saved)}; faltam ${money(m.goal - m.saved)}${part}`;
}

/** Mês de hoje: a mesma lista do Início (o servidor usa uma regra só). Outros meses: a estimativa do plano. */
function sendPanel(data, m) {
  const current = m.competence === data.today.slice(0, 7);
  const total = m.transfers.reduce((t, x) => t + x.amount, 0);
  return panel(
    { title: "Quando mandar para o cofrinho", aside: current ? "o mesmo do Início" : "estimativa do plano" },
    ...m.transfers.map(transfer),
    current
      ? h(
          "p",
          { class: "fine gap-top" },
          `Somando, ${money(total)} neste mês. O dia a dia (${money(m.daily)}) volta do cofrinho quando a fatura do Nubank vier.`,
        )
      : null,
  );
}

/** Uma ida ao cofrinho: o dia em destaque, de onde vem e quanto. */
function transfer(t) {
  const when = t.status === "hoje" ? pill("hoje", "warn") : t.status === "feito" ? pill("dia passou", "info") : null;
  return h(
    "div",
    {
      style: "display:flex;align-items:center;gap:var(--s3);padding:10px 0;border-bottom:1px solid var(--border)",
    },
    h("b", { style: "min-width:52px;font-size:var(--fs-xl)" }, dateBr(t.day).slice(0, 5)),
    h(
      "div",
      { style: "flex:1" },
      h("div", {}, t.label, " ", when, t.estimate ? pill("estimativa", "projected") : null),
      h(
        "div",
        { class: "fine" },
        t.note ?? (t.label === "Sobra do salário" ? "no dia do adiantamento" : "no dia em que cai"),
      ),
    ),
    h("b", { class: "num" }, money(t.amount)),
  );
}

/** O que dá para gastar no mês: o dia a dia do salário e o saldo do cartão de benefícios, cada um separado. */
function spending(m) {
  const line = (label, value, note) =>
    h(
      "div",
      { style: "padding:8px 0;border-bottom:1px solid var(--border)" },
      h(
        "div",
        { style: "display:flex;justify-content:space-between;gap:var(--s3)" },
        h("span", {}, label),
        h("b", { class: "num" }, money(value)),
      ),
      note ? h("div", { class: "fine" }, note) : null,
    );
  const notes = {
    Refeição: "restaurante, mercado, Best Market e iFood: só neste cartão",
    Mobilidade: "Uber e 99: só neste cartão; acabou, é metrô",
  };
  return [
    line("Dia a dia, do salário", m.daily, "lazer, compras, pix, cabeleireiro, pets, farmácia..."),
    ...m.benefit.map((b) => line(`${b.label}, no cartão de benefícios`, b.amount, notes[b.label])),
    h(
      "p",
      { class: "fine gap-top" },
      "Uber, 99, iFood e Best Market: primeiro no benefício. Acabou, vão no Nubank, dentro do dia a dia.",
    ),
  ];
}

/** Um gráfico só: cofrinho + FGTS no fim de cada mês, com o mês escolhido em destaque. */
function chart(data, m) {
  const columns = data.months.map((x) => {
    const on = x.competence === m.competence;
    return {
      label: monthShort(x.competence) + (x.competence.endsWith("-01") ? `/${x.competence.slice(2, 4)}` : ""),
      title: `${competence(x.competence)}: ${money(x.home_total ?? 0)} (cofrinho ${money(x.savings_end ?? 0)} + FGTS ${money(x.fgts_end ?? 0)}) · guardar no mês ${money(x.goal)}`,
      valueLabel: compact(x.home_total ?? 0),
      segments: [
        { id: "cofrinho", value: x.savings_end ?? 0, color: on ? "var(--primary)" : "var(--primary-soft)" },
        { id: "fgts", value: x.fgts_end ?? 0, color: on ? "var(--cat-ferias)" : "var(--border-strong)" },
      ],
    };
  });
  return columnsChart({ columns, format: compact, height: 240 });
}
