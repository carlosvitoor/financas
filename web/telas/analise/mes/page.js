/**
 * Visão geral · Mês a mês (/api/mes?mes=AAAA-MM): um mês de cada vez, passando com ‹ ›.
 * Mês atual: o que passou da data conta como feito (estimado) até o extrato chegar; o resto é previsto.
 * Mês que já passou: o que aconteceu, com o saldo dia a dia (a "foto" do mês).
 * Mês que ainda vai chegar: só o que já está contratado, sem saldo (compras novas no cartão não se sabem).
 * Clicar num dia do calendário só troca o detalhe ao lado (a tela não recarrega).
 */

import { h } from "/assets/js/core/dom.js";
import { money } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  cached,
  dataTable,
  disclosure,
  monthNav,
  page,
  pageHead,
  panel,
  pill,
  screen,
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
const AHEAD = 6; // meses no quadro, contando o de hoje
const HAPPENED = ["confirmado", "estimado"];
const ddmm = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
const weekday = (iso) => WEEK[new Date(`${iso}T12:00:00`).getDay()].toLowerCase();
const signed = (e) => (e.direction === "entrada" ? `+${money(e.amount)}` : `−${money(e.amount)}`);
const tone = (value) => (value < 0 ? "loss" : "");

export async function mount(root, { get, path = [] }) {
  const ui = { month: /^\d{4}-\d{2}$/.test(path[0] ?? "") ? path[0] : null }; // #/mes/AAAA-MM abre direto no mês
  // mês -> resposta: trocar de mês não espera o servidor nem pisca
  const cache = cached((month) => get(`/api/mes/resumo${month ? `?mes=${month}` : ""}`));
  const fetchMonth = (month) => cache.get(month ?? "");
  const prefetch = (data) => {
    const i = data.months.indexOf(data.month);
    for (const m of [data.months[i - 1], data.months[i + 1]]) if (m) cache.warm(m);
  };
  const go = async (month) => {
    ui.month = month;
    history.replaceState(null, "", `#/mes/${month}`); // o link continua apontando para o mês aberto
    view.refresh(await fetchMonth(month));
  };
  const reload = () => {
    cache.clear();
    view.refresh();
  };
  const view = screen(root, {
    load: async () => {
      const data = await fetchMonth(ui.month);
      const ahead = data.months.filter((m) => m >= data.today.slice(0, 7)).slice(0, AHEAD);
      ui.ahead = await Promise.all(ahead.map(fetchMonth)); // o quadro dos próximos meses
      return data;
    },
    draw: (data) => {
      prefetch(data);
      return draw(data, reload, go, ui.ahead);
    },
    auto: false, // recarregar sozinho jogaria a página para o topo
  });
  await view.refresh();
  return view;
}

const monthName = (key) => `${MONTHS[Number(key.slice(5, 7)) - 1]} de ${key.slice(0, 4)}`;
const capital = (text) => text[0].toUpperCase() + text.slice(1);

function subtitle(data) {
  const current = data.today.slice(0, 7);
  if (data.future) {
    return "Mês que ainda vai chegar: só o que já está contratado (salário, contas fixas, parcelas e assinaturas). Compras novas no cartão ainda não entram.";
  }
  if (data.month < current) return "Mês fechado: o que entrou e saiu, pelo extrato.";
  const stale = data.statement_until && data.statement_until < data.today;
  return stale
    ? `Hoje, ${ddmm(data.today)}. O extrato vai até ${ddmm(data.statement_until)}: o que venceu depois disso conta como pago pela data, até o extrato chegar.`
    : `Hoje, ${ddmm(data.today)}.`;
}

