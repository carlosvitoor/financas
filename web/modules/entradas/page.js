/** Entradas · Resumo mensal: entrada líquida mês a mês somando todas as fontes (/api/entradas). */

import { columnsChart } from "/assets/js/core/charts.js";
import { h } from "/assets/js/core/dom.js";
import { compact, competence, dateBr, money, monthShort, percent } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  breakdown,
  button,
  chip,
  chips,
  dataTable,
  disclosure,
  page,
  pageHead,
  panel,
  pill,
  progress,
  projectedPill,
  screen,
  segmented,
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

// Tela de detalhe mais específica que a da fonte (o banco de horas vem do Salário, mas tem tela própria).
const LINKS = { banco_horas: "#/banco-horas" };
const link = (s) => LINKS[s.id] ?? s.href;
// Categorias conhecidas têm cor própria; uma fonte nova ganha uma cor estável da paleta.
const KNOWN = ["salario", "banco_horas", "13", "ferias", "plr", "mercado_livre"];
const color = (id) =>
  KNOWN.includes(id) ? `var(--cat-${id})` : `var(--exp-${([...id].reduce((s, c) => s + c.charCodeAt(0), 0) % 12) + 1})`;

export async function mount(root, { get }) {
  let year = null;
  const view = screen(root, {
    load: () => get(`/api/entradas/resumo${year ? `?ano=${year}` : ""}`),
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

const monthTotal = (m) => m.actual + m.projected;
const sourceValue = (m, id) => (m.values[id] ?? 0) + (m.projected_values[id] ?? 0);

function draw(data, ctx) {
  const isCurrent = data.year === Number(data.today.slice(0, 4));
  const k = data.kpis;
  return page(
    pageHead({
      eyebrow: "Entradas",
      title: `Entrada líquida de ${data.year}`,
      sub: `Tudo o que entra na conta, já líquido: ${data.sources.map((s) => s.label).join(", ") || "nenhuma fonte ainda"}`,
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
        label: isCurrent ? `Entrada prevista em ${data.year}` : `Entrada em ${data.year}`,
        value: money(k.total),
        variant: "hero",
        extra: isCurrent ? progress([{ value: k.received }], k.total) : null,
        foot: isCurrent ? `${percent((k.received / (k.total || 1)) * 100)} já entrou` : "líquido, todas as fontes",
      }),
      tile({ label: "Já entrou", value: money(k.received), foot: isCurrent ? `até ${dateBr(data.today)}` : "no ano" }),
      tile({
        label: "Média por mês",
        value: money(k.monthly_avg),
        foot: k.best_month ? `melhor mês: ${competence(k.best_month.month)} (${money(k.best_month.total)})` : "",
      }),
      tile({
        label: isCurrent ? "A entrar até 31/12" : "Além do salário",
        value: isCurrent
          ? h("span", { class: k.to_receive ? "pos" : "" }, money(k.to_receive))
          : k.extra_share_pct != null
            ? percent(k.extra_share_pct, 1)
            : "-",
        foot: isCurrent
          ? k.extra_share_pct != null
            ? `${percent(k.extra_share_pct, 1)} do ano vem além do salário fixo`
            : ""
          : data.sources
              .filter((s) => s.id !== "salario")
              .map((s) => s.label)
              .join(", "),
      }),
    ),
    panel(
      { title: "Entrada por mês", aside: isCurrent ? "colunas claras são previsão" : "" },
      columnsChart({ columns: columns(data), format: compact }),
      chips(
        ...data.sources.map((s) => chip(null, s.label, { color: color(s.id) })),
        data.sources.some((s) => s.projected) ? chip(null, "previsto", { ghost: true }) : null,
      ),
    ),
    h(
      "div",
      { class: "cols" },
      panel({ title: "Mês a mês", aside: "valores líquidos" }, monthTable(data)),
      h(
        "div",
        { class: "stack" },
        panel(
          { title: "De onde vem", aside: money(k.total) },
          breakdown(
            data.sources.map((s) => ({
              id: s.id,
              label: s.label,
              value: s.actual + s.projected,
              href: link(s),
              color: color(s.id),
            })),
            money,
          ),
        ),
        panel(
          { title: "Por fonte", aside: "real + previsto" },
          dataTable(
            [
              { title: "Fonte", render: (s) => h("a", { href: link(s), class: "plain-link" }, s.label) },
              { title: "Real", num: true, render: (s) => money(s.actual) },
              {
                title: "Previsto",
                num: true,
                render: (s) => (s.projected ? money(s.projected) : "-"),
                muted: () => true,
              },
            ],
            data.sources,
          ),
        ),
      ),
    ),
    disclosure(
      { title: "O que entra nessa conta" },
      h(
        "ul",
        { class: "fine" },
        ...data.notes.map((n) => h("li", {}, n)),
        h("li", {}, "FGTS não entra: não é dinheiro disponível na conta. Ele aparece em Patrimônio."),
      ),
    ),
  );
}

function columns(data) {
  const current = data.today.slice(0, 7);
  return data.months.map((m) => ({
    label: monthShort(m.month),
    current: m.month === current,
    segments: data.sources.flatMap((s) => [
      { color: color(s.id), value: Math.max(m.values[s.id] ?? 0, 0) },
      { color: color(s.id), value: Math.max(m.projected_values[s.id] ?? 0, 0), projected: true },
    ]),
    title: [
      `${competence(m.month)}: ${money(monthTotal(m))}${m.projected ? " (com previsão)" : ""}`,
      ...data.sources.filter((s) => sourceValue(m, s.id)).map((s) => `${s.label}: ${money(sourceValue(m, s.id))}`),
    ].join("\n"),
  }));
}

function monthTable(data) {
  const extras = data.sources.filter((s) => s.id !== "salario");
  const extraOf = (m) => extras.reduce((sum, s) => sum + sourceValue(m, s.id), 0);
  const status = (m) =>
    m.projected && m.actual
      ? pill("parcial", "info")
      : m.projected
        ? projectedPill()
        : m.actual
          ? pill("real", "ok")
          : null;
  const rows = data.months.filter((m) => monthTotal(m) !== 0);
  const total = rows.reduce(
    (acc, m) => ({
      salary: acc.salary + sourceValue(m, "salario"),
      extra: acc.extra + extraOf(m),
      all: acc.all + monthTotal(m),
    }),
    { salary: 0, extra: 0, all: 0 },
  );
  return dataTable(
    [
      { title: "Mês", render: (m) => (m.footer ? "Total" : [competence(m.month), " ", status(m)]) },
      { title: "Salário", num: true, render: (m) => money(m.footer ? total.salary : sourceValue(m, "salario")) },
      { title: "Extras", num: true, render: (m) => money(m.footer ? total.extra : extraOf(m)), muted: () => true },
      { title: "Total", num: true, strong: true, render: (m) => money(m.footer ? total.all : monthTotal(m)) },
    ],
    rows,
    { footer: { footer: true }, emptyText: "Nenhuma entrada neste ano." },
  );
}
