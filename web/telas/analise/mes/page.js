/**
 * Visão geral · Mês atual (/api/mes): só o que é deste mês, contado pela data de hoje.
 * O que passou da data conta como feito (estimado) até o extrato chegar; o resto é previsto.
 * Clicar num dia do calendário só troca o detalhe ao lado (a tela não recarrega).
 */

import { h } from "/assets/js/core/dom.js";
import { money } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  disclosure,
  insights,
  page,
  pageHead,
  panel,
  pill,
  screen,
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const WEEK = ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"];
const MONTHS = [
  "janeiro",
  "fevereiro",
  "março",
  "abril",
  "maio",
  "junho",
  "julho",
  "agosto",
  "setembro",
  "outubro",
  "novembro",
  "dezembro",
];
const STATUS = {
  confirmado: ["no extrato", "ok"],
  estimado: ["já passou", "ok"],
  previsto: ["previsto", "projected"],
  "pelo menos": ["pelo menos", "warn"],
};
const HAPPENED = ["confirmado", "estimado"];
const ddmm = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
const weekday = (iso) => WEEK[new Date(`${iso}T12:00:00`).getDay()].toLowerCase();
const signed = (e) => (e.direction === "entrada" ? `+${money(e.amount)}` : `−${money(e.amount)}`);
const tone = (value) => (value < 0 ? "loss" : "");

export async function mount(root, { get }) {
  const view = screen(root, {
    load: () => get("/api/mes/resumo"),
    draw: (data) => draw(data, () => view.refresh()),
    auto: false, // recarregar sozinho jogaria a página para o topo
  });
  await view.refresh();
  return view;
}

function draw(data, refresh) {
  const balance = new Map(data.balance.map((b) => [b.day, b.balance]));
  const month = `${MONTHS[Number(data.first.slice(5, 7)) - 1]} de ${data.first.slice(0, 4)}`;
  const stale = data.statement_until && data.statement_until < data.today;
  return page(
    pageHead({
      eyebrow: "Mês atual",
      title: month[0].toUpperCase() + month.slice(1),
      sub: stale
        ? `Hoje, ${ddmm(data.today)}. O extrato vai até ${ddmm(data.statement_until)}: o que venceu depois disso conta como pago pela data, até o extrato chegar.`
        : `Hoje, ${ddmm(data.today)}.`,
      actions: [stamp(), button("Atualizar", refresh)],
    }),
    alerts(...data.warnings.map((w) => alert(w, "warn"))),
    summaryTiles(data),
    data.insights.length ? panel({ title: "Para ficar de olho" }, insights(data.insights)) : null,
    monthPanel(data, balance),
    billsPanel(data),
  );
}

// ---- números do topo -----------------------------------------------------------------------

function namesOf(events) {
  const names = events.map((e) => `${isPay(e) ? payName(e) : e.label} ${ddmm(e.day)}`);
  return names.length > 3 ? `${names.slice(0, 3).join(" · ")} e mais ${names.length - 3}` : names.join(" · ");
}

function summaryTiles(data) {
  const coming = (dir) => data.events.filter((e) => e.direction === dir && !HAPPENED.includes(e.status));
  const incoming = coming("entrada");
  const outgoing = coming("saida");
  return tiles(
    tile({
      label: "Saldo hoje",
      value: data.today_balance == null ? "-" : h("span", {}, money(data.today_balance)),
      variant: "hero",
      foot:
        data.start_balance == null
          ? "sem extrato da conta"
          : `começou o mês com ${money(data.start_balance)} · já entrou ${money(data.came_in)}, já saiu ${money(data.went_out)}`,
    }),
    tile({
      label: "Ainda entra até o fim do mês",
      value: h("span", { class: "pos" }, money(data.to_come_in)),
      foot: incoming.length ? namesOf(incoming) : "nada previsto",
    }),
    tile({
      label: "Ainda sai até o fim do mês",
      value: h("span", { class: "loss" }, money(data.to_go_out)),
      foot: outgoing.length ? namesOf(outgoing) : "nada previsto",
    }),
    tile({
      label: `Saldo em ${ddmm(data.last)}`,
      value: data.end_balance == null ? "-" : h("span", { class: tone(data.end_balance) }, money(data.end_balance)),
      foot:
        data.lowest != null && data.lowest < 0
          ? `pior dia ${ddmm(data.lowest_day)}: ${money(data.lowest)}`
          : "sem dia negativo daqui para frente",
    }),
  );
}