function draw(data, _refresh, go, ahead) {
  const balance = new Map(data.balance.map((b) => [b.day, b.balance]));
  const current = data.today.slice(0, 7);
  return page(
    monthNav({
      months: data.months,
      month: data.month,
      home: data.today.slice(0, 7),
      label: (m) => capital(monthName(m)),
      onGo: go,
    }),
    pageHead({
      title: "",
      sub: subtitle(data),
      actions: [],
    }),
    alerts(...data.warnings.map((w) => alert(w, "warn"))),
    data.future ? futureTiles(data) : data.month < current ? pastTiles(data) : summaryTiles(data),
    data.month === current ? movesPanel(data) : null,
    data.future ? aheadMoves(data) : null,
    aheadPanel(ahead, data.month, go),
    monthPanel(data, balance),
    billsPanel(data),
  );
}

// ---- números do topo -----------------------------------------------------------------------

function namesOf(events) {
  const names = events.map((e) => `${isPay(e) ? payName(e) : e.label} ${ddmm(e.day)}`);
  return names.length > 3 ? `${names.slice(0, 3).join(" · ")} e mais ${names.length - 3}` : names.join(" · ");
}

/** Primeiro dia, de hoje em diante, em que falta dinheiro na conta (o resgate tem que cair antes). */
const _firstRed = (data) => data.balance.find((b) => b.day >= data.today && b.balance < 0)?.day ?? data.lowest_day;

/** Mês que ainda vai chegar: sem saldo; só o que já se sabe que entra e sai. */
function futureTiles(data) {
  const { coming: ins, leaving: outs, total } = monthNumbers(data);
  const bills = outs.filter((e) => e.kind === "fatura");
  const card = bills.reduce((sum, e) => sum + e.amount, 0);
  const free = total(ins) - total(outs);
  return tiles(
    tile({
      label: "Sobra do que já está contratado",
      value: h("span", { class: tone(free) }, money(free)),
      variant: "hero",
      foot: "o que entra menos o que já se sabe que vai sair",
    }),
    tile({
      label: "Entra no mês",
      value: h("span", { class: "pos" }, money(total(ins))),
      foot: ins.length ? namesOf(ins) : "nada previsto",
    }),
    tile({
      label: "Contas fixas",
      value: h("span", { class: "loss" }, money(total(outs) - card)),
      foot: outs.length > bills.length ? namesOf(outs.filter((e) => e.kind !== "fatura")) : "nada previsto",
    }),
    tile({
      label: "Cartão já comprometido",
      value: h("span", { class: "loss" }, money(card)),
      foot: bills.length ? "parcelas já compradas e assinaturas" : "nada no cartão",
    }),
  );
}

/** Mês que já passou: a foto do mês, do saldo do começo ao do fim. */
function pastTiles(data) {
  const net = data.came_in - data.went_out;
  return tiles(
    tile({
      label: `Saldo em ${ddmm(data.last)}`,
      value: data.end_balance == null ? "-" : h("span", { class: tone(data.end_balance) }, money(data.end_balance)),
      variant: "hero",
      foot: data.start_balance == null ? "sem extrato da conta" : `começou o mês com ${money(data.start_balance)}`,
    }),
    tile({ label: "Entrou", value: h("span", { class: "pos" }, money(data.came_in)) }),
    tile({ label: "Saiu", value: h("span", { class: "loss" }, money(data.went_out)) }),
    tile({
      label: "Resultado do mês",
      value: h("span", { class: tone(net) }, money(net)),
      foot: net < 0 ? "saiu mais do que entrou" : "entrou mais do que saiu",
    }),
  );
}

/** O mês de hoje em números: o que já aconteceu, o que falta e como termina. O cadastro da Revenda não entra. */
function monthNumbers(data) {
  const outside = data.events.filter((e) => e.kind === "revenda");
  const events = data.events.filter((e) => e.kind !== "revenda");
  const value = (e) => (e.direction === "entrada" ? e.amount : -e.amount);
  const total = (list) => list.reduce((sum, e) => sum + e.amount, 0);
  const pick = (dir, done) => events.filter((e) => e.direction === dir && HAPPENED.includes(e.status) === done);
  const [came, went, coming, leaving] = [
    pick("entrada", true),
    pick("saida", true),
    pick("entrada", false),
    pick("saida", false),
  ];
  const now =
    data.today_balance == null
      ? null
      : data.today_balance - outside.filter((e) => HAPPENED.includes(e.status)).reduce((sum, e) => sum + value(e), 0);
  return {
    came,
    went,
    coming,
    leaving,
    total,
    now,
    end: now == null ? null : now + total(coming) - total(leaving),
    // o que sobra para fechar a conta: resgates do cofrinho e transferências suas
    own: now == null ? 0 : now - data.start_balance - total(came) + total(went),
    outside: outside.length,
  };
}

