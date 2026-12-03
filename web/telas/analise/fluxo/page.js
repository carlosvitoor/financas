/**
 * Visão geral · Entradas x Saídas: base no extrato da conta (o que de fato entrou e saiu), conferida com
 * holerites e faturas; nos meses sem extrato, as previsões de cada fonte (/api/fluxo).
 */

import { columnsChart } from "/assets/js/core/charts.js";
import { h } from "/assets/js/core/dom.js";
import { compact, competence, dateBr, money, monthShort, percent } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  chip,
  chips,
  dataTable,
  disclosure,
  fine,
  insights,
  page,
  pageHead,
  panel,
  pill,
  progress,
  screen,
  segmented,
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const IN = ["var(--ok)", "var(--cat-mercado_livre)", "var(--cat-ferias)", "var(--cat-salario)"];
const OUT = ["var(--danger)", "var(--cat-banco_horas)", "var(--cat-plr)", "var(--cat-13)"];

export async function mount(root, { get }) {
  let year = null;
  const view = screen(root, {
    load: () => get(`/api/fluxo/resumo${year ? `?ano=${year}` : ""}`),
    draw: (data) => {
      year = data.year;
      return draw(data, {
        refresh: () => view.refresh(),
        setYear: (y) => {
          year = y;
          view.refresh();
        },
      });
    },
  });
  await view.refresh();
  return view;
}