// ---- calendário + dia aberto -------------------------------------------------------------

function eventsByDay(data) {
  const days = new Map();
  for (const e of data.events) {
    if (!days.has(e.day)) days.set(e.day, []);
    days.get(e.day).push(e);
  }
  return days;
}

function monthPanel(data, balance) {
  const days = eventsByDay(data);
  const detail = h("div", { class: "day-detail" });
  const cells = new Map();
  const open = (iso) => {
    for (const [d, cell] of cells) cell.classList.toggle("cal-day--open", d === iso);
    detail.replaceChildren(...dayDetail(iso, days.get(iso) ?? [], balance.get(iso), data));
  };
  const first = new Date(`${data.first}T12:00:00`);
  const lastDay = Number(data.last.slice(8, 10));
  const grid = [...WEEK.map((w) => h("div", { class: "cal-head" }, w))];
  for (let i = 0; i < first.getDay(); i++) grid.push(h("div", { class: "cal-day cal-day--blank" }));
  for (let n = 1; n <= lastDay; n++) {
    const iso = `${data.first.slice(0, 8)}${String(n).padStart(2, "0")}`;
    const cell = dayCell(n, iso, days.get(iso) ?? [], balance.get(iso), data);
    cell.addEventListener("click", () => open(iso));
    cells.set(iso, cell);
    grid.push(cell);
  }
  open(data.today >= data.first && data.today <= data.last ? data.today : data.first);
  return panel(
    { title: "Contas no calendário", aside: "clique num dia para ver o que vence nele" },
    h(
      "div",
      { class: "month-layout" },
      h(
        "div",
        {},
        h("div", { class: "calendar" }, ...grid),
        h(
          "p",
          { class: "fine" },
          "Em cada dia, as contas que vencem nele: riscada já foi paga (ou passou da data). Fundo rosado: a conta corrente fica negativa nesse dia.",
        ),
      ),
      detail,
    ),
  );
}

const MAX_IN_CELL = 2;
const isPay = (e) => e.direction === "entrada" && (e.kind !== "conta" || /sal[aá]rio/i.test(e.label));
const PAY_NAMES = { 13: "13º salário", banco_horas: "Hora extra", plr: "PLR", ferias: "Férias" };
/** Nome curto do que cai na conta: adiantamento, pagamento (folha), 13º, PLR, férias, hora extra. */
const payName = (e) => {
  if (PAY_NAMES[e.kind]) return PAY_NAMES[e.kind];
  if (/adiant/i.test(`${e.label} ${e.detail}`)) return "Adiantamento";
  if (e.kind === "conta" && Number(e.day.slice(8, 10)) <= 20) return "Adiantamento"; // anunciado pelo banco no dia 15
  return "Pagamento";
};

function dayCell(n, iso, items, bal, data) {
  const bills = items.filter((e) => e.bill);
  const pay = items.filter(isPay);
  const classes = [
    "cal-day",
    iso === data.today ? "cal-day--today" : "",
    iso < data.today ? "cal-day--past" : "",
    bal != null && bal < 0 ? "cal-day--red" : "",
  ];
  return h(
    "button",
    {
      type: "button",
      class: classes.filter(Boolean).join(" "),
      "aria-label": `Dia ${n}${bills.length ? `: ${bills.map((e) => e.label).join(", ")}` : ""}`,
    },
    h("span", { class: "cal-num" }, String(n)),
    ...bills
      .slice(0, MAX_IN_CELL)
      .map((e) =>
        h(
          "span",
          { class: `cal-bill${HAPPENED.includes(e.status) ? " cal-bill--done" : ""}`, title: e.label },
          e.label,
        ),
      ),
    bills.length > MAX_IN_CELL ? h("span", { class: "cal-more" }, `+${bills.length - MAX_IN_CELL}`) : null,
    ...pay.map((e) => h("span", { class: "cal-pay", title: e.label }, payName(e))),
  );
}