function summaryTiles(data) {
  const n = monthNumbers(data);
  const balance = (v) => (v == null ? "-" : h("span", { class: tone(v) }, money(v)));
  return tiles(
    tile({
      label: "Na conta hoje",
      value: balance(n.now),
      variant: "hero",
      foot:
        data.statement_until < data.today ? `extrato até ${ddmm(data.statement_until)} + o que já passou da data` : "",
    }),
    tile({
      label: "Ainda entra",
      value: h("span", { class: "pos" }, money(n.total(n.coming))),
      foot: n.coming.length ? namesOf(n.coming) : "nada previsto",
    }),
    tile({
      label: "Ainda sai",
      value: money(n.total(n.leaving)),
      foot: n.leaving.length ? namesOf(n.leaving) : "nenhuma conta a vencer neste mês",
    }),
    tile({
      label: `Termina em ${ddmm(data.last)} com`,
      value: balance(n.end),
      foot: "se nada for para o cofrinho e nada novo sair da conta",
    }),
  );
}

const moveLine = (label, value, detail) =>
  h(
    "li",
    { class: "day-item" },
    h("div", {}, h("div", {}, label), detail ? h("div", { class: "fine" }, detail) : null),
    h("b", { class: value < 0 ? "loss" : "pos" }, `${value < 0 ? "−" : "+"}${money(Math.abs(value))}`),
  );

const comingLines = (n) =>
  [...n.coming, ...n.leaving]
    .sort((a, b) => a.day.localeCompare(b.day))
    .map((e) => moveLine(`${ddmm(e.day)} · ${e.label}`, e.direction === "entrada" ? e.amount : -e.amount, e.detail));

const resaleNote = (n) =>
  n.outside ? h("p", { class: "fine" }, "O que está cadastrado na Revenda não entra nesta previsão.") : null;

/** Mês que ainda vai chegar: tudo que já se sabe, na ordem das datas. */
function aheadMoves(data) {
  const n = monthNumbers(data);
  return panel(
    { title: "O que entra e o que sai", aside: "só o que já se sabe" },
    h("ul", { class: "day-list" }, ...comingLines(n)),
    resaleNote(n),
  );
}

/** Um mês por linha, do de hoje em diante; clicar abre o mês. */
function aheadPanel(months, open, go) {
  const rows = months.map((data) => {
    const n = monthNumbers(data);
    const [came, left] = [n.total(n.came) + n.total(n.coming), n.total(n.went) + n.total(n.leaving)];
    return { month: data.month, current: !data.future, came, left, free: came - left };
  });
  return panel(
    { title: "Mês a mês", aside: "toque no mês para abrir" },
    dataTable(
      [
        {
          title: "Mês",
          render: (m) =>
            [
              button(capital(monthName(m.month)), () => go(m.month), { small: true }),
              m.month === open ? [" ", pill("aberto", "ok")] : null,
            ].flat(),
        },
        { title: "Entra", num: true, render: (m) => money(m.came) },
        { title: "Sai", num: true, render: (m) => money(m.left) },
        {
          title: "Entra − sai",
          num: true,
          strong: true,
          render: (m) => h("span", { class: m.free < 0 ? "loss" : "pos" }, money(m.free)),
        },
      ],
      rows,
    ),
    h(
      "p",
      { class: "fine" },
      "O mês de hoje soma o que já aconteceu com o que falta. Nos próximos, do cartão só entram parcelas e assinaturas: o que você comprar até lá diminui a sobra.",
    ),
  );
}