function draw(data, ctx) {
  const ins = data.sources.filter((s) => s.direction === "entrada");
  const outs = data.sources.filter((s) => s.direction === "saida");
  const color = (s) => (s.direction === "entrada" ? IN[ins.indexOf(s) % IN.length] : OUT[outs.indexOf(s) % OUT.length]);
  const k = data.kpis;
  const current = data.today.slice(0, 7);
  return page(
    pageHead({
      eyebrow: "Visão geral",
      title: `Entradas x Saídas de ${data.year}`,
      sub: data.balance
        ? `Pelo extrato da conta até ${dateBr(data.balance.closing_day)} (o que de fato entrou e saiu) · depois, previsão`
        : "Junta automaticamente todas as fontes de entrada e de saída · valores líquidos",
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
    tiles(
      tile({
        label: `Saldo de ${data.year}`,
        value: money(k.saldo),
        variant: "hero",
        foot: k.savings_pct != null ? `${percent(k.savings_pct, 1)} do que entrou` : "",
      }),
      tile({
        label: "Entradas",
        value: h("span", { class: "pos" }, money(k.entradas)),
        foot: ins.map((s) => s.label).join(" + "),
      }),
      tile({
        label: "Saídas",
        value: h("span", { class: "loss" }, money(k.saidas)),
        foot: outs.map((s) => s.label).join(" + ") || "nenhuma fonte ainda",
      }),
      tile({
        label: "Meses no vermelho",
        value: String(k.negative_months),
        foot: k.worst ? `pior: ${competence(k.worst.month)} (${money(k.worst.saldo)})` : "",
      }),
    ),
    data.balance ? balancePanel(data.balance) : null,
    panel({ title: "O que o ano diz" }, insights(data.insights)),
    wherePanel(data),
    panel(
      {
        title: "Mês a mês",
        aside: "esquerda = entradas, direita = saídas · número = saldo do mês · hachuradas são previsão",
      },
      columnsChart({
        columns: data.months.map((m) => {
          const stack = (list) =>
            list.flatMap((s) => [
              { color: color(s), value: Math.max((m.by_source[s.id] ?? 0) - (m.projected_by_source[s.id] ?? 0), 0) },
              { color: color(s), value: m.projected_by_source[s.id] ?? 0, projected: true },
            ]);
          const has = m.entradas || m.saidas;
          return {
            label: monthShort(m.month),
            current: m.month === current,
            bars: [{ segments: stack(ins) }, { segments: stack(outs) }],
            valueLabel: has ? `${m.saldo >= 0 ? "+" : "−"}${compact(Math.abs(m.saldo))}` : "",
            valueColor: m.saldo >= 0 ? "var(--ok)" : "var(--danger)",
            title: [
              `${competence(m.month)}`,
              `Entradas: ${money(m.entradas)}`,
              `Saídas: ${money(m.saidas)}`,
              `Saldo: ${money(m.saldo)}`,
              ...data.sources.filter((s) => m.by_source[s.id]).map((s) => `${s.label}: ${money(m.by_source[s.id])}`),
            ].join("\n"),
          };
        }),
        format: compact,
      }),
      chips(
        ...data.sources.map((s) =>
          chip(null, `${s.label} (${s.direction === "entrada" ? "entrada" : "saída"})`, { color: color(s) }),
        ),
      ),
    ),
    panel(
      { title: "Tabela mês a mês" },
      dataTable(
        [
          {
            title: "Mês",
            render: (m) => [
              competence(m.month),
              " ",
              data.cash_months.includes(m.month) ? pill("extrato", "ok") : null,
              m.entradas_projected || m.saidas_projected ? pill("previsão", "projected") : null,
            ],
          },
          ...data.sources.map((s) => ({
            title: s.label,
            num: true,
            render: (m) => (m.by_source[s.id] ? money(m.by_source[s.id]) : "-"),
            muted: () => true,
          })),
          {
            title: "Saldo",
            num: true,
            strong: true,
            render: (m) => h("span", { class: m.saldo < 0 ? "loss" : "pos" }, money(m.saldo)),
          },
          { title: "Acumulado", num: true, render: (m) => money(m.acumulado) },
        ],
        data.months.filter((m) => m.entradas || m.saidas),
      ),
    ),
    data.checks.length ? checksPanel(data.checks) : null,
    disclosure(
      { title: "Como cada fonte é contada" },
      h("ul", { class: "fine" }, ...data.notes.map((n) => h("li", {}, n))),
    ),
  );
}

/** Saldo inicial + entradas - saídas + fora da conta = saldo final do extrato. */
function balancePanel(b) {
  const line = (label, value, cls) => [label, h("span", { class: cls ?? "" }, money(value))];
  return panel(
    {
      title: "Saldo da conta",
      aside: b.ok ? pill("bate com o extrato", "ok") : pill("não bate: veja os avisos", "warn"),
    },
    dataTable(
      [
        { title: "", render: (r) => r[0] },
        { title: "Valor", num: true, strong: true, render: (r) => r[1] },
      ],
      [
        line(`Saldo em ${dateBr(b.opening_day)}`, b.opening),
        line("+ Entradas", b.entradas, "pos"),
        line("− Saídas", -b.saidas, "loss"),
        line("± Fora da conta (investimentos, consórcio, empréstimo...)", b.outside),
        line(`= Saldo em ${dateBr(b.closing_day)}`, b.expected),
        line("Saldo no extrato", b.closing),
      ],
    ),
    disclosure(
      { title: "O que ficou fora da conta", aside: "mexe no saldo, mas não é entrada nem saída" },
      dataTable(
        [
          { title: "Por quê", render: (r) => r.reason },
          {
            title: "Líquido",
            num: true,
            render: (r) => h("span", { class: r.value < 0 ? "loss" : "pos" }, money(r.value)),
          },
        ],
        b.reasons.filter((r) => r.value),
      ),
    ),
  );
}

/** Cada fonte que o extrato mostra, conferida com o próprio documento (holerite, fatura, planilha). */
function checksPanel(checks) {
  return panel(
    { title: "Conferência com holerites e faturas", aside: "nos meses com extrato" },
    dataTable(
      [
        { title: "Fonte", render: (c) => [c.label, h("div", { class: "fine" }, `comparado com ${c.compared_with}`)] },
        { title: "No extrato", num: true, strong: true, render: (c) => money(c.by_statement) },
        { title: "Na fonte", num: true, render: (c) => money(c.by_source) },
        {
          title: "Diferença",
          num: true,
          render: (c) => (c.ok ? pill("bate", "ok") : h("span", { class: "delta-up" }, money(c.difference))),
        },
      ],
      checks,
    ),
    ...checks.filter((c) => !c.ok && c.note).map((c) => fine(`${c.label}: ${c.note}`)),
    disclosure({ title: "Mês a mês" }, () =>
      h(
        "div",
        {},
        dataTable(
          [
            { title: "Mês", render: (r) => competence(r.month) },
            ...checks.map((c) => ({
              title: c.label,
              num: true,
              render: (r) => {
                const m = c.months.find((x) => x.month === r.month);
                if (!m) return "-";
                const same = Math.abs(m.statement - m.source) < 0.01;
                return same
                  ? money(m.statement)
                  : h(
                      "span",
                      { title: `extrato ${money(m.statement)} · fonte ${money(m.source)}` },
                      money(m.statement),
                      h("span", { class: "fine" }, ` (${money(m.source)})`),
                    );
              },
            })),
          ],
          [...new Set(checks.flatMap((c) => c.months.map((m) => m.month)))].sort().map((month) => ({ month })),
        ),
        fine("Valor do extrato; entre parênteses, o da fonte quando é diferente."),
      ),
    ),
  );
}

/** Para onde vai o dinheiro: por grupo (Moradia, Locomoção...), com as categorias de cada grupo. */
function wherePanel(data) {
  const cats = data.saida_categories;
  if (!cats.length) return null;
  const months = Math.max(data.cash_months.length, 1);
  const groups = new Map();
  for (const c of cats) {
    const g = c.group || c.label;
    if (!groups.has(g)) groups.set(g, { label: g, value: 0, cats: [] });
    groups.get(g).value += c.value;
    groups.get(g).cats.push(c);
  }
  const sorted = [...groups.values()].sort((a, b) => b.value - a.value);
  let extra = 0;
  const color = (label) => (label === "Sem categoria" ? "var(--cat-outros)" : `var(--exp-${(extra++ % 12) + 1})`);
  const colored = sorted.map((g) => ({ ...g, color: color(g.label) }));
  const total = cats.reduce((s, c) => s + c.value, 0);
  const unknown = cats
    .filter((c) => c.label === "Sem categoria" || c.label === "Pix para pessoas")
    .reduce((s, c) => s + c.value, 0);
  return panel(
    { title: "Para onde vai o dinheiro", aside: `${data.year} · por grupo · compras dos cartões + conta corrente` },
    progress(
      colored.map((g) => ({ value: g.value, color: g.color })),
      total,
      { split: true },
    ),
    dataTable(
      [
        {
          title: "Grupo",
          render: (g) => [
            h("i", { class: "dot", style: `--c:${g.color}` }),
            " ",
            h("b", {}, g.label),
            h(
              "div",
              { class: "fine" },
              g.cats
                .slice(0, 5)
                .map((c) => `${c.label} ${compact(c.value)}`)
                .join(" · ") + (g.cats.length > 5 ? " · ..." : ""),
            ),
          ],
        },
        { title: "No ano", num: true, strong: true, render: (g) => money(g.value) },
        { title: "Por mês", num: true, render: (g) => money(g.value / months), muted: () => true },
        { title: "%", num: true, render: (g) => percent((g.value / total) * 100), muted: () => true },
      ],
      colored,
    ),
    unknown / total > 0.1
      ? fine(
          `${percent((unknown / total) * 100)} das saídas estão em "Sem categoria" ou "Pix para pessoas". Classifique em Categorias, Cartões ou Conta corrente para esta visão ficar mais precisa.`,
        )
      : null,
  );
}