function eventRow(e) {
  const [text, variant] = STATUS[e.status] ?? [e.status];
  return h(
    "li",
    { class: "day-item" },
    h("div", {}, h("div", {}, e.label), h("div", { class: "fine" }, [e.detail, null].filter(Boolean).join(""))),
    h(
      "div",
      { class: "day-item-end" },
      h("b", { class: e.direction === "entrada" ? "pos" : "loss" }, signed(e)),
      pill(text, variant),
    ),
  );
}

function dayDetail(iso, items, bal, data) {
  const head = h(
    "div",
    { class: "day-head" },
    h("b", {}, `${weekday(iso)}, ${ddmm(iso)}${iso === data.today ? " · hoje" : ""}`),
    bal != null ? h("span", { class: tone(bal) }, `saldo no fim do dia ${money(bal)}`) : null,
  );
  const bills = items.filter((e) => e.bill);
  const pay = items.filter(isPay);
  const next = data.events.filter((e) => e.bill && e.day > iso && !HAPPENED.includes(e.status)).slice(0, 3);
  return [
    head,
    bills.length
      ? h("ul", { class: "day-list" }, ...bills.map(eventRow))
      : h("p", { class: "empty" }, "Nenhuma conta vence neste dia."),
    pay.length
      ? h(
          "p",
          { class: "fine" },
          `Neste dia cai na conta: ${pay.map((e) => `${payName(e)} (${money(e.amount)})`).join(", ")}.`,
        )
      : null,
    next.length
      ? h(
          "div",
          { class: "day-next" },
          h("div", { class: "fine" }, "Próximas contas:"),
          h("ul", { class: "day-list" }, ...next.map((e) => eventRow({ ...e, label: `${ddmm(e.day)} · ${e.label}` }))),
        )
      : null,
  ];
}

// ---- contas do mês -----------------------------------------------------------------------

function billsPanel(data) {
  const bills = data.events.filter((e) => e.bill);
  const done = bills.filter((e) => HAPPENED.includes(e.status));
  const open = bills.filter((e) => !HAPPENED.includes(e.status));
  const sum = (list) => list.reduce((s, e) => s + e.amount, 0);
  const row = (e) => {
    const paid = HAPPENED.includes(e.status);
    const state =
      e.status === "confirmado" ? "paga" : e.status === "estimado" ? `venceu ${ddmm(e.day)}` : `vence ${ddmm(e.day)}`;
    return h(
      "li",
      { class: `bill${paid ? " bill--paid" : ""}` },
      h("span", { class: "bill-check", "aria-hidden": "true" }, paid ? "✓" : ""),
      h("div", { class: "bill-name" }, h("div", {}, e.label), h("div", { class: "fine" }, e.detail)),
      h("span", { class: "muted" }, state),
      h("b", {}, `${e.status === "pelo menos" ? "≥ " : ""}${money(e.amount)}`),
    );
  };
  return panel(
    {
      title: "Contas do mês",
      aside: `${done.length} de ${bills.length} pagas · faltam ${money(sum(open))}`,
    },
    h("ul", { class: "bills" }, ...open.map(row)),
    done.length
      ? disclosure({ title: `Já pagas (${money(sum(done))})` }, h("ul", { class: "bills" }, ...done.map(row)))
      : null,
    data.card_subscriptions
      ? h("p", { class: "fine" }, `Mais ${data.card_subscriptions} despesas fixas no cartão, já dentro das faturas.`)
      : null,
  );
}