/** O que já aconteceu no mês, resumido, e o que ainda falta, item por item. */
function movesPanel(data) {
  const n = monthNumbers(data);
  const sum = (kind) => n.total(n.went.filter((e) => e.kind === kind));
  const bills = sum("fatura");
  const fixed = sum("conta_fixa");
  const done = [
    moveLine("Começou o mês com", data.start_balance ?? 0),
    moveLine("Entrou", n.total(n.came)),
    moveLine("Faturas dos cartões", -bills),
    moveLine("Contas fixas", -fixed),
    moveLine("Outras saídas da conta", -(n.total(n.went) - bills - fixed)),
    moveLine("Veio do cofrinho (menos transferências suas)", n.own),
  ];
  const next = comingLines(n);
  return h(
    "div",
    { class: "cols" },
    panel(
      { title: "O que já aconteceu", aside: n.now == null ? "" : `na conta hoje: ${money(n.now)}` },
      h("ul", { class: "day-list" }, ...done),
    ),
    panel(
      { title: "O que ainda falta", aside: n.end == null ? "" : `termina com: ${money(n.end)}` },
      next.length
        ? h("ul", { class: "day-list" }, ...next)
        : h("p", { class: "fine" }, "Nada mais previsto neste mês."),
      resaleNote(n),
    ),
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
  const relevant = (iso) => (days.get(iso) ?? []).some((e) => e.bill || isPay(e));
  const open = (iso) => {
    for (const [d, cell] of cells) cell.classList.toggle("cal-day--open", d === iso);
    const nodes = iso ? dayDetail(iso, days.get(iso) ?? [], balance.get(iso), data).filter(Boolean) : [];
    detail.replaceChildren(...nodes);
    detail.hidden = nodes.length === 0;
  };
  const first = new Date(`${data.first}T12:00:00`);
  const lastDay = Number(data.last.slice(8, 10));
  const grid = [...WEEK.map((w) => h("div", { class: "cal-head" }, w))];
  for (let i = 0; i < first.getDay(); i++) grid.push(h("div", { class: "cal-day cal-day--blank" }));
  for (let n = 1; n <= lastDay; n++) {
    const iso = `${data.first.slice(0, 8)}${String(n).padStart(2, "0")}`;
    const cell = dayCell(n, iso, days.get(iso) ?? [], balance.get(iso), data);
    if (relevant(iso)) {
      cell.addEventListener("click", () => open(iso));
      cells.set(iso, cell);
    } else {
      cell.disabled = true; // nada vence nem cai na conta: não há o que abrir
    }
    grid.push(cell);
  }
  open([...cells.keys()].find((d) => d >= data.today) ?? null);
  return panel(
    { title: "Contas no calendário", aside: "clique num dia marcado para ver o que vence nele" },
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
          data.future
            ? "Em cada dia, as contas que vencem nele e o que cai na conta. Sem saldo: compras novas no cartão ainda não se sabem."
            : "Em cada dia, as contas que vencem nele: riscada já foi paga (ou passou da data). Fundo rosado (de hoje em diante): sem resgatar do cofrinho, falta dinheiro na conta nesse dia.",
        ),
      ),
      detail,
    ),
  );
}

const MAX_IN_CELL = 2;
const isPay = (e) =>
  e.kind !== "revenda" && e.direction === "entrada" && (e.kind !== "conta" || /sal[aá]rio/i.test(e.label));
const PAY_NAMES = {
  13: "13º salário",
  banco_horas: "Hora extra",
  plr: "PLR",
  ferias: "Férias",
  mercado_livre: "Mercado Livre",
};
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
    iso >= data.today && bal != null && bal < 0 ? "cal-day--red" : "",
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
    bills.length ? h("ul", { class: "day-list" }, ...bills.map(eventRow)) : null,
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
