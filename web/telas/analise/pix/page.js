/**
 * Visão geral · Mapear Pix (provisória): o papel de cada Pix da conta, base para refazer Negócios.
 * Pessoas: quem é cada um (cliente, fornecedor, pessoal, avulsa), com exceção por valor.
 * Pix um a um: o papel calculado de cada Pix, com o motivo; a sua correção vale só para aquele Pix.
 * Pix de cliente só é venda com valor de revenda e Pix para fornecedor até 5 dias antes ou depois.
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
  page,
  pageHead,
  panel,
  pill,
  rows,
  screen,
  segmented,
  stamp,
  tabs,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/pix";
const SOURCE = { você: ["você", "ok"], automático: ["auto", null], conferir: ["conferir", "warn"] };

export async function mount(root, { get, post }) {
  const ui = {
    section: "pix",
    direction: "entrada",
    only: "conferir",
    month: "",
    messages: [],
    editing: new Set(), // pedidos salvos que você reabriu para editar
    orderErrors: {}, // pedido -> erro ao salvar (mostrado no próprio cartão)
  };
  const view = screen(root, {
    load: () => get(`${API}/resumo`),
    draw: (data) => draw(data, ui, actions),
    auto: false, // não redesenhar sozinho no meio do mapeamento
  });
  const send = async (path, body) => {
    try {
      const result = await post(`${API}/${path}`, body);
      ui.messages = result ? [] : ui.messages;
    } catch (error) {
      ui.messages = [alert(error.message, "error")];
    }
    await view.refresh();
  };
  const actions = {
    refresh: () => view.refresh(),
    set(patch) {
      Object.assign(ui, patch);
      view.refresh();
    },
    person: (body) => send("papel", body),
    pix: (id, papel) => send("lancamento", { id, papel }),
    note: (id, nota) => send("pedido", { id, nota }),
    price: (chave, unidade, frete) => send("preco", { chave, unidade, frete }),
    reading: (id, unidade, frete) => send("unidades", { id, unidade, frete }),
    clientFlags: (chave, flags) => send("cliente", { chave, ...flags }),
    async orderClients(id, pix) {
      try {
        await post(`${API}/pedido-clientes`, { id, pix });
        delete ui.orderErrors[id];
        ui.editing.delete(id);
      } catch (error) {
        ui.orderErrors[id] = error.message; // fica no cartão, aberto, para você corrigir
      }
      await view.refresh();
    },
    editOrder(id) {
      ui.editing.add(id);
      view.refresh();
    },
  };
  await view.refresh();
  return view;
}

function draw(data, ui, act) {
  const label = Object.fromEntries(Object.values(data.roles).flatMap((list) => list.map((r) => [r.value, r.label])));
  return page(
    pageHead({
      eyebrow: "Visão geral",
      title: "Mapear Pix",
      sub: "Provisório: o papel de cada Pix, para refazer Negócios em cima disso. O que bate entra sozinho; o resto fica para ver depois",
      actions: [stamp(), button("Atualizar", act.refresh)],
    }),
    alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn"))),
    summaryTiles(data, label),
    tabs(
      [
        { value: "pix", label: "Pix um a um", count: data.pending + data.to_check },
        { value: "pessoas", label: "Pessoas", count: data.people_pending },
        {
          value: "pedidos",
          label: "Pedidos",
          count: data.orders.filter((o) => o.kind !== "fora" && !o.closes).length,
        },
        {
          value: "quantidades",
          label: "Quantidades",
          count: data.sales.filter((s) => s.options.length > 1 && !s.reading_prices.length).length,
        },
        { value: "resultado", label: "Resultado" },
      ],
      ui.section,
      (section) => act.set({ section, messages: [] }),
    ),
    {
      pix: () => pixSection(data, ui, act, label),
      pessoas: () => peopleSection(data, ui, act, label),
      pedidos: () => ordersSection(data, ui, act),
      quantidades: () => quantitiesSection(data, ui, act),
      resultado: () => resaleSection(data),
    }[ui.section](),
    howPanel(),
  );
}

function summaryTiles(data, label) {
  const total = (direction, role) => data.totals[direction]?.[role] ?? 0;
  return tiles(
    tile({
      label: "Para ver depois",
      value: `${data.pending + data.to_check} Pix`,
      variant: "hero",
      foot: `${data.pending} sem papel · ${data.to_check} não bateram · ${data.pix.length} no total`,
    }),
    tile({
      label: "Clientes (vendas)",
      value: money(total("entrada", "cliente") + total("entrada", "cliente_custo")),
      foot: `${money(total("entrada", "cliente_custo"))} sem lucro · ${label.fornecedor}: ${money(total("saida", "fornecedor"))}`,
    }),
    tile({ label: `${label.avulsa} (entrou)`, value: money(total("entrada", "avulsa")) }),
    tile({
      label: label.pessoal,
      value: money(total("entrada", "pessoal")),
      foot: `entrou · saiu ${money(total("saida", "pessoal"))}`,
    }),
  );
}

// ---- Pix um a um -------------------------------------------------------------------------

function pixSection(data, ui, act, label) {
  const months = [...new Set(data.pix.map((p) => p.day.slice(0, 7)))];
  const later = (p) => !p.role || p.source === "conferir";
  const keep = { conferir: later, auto: (p) => !later(p), todos: () => true }[ui.only] ?? later;
  const inMonth = data.pix.filter((p) => !ui.month || p.day.startsWith(ui.month));
  const shown = inMonth.filter(keep);
  const countLater = inMonth.filter(later).length;
  const monthSelect = h(
    "select",
    { "aria-label": "Mês" },
    h("option", { value: "" }, "Todos os meses"),
    ...months.map((m) => h("option", { value: m, selected: m === ui.month }, `${monthShort(m)}/${m.slice(2, 4)}`)),
  );
  monthSelect.addEventListener("change", () => act.set({ month: monthSelect.value }));
  return panel(
    {
      title: "Pix um a um",
      aside: h(
        "div",
        { class: "actions" },
        monthSelect,
        segmented(
          [
            { value: "conferir", label: `Para ver depois (${countLater})` },
            { value: "auto", label: `Automáticos (${inMonth.length - countLater})` },
            { value: "todos", label: "Todos" },
          ],
          ui.only,
          (only) => act.set({ only }),
        ),
      ),
    },
    dataTable(
      [
        { title: "Data", render: (p) => dateBr(p.day), muted: () => true },
        { title: "Pessoa", render: (p) => pixPerson(p, label) },
        { title: "Valor", num: true, strong: true, render: (p) => pixValue(p) },
        { title: "Papel", render: (p) => pixRole(p, data.roles[p.direction], act) },
      ],
      shown,
      { emptyText: ui.only === "conferir" ? "Nada para ver por aqui." : "Nenhum Pix." },
    ),
  );
}

function pixPerson(p, label) {
  const [text, variant] = SOURCE[p.source] ?? [];
  return [
    h("div", {}, p.direction === "entrada" ? "↓ " : "↑ ", p.name),
    h(
      "div",
      { class: "fine" },
      text ? pill(text, variant) : null,
      text ? " " : null,
      p.reason || (p.person_role ? `é ${label[p.person_role]}` : `hoje na conta: ${p.category}`),
    ),
  ];
}

function pixValue(p) {
  const sign = p.direction === "entrada" ? "+" : "−";
  return [
    h("span", { class: p.direction === "entrada" ? "pos" : "" }, `${sign}${money(p.value)}`),
    p.resale_amount ? h("div", { class: "fine" }, "valor de revenda") : null,
  ];
}

function pixRole(p, roles, act) {
  return h(
    "div",
    { class: "stack" },
    segmented(
      roles.map((r) => ({ value: r.value, label: r.label })),
      p.role,
      (role) => act.pix(p.id, role),
    ),
    p.source === "você" || p.source === "conferir"
      ? h(
          "div",
          { class: "fine" },
          p.source === "conferir" ? button("Confirmar", () => act.pix(p.id, p.role), { small: true }) : null,
          p.source === "você" ? button("Voltar ao calculado", () => act.pix(p.id, null), { small: true }) : null,
        )
      : null,
  );
}

// ---- pessoas -----------------------------------------------------------------------------

function peopleSection(data, ui, act, label) {
  const people = data.people.filter(
    (p) => p.direction === ui.direction && (ui.only === "todos" || !(p.role || p.suggestion)),
  );
  const options = data.roles[ui.direction].map((r) => ({ value: r.value, label: r.label }));
  return panel(
    {
      title: ui.direction === "entrada" ? "Quem te mandou Pix" : "Para quem você mandou Pix",
      aside: h(
        "div",
        { class: "actions" },
        segmented(
          [
            { value: "entrada", label: "Entradas" },
            { value: "saida", label: "Saídas" },
          ],
          ui.direction,
          (direction) => act.set({ direction }),
        ),
        segmented(
          [
            { value: "conferir", label: "Sem papel" },
            { value: "todos", label: "Todas" },
          ],
          ui.only,
          (only) => act.set({ only }),
        ),
      ),
    },
    h(
      "p",
      { class: "fine" },
      "Quem é cada pessoa já vem da Conta corrente (comprador = cliente); troque só quem estiver errado. É o ponto de partida: cada Pix pode ser corrigido em Pix um a um. Fornecedor que é gasto seu (não da revenda) marque como Pessoal.",
    ),
    dataTable(
      [
        { title: "Pessoa", render: (p) => personCell(p, label) },
        { title: "Pix", num: true, render: (p) => p.count, muted: () => true },
        { title: "Total", num: true, strong: true, render: (p) => money(p.total) },
        { title: "Último", render: (p) => dateBr(p.last_day), muted: () => true },
        { title: "Quem é", render: (p) => personRole(p, options, label, act) },
      ],
      people,
      { emptyText: ui.only === "conferir" ? "Todo mundo já tem papel." : "Nenhum Pix nos extratos." },
    ),
  );
}

function personCell(p, label) {
  return [
    h("div", {}, p.name),
    h(
      "div",
      { class: "fine" },
      `hoje na conta: ${p.category}`,
      p.suggestion ? " · " : null,
      p.suggestion ? pill(`${label[p.suggestion]} pela Conta corrente`, "info") : null,
    ),
  ];
}

function personRole(p, options, label, act) {
  const save = (papel, valor = null) => act.person({ direcao: p.direction, chave: p.key, valor, papel });
  return h(
    "div",
    { class: "stack" },
    segmented(options, p.role ?? p.suggestion, (role) => save(role)),
    p.direction === "entrada" && ["cliente", "cliente_custo"].includes(p.role ?? p.suggestion)
      ? priceEditor(p, act)
      : null,
    p.amounts.length > 1 ? amountRules(p, options, label, save) : null,
  );
}

/** Preço fixo do cliente (ex.: sempre 35, sem frete): a quantidade de cada Pix dele fica exata. */
function priceEditor(p, act) {
  const select = (label, current, values) => {
    const el = h(
      "select",
      { "aria-label": label },
      ...values.map(([value, text]) => h("option", { value, selected: String(current ?? "") === value }, text)),
    );
    el.addEventListener("change", () => act.price(p.key, unit.value, freight.value));
    return el;
  };
  const unit = select("Preço por unidade", p.unit_prices.join(","), [
    ["", "preço normal (30 ou 35)"],
    ["25", "sempre R$ 25"],
    ["30", "sempre R$ 30"],
    ["35", "sempre R$ 35"],
    ["40", "sempre R$ 40"],
    ["25,30,35", "R$ 25, 30 ou 35"],
  ]);
  const freight = select("Frete", p.freight_rest ? "resto" : p.freight, [
    ["", "frete qualquer (0, 10, 15)"],
    ["0", "sem frete"],
    ["10", "frete R$ 10"],
    ["15", "frete R$ 15"],
    ["resto", "o que sobrar é frete"],
  ]);
  freight.disabled = !p.unit_prices.length;
  const flag = (text, on, field) => {
    const box = h("input", { type: "checkbox", checked: on });
    box.addEventListener("change", () => act.clientFlags(p.key, { [field]: box.checked }));
    return h("label", { class: "chip" }, box, ` ${text}`);
  };
  return h(
    "div",
    { class: "fine" },
    "Preço: ",
    unit,
    " ",
    freight,
    " ",
    flag("paga depois do pedido", p.late, "depois"),
    " ",
    flag("à parte (não encaixar)", p.aside, "aparte"),
  );
}

/**
 * Exceção por valor: cada valor da pessoa pode ter papel próprio ("igual à pessoa" = sem exceção).
 * Recolhido; abre sozinho quando já há regra ou sugestão por valor (ex.: os R$ 280 da mãe).
 */
function amountRules(p, options, label, save) {
  const open = p.amounts.some((a) => a.role || a.suggestion);
  return h(
    "details",
    { class: "fine", open },
    h("summary", {}, `Por valor (${p.amounts.length})`),
    ...p.amounts.map((a) => {
      const select = h(
        "select",
        { "aria-label": `Papel dos Pix de ${money(a.value)}` },
        h("option", { value: "" }, "igual à pessoa"),
        ...options.map((o) => h("option", { value: o.value, selected: a.role === o.value }, o.label)),
      );
      select.addEventListener("change", () => save(select.value || null, String(a.value)));
      return h(
        "div",
        {},
        `${money(a.value)} × ${a.count}: `,
        select,
        a.suggestion && !a.role ? h("span", { class: "muted" }, ` sugestão: ${label[a.suggestion]}`) : null,
      );
    }),
  );
}

// ---- pedidos aos fornecedores ------------------------------------------------------------

/** Situação do pedido pelas unidades dos clientes dele: faltam, passam, fecham; fora da tabela à parte. */
function orderGroups() {
  const over = (o) => unitsCheck(o, o.clients).over;
  return {
    faltam: (o) => o.kind !== "fora" && !o.closes && !over(o),
    passam: (o) => o.kind !== "fora" && !o.closes && over(o),
    fecham: (o) => o.closes,
    fora: (o) => o.kind === "fora" && !o.closes,
    todos: () => true,
  };
}

function ordersSection(data, ui, act) {
  const suppliers = [...new Set(data.orders.map((o) => o.supplier))];
  const supplier = suppliers.includes(ui.supplier) ? ui.supplier : (suppliers[0] ?? "");
  const mine = data.orders.filter((o) => o.supplier === supplier);
  const groups = orderGroups();
  const open = mine.filter((o) => groups.faltam(o) || groups.passam(o));
  const count = (g) => mine.filter(groups[g]).length;
  const keep = groups[ui.orders] ?? groups.faltam;
  const supplierSelect = h(
    "select",
    { "aria-label": "Fornecedor" },
    ...suppliers.map((s) => h("option", { value: s, selected: s === supplier }, s)),
  );
  supplierSelect.addEventListener("change", () => act.set({ supplier: supplierSelect.value }));
  return page(
    tiles(
      tile({
        label: "Pedidos para acertar",
        value: `${open.length} de ${mine.length}`,
        variant: "hero",
        foot: `${count("faltam")} sem clientes ·${count("passam")} passam · ${count("fecham")} fecham · ${mine.filter((o) => o.source === "você").length} salvos por você`,
      }),
      tile({
        label: "Unidades pedidas",
        value: `${mine.reduce((s, o) => s + o.units, 0)} un.`,
        foot: `${money(data.unit_cost)} cada + ${money(data.order_freight)} de frete por pedido`,
      }),
      tile({
        label: "Pagos a este fornecedor",
        value: money(mine.reduce((s, o) => s + o.value, 0)),
        foot: `${mine.length} pedido(s)`,
      }),
    ),
    panel(
      {
        title: "Pedidos e quem comprou",
        aside: h(
          "div",
          { class: "actions" },
          supplierSelect,
          segmented(
            [
              { value: "faltam", label: `Sem clientes (${count("faltam")})` },
              { value: "passam", label: `Passam do pedido (${count("passam")})` },
              { value: "fecham", label: `Fecham (${count("fecham")})` },
              { value: "fora", label: `Fora da tabela (${count("fora")})` },
              { value: "todos", label: "Todos" },
            ],
            ui.orders ?? "faltam",
            (orders) => act.set({ orders }),
          ),
        ),
      },
      h(
        "p",
        { class: "fine" },
        "Do mais antigo para o mais novo. Tabela do fornecedor: 20 ou mais a R$ 25, ou de 10 a 19 a R$ 30, + frete de R$ 30 (R$ 20 no começo do ano). Encaixe automático: o Pix do cliente vai para o próximo pedido (pagou antes ou no dia); quem paga depois, para o pedido de até 3 dias antes; Pix sem nome, para o pedido mais próximo; cliente à parte só aparece como candidato; Pix com o valor exato de um pedido = levou o pedido inteiro. Se os clientes não completam o pedido, o resto ficou com você. Corrija marcando e salve.",
      ),
      ...mine
        .filter(keep)
        .sort((a, b) => a.day.localeCompare(b.day))
        .map((o) => orderCard(o, act, ui)),
      mine.some(keep) ? null : h("p", { class: "empty" }, "Nada por aqui."),
    ),
  );
}

const unitsText = (options) =>
  options.length ? `${options.slice(0, 3).join(" ou ")}${options.length > 3 ? "…" : ""} un.` : "valor sem leitura";

function orderStatus(o) {
  if (o.closes) {
    const who = o.source === "você" ? "você acertou" : "fechou sozinho";
    return pill(o.for_me ? `${who} · ${o.for_me} un. com você` : who, "ok");
  }
  if (o.gap == null) return pill("sem clientes", "warn");
  return pill(o.gap > 0 ? `faltam ${o.gap} un.` : `sobram ${-o.gap} un.`, "warn");
}

/** Totais de unidades possíveis escolhendo uma quantidade por Pix (mesma conta do servidor). */
function reachableUnits(sold) {
  let totals = new Set([0]);
  for (const s of sold) {
    if (!s.options.length) continue;
    const next = new Set();
    for (const t of totals) for (const o of s.options) if (t + o <= 500) next.add(t + o);
    totals = next;
  }
  return totals;
}

/**
 * Unidades dos clientes marcados contra as do pedido: total (ou faixa, quando o Pix pode ser mais de
 * uma quantidade), se fecha e se passa do pedido (não dá para vender mais do que se pediu).
 */
function unitsCheck(o, sold) {
  const known = sold.filter((c) => c.options.length);
  const min = known.reduce((s, c) => s + c.options[0], 0);
  const max = known.reduce((s, c) => s + c.options[c.options.length - 1], 0);
  // fecha quando os clientes cabem no pedido: o que faltar ficou com você
  const fits = [...reachableUnits(known)].filter((u) => u > 0 && u <= o.units);
  const sold_ = fits.length ? Math.max(...fits) : null;
  return {
    min,
    max,
    unknown: sold.length - known.length,
    closes: sold_ != null,
    forMe: sold_ != null ? o.units - sold_ : 0,
    over: min > o.units,
  };
}

function unitsLine(check, o) {
  const total = check.min === check.max ? `${check.min}` : `${check.min} a ${check.max}`;
  const unknown = check.unknown ? ` (+${check.unknown} Pix sem leitura)` : "";
  if (check.over)
    return [`${total} de ${o.units} un.${unknown} · passa do pedido em ${check.min - o.units} un.`, "loss"];
  if (check.closes)
    return [`${total} de ${o.units} un.${unknown} · fecha${check.forMe ? ` · ${check.forMe} com você` : ""}`, "pos"];
  const lack =
    o.units - check.max === o.units - check.min
      ? `${o.units - check.max}`
      : `${o.units - check.max} a ${o.units - check.min}`;
  return [`${total} de ${o.units} un.${unknown} · faltam ${lack} un.`, "muted"];
}

/** Ao vivo: unidades (total x pedido), quanto recebeu e o lucro (clientes marcados − o que você pagou). */
function selectionSummary(o, sold) {
  if (!sold.length) return [h("span", { class: "muted" }, `Marque quem comprou deste pedido (${o.units} un.)`)];
  const total = sold.reduce((s, c) => s + c.value, 0);
  const profit = total - o.value;
  const [units, tone] = unitsLine(unitsCheck(o, sold), o);
  return [
    h("span", { class: tone }, h("b", {}, units)),
    h("span", {}, `${sold.length} Pix · recebeu `, h("b", {}, money(total))),
    h(
      "span",
      {},
      "lucro ",
      h("b", { class: profit < 0 ? "loss" : "pos" }, `${profit < 0 ? "−" : "+"}${money(Math.abs(profit))}`),
    ),
  ];
}

const orderHead = (o) =>
  h(
    "div",
    { class: "panel-head" },
    h(
      "h2",
      {},
      o.kind === "fora"
        ? `${dateBr(o.day)} · ${money(o.value)} · fora da tabela`
        : o.parts.length > 1
          ? `${dateBr(o.day)} · ${money(o.value)} · ${o.units} un. (${o.parts.length} Pix: ${o.parts.map(money).join(" + ")})`
          : `${dateBr(o.day)} · ${money(o.value)} · ${o.units} un. × ${money(o.unit_price)} + ${money(o.freight)} de frete`,
    ),
    h("div", { class: "panel-aside" }, orderStatus(o)),
  );

/** Pedido que você já acertou: só quem comprou e o lucro; Editar reabre. */
function savedCard(o, act) {
  return h(
    "div",
    { class: "panel", style: "margin-top:12px" },
    orderHead(o),
    h(
      "div",
      { class: "chips" },
      ...o.clients.map((c) =>
        chip(null, `${dateBr(c.day).slice(0, 5)} ${c.name.split(" ").slice(0, 2).join(" ")} ${money(c.value)}`, {
          color: "var(--ok)",
        }),
      ),
    ),
    h("div", { class: "form-preview" }, ...selectionSummary(o, o.clients)),
    h(
      "div",
      { class: "actions", style: "margin-top:8px" },
      button("Editar", () => act.editOrder(o.id), { small: true }),
      button("Voltar ao automático", () => act.orderClients(o.id, []), { small: true }),
    ),
  );
}

/** Um pedido: quem comprou (marcado) e os candidatos; o resumo muda ao marcar; salvar grava a escolha. */
/** Pedido no mínimo ou fora da tabela: fica para ver depois; só a conta e o que você lembrar. */
function laterCard(o, act) {
  const text =
    o.kind === "fora"
      ? `Não fecha na tabela: ${o.units} × R$ 25 + R$ 30 de frete e sobram ${money(o.remainder)}. O que é? `
      : "Pedido mínimo: fica para ver depois. Anotação: ";
  return h(
    "div",
    { class: "panel", style: "margin-top:12px" },
    orderHead(o),
    h("p", { class: "fine" }, text, noteInput(o, act)),
  );
}

function orderCard(o, act, ui) {
  if (o.kind === "fora" && o.source !== "você") return laterCard(o, act);
  if (o.source === "você" && !ui.editing.has(o.id) && !ui.orderErrors[o.id]) return savedCard(o, act);
  const error = ui.orderErrors[o.id];
  const all = [...o.clients.map((c) => [c, true]), ...o.candidates.map((c) => [c, false])];
  const byId = Object.fromEntries(all.map(([c]) => [c.id, c]));
  const summary = h("div", { class: "form-preview" });
  const save = button("Salvar clientes", () => act.orderClients(o.id, picked()), { small: true, variant: "primary" });
  const refresh = () => {
    const sold = picked().map((id) => byId[id]);
    summary.replaceChildren(...selectionSummary(o, sold)); // passar do pedido só avisa (em vermelho)
  };
  const boxes = all.map(([c, on]) => {
    const box = h("input", { type: "checkbox", checked: on, value: c.id });
    box.addEventListener("change", refresh);
    return h(
      "label",
      { class: "chip" },
      box,
      ` ${dateBr(c.day).slice(0, 5)} ${c.name.split(" ").slice(0, 2).join(" ")} ${money(c.value)} `,
      h("span", { class: "muted" }, `(${unitsText(c.options)})`),
      c.fitted_to && c.fitted_to !== o.day
        ? h("span", { class: "warn-text" }, ` · no pedido de ${dateBr(c.fitted_to).slice(0, 5)}`)
        : null,
    );
  });
  const picked = () =>
    boxes
      .map((b) => b.querySelector("input"))
      .filter((i) => i.checked)
      .map((i) => i.value);
  refresh();
  return h(
    "div",
    { class: "panel", style: "margin-top:12px" },
    orderHead(o),
    error ? alert(error, "error") : null,
    boxes.length
      ? h("div", { class: "chips" }, ...boxes)
      : h("p", { class: "empty" }, "Nenhum Pix de cliente livre perto."),
    boxes.length ? summary : null,
    h(
      "div",
      { class: "actions", style: "margin-top:8px" },
      save,
      o.source === "você" ? button("Voltar ao automático", () => act.orderClients(o.id, []), { small: true }) : null,
    ),
  );
}

function noteInput(o, act) {
  const input = h("input", { type: "text", value: o.note, placeholder: "ex.: frete 20, 1 de 40, pra mim" });
  input.addEventListener("change", () => act.note(o.id, input.value));
  return input;
}

// ---- quantidades dos Pix ambíguos --------------------------------------------------------

const PRICE_CHOICES = [25, 30, 35];

/** Quantas unidades somam exatamente `amount` com os preços dados (a mesma conta do servidor). */
function countsFor(amount, prices) {
  if (amount <= 0 || !Number.isInteger(amount) || !prices.length) return [];
  const reach = Array.from({ length: amount + 1 }, () => new Set());
  reach[0].add(0);
  for (let v = 1; v <= amount; v++) {
    for (const p of prices) if (v >= p) for (const n of reach[v - p]) reach[v].add(n + 1);
  }
  return [...reach[amount]].sort((a, b) => a - b);
}

function quantitiesSection(data, ui, act) {
  const ambiguous = (s) => s.options.length > 1 && !s.reading_prices.length;
  const mine = (s) => s.reading_prices.length > 0;
  const keep = { ambiguos: ambiguous, minhas: mine, todos: (s) => s.options.length > 1 || mine(s) }[
    ui.qty ?? "ambiguos"
  ];
  const rowsShown = data.sales.filter(keep).sort((a, b) => a.name.localeCompare(b.name) || a.day.localeCompare(b.day));
  return panel(
    {
      title: "Quantidade de cada Pix",
      aside: segmented(
        [
          { value: "ambiguos", label: `Ambíguos (${data.sales.filter(ambiguous).length})` },
          { value: "minhas", label: `Com leitura sua (${data.sales.filter(mine).length})` },
          { value: "todos", label: "Todos" },
        ],
        ui.qty ?? "ambiguos",
        (qty) => act.set({ qty }),
      ),
    },
    h(
      "p",
      { class: "fine" },
      "Marque o preço por unidade (pode marcar mais de um, se misturou) e o frete: o resultado aparece na hora. Salvar grava a quantidade deste Pix, e os pedidos passam a usá-la.",
    ),
    dataTable(
      [
        { title: "Cliente", render: (s) => s.name },
        { title: "Data", render: (s) => dateBr(s.day), muted: () => true },
        { title: "Valor", num: true, strong: true, render: (s) => money(s.value) },
        { title: "Hoje", render: (s) => h("span", { class: "muted" }, unitsText(s.options)) },
        { title: "Sua leitura", render: (s) => readingEditor(s, data.reading_freights, act) },
      ],
      rowsShown,
      { emptyText: "Nenhum Pix ambíguo por aqui." },
    ),
  );
}

/** [texto, tom] da leitura: quantas unidades dá com esses preços e esse frete ("" = qualquer frete). */
function readingResult(value, prices, freight, freights) {
  if (!prices.length) return ["marque o preço", "muted"];
  const tried = freight === "" ? freights : [Number(freight)];
  const found = [...new Set(tried.flatMap((f) => countsFor(value - f, prices)))].sort((a, b) => a - b);
  if (!found.length) return ["não fecha", "loss"];
  return [unitsText(found), found.length === 1 ? "pos" : ""];
}

/** Caixinhas de preço + frete, com o resultado ao vivo e o botão de salvar. */
function readingEditor(s, freights, act) {
  const name = `frete-${s.id}`;
  const priceBoxes = PRICE_CHOICES.map((p) => {
    const box = h("input", { type: "checkbox", value: p, checked: s.reading_prices.includes(p) });
    return [box, h("label", { class: "chip" }, box, ` ${p}`)];
  });
  const freightRadios = [["", "qualquer"], ...freights.map((f) => [String(f), String(f)])].map(([value, text]) => {
    const current = s.reading_freight == null ? "" : String(s.reading_freight);
    const radio = h("input", { type: "radio", name, value, checked: value === current });
    return [radio, h("label", { class: "chip" }, radio, ` ${text}`)];
  });
  const result = h("b");
  const chosen = () => ({
    prices: priceBoxes.filter(([b]) => b.checked).map(([b]) => Number(b.value)),
    freight: freightRadios.find(([r]) => r.checked)?.[0].value ?? "",
  });
  const update = () => {
    const { prices, freight } = chosen();
    const [text, tone] = readingResult(s.value, prices, freight, freights);
    result.className = tone;
    result.textContent = text;
  };
  for (const [el] of [...priceBoxes, ...freightRadios]) el.addEventListener("change", update);
  update();
  const save = () => {
    const { prices, freight } = chosen();
    act.reading(s.id, prices.join(","), freight);
  };
  return h(
    "div",
    { class: "stack" },
    h(
      "div",
      { class: "fine" },
      "preço: ",
      ...priceBoxes.map(([, l]) => l),
      " · frete: ",
      ...freightRadios.map(([, l]) => l),
    ),
    h(
      "div",
      { class: "fine" },
      "= ",
      result,
      " ",
      button("Salvar", save, { small: true, variant: "primary" }),
      s.reading_prices.length ? button("Apagar", () => act.reading(s.id, "", ""), { small: true }) : null,
    ),
  );
}

// ---- resultado da revenda ----------------------------------------------------------------

const COLORS = { sales: "var(--ok)", suppliers: "var(--cat-outros)" };

function resaleSection(data) {
  const r = data.resale;
  if (!r.months.length)
    return panel({ title: "Resultado" }, h("p", { class: "empty" }, "Nenhum Pix de cliente ou fornecedor ainda."));
  const open = data.pending + data.to_check;
  return page(
    tiles(
      tile({
        label: "Resultado da revenda",
        value: h("span", { class: r.result < 0 ? "loss" : "" }, money(r.result)),
        variant: "hero",
        foot: r.margin_pct != null ? `margem ${percent(r.margin_pct, 1)} · vendas − fornecedores` : "",
      }),
      tile({
        label: "Vendas (Pix de clientes)",
        value: money(r.sales),
        foot: `${r.clients.length} cliente(s) · ${money(r.at_cost)} sem lucro`,
      }),
      tile({
        label: "Pago aos fornecedores",
        value: money(r.suppliers),
        foot: r.suppliers_list.map((s) => s.name.split(" ")[0]).join(", "),
      }),
      tile({
        label: "Média por mês",
        value: money(r.result / r.months.length),
        foot: `${r.months.length} mês(es) com movimento${open ? ` · ${open} Pix ainda em aberto` : ""}`,
      }),
    ),
    panel(
      { title: "Por mês", aside: "esquerda = vendas, direita = fornecedores · número = resultado" },
      columnsChart({
        columns: r.months.map((m) => ({
          label: `${monthShort(m.month)}/${m.month.slice(2, 4)}`,
          bars: [
            { segments: [{ color: COLORS.sales, value: m.sales }] },
            { segments: [{ color: COLORS.suppliers, value: m.suppliers }] },
          ],
          valueLabel: `${m.result >= 0 ? "+" : "−"}${compact(Math.abs(m.result))}`,
          valueColor: m.result >= 0 ? "var(--ok)" : "var(--danger)",
          title: `${competence(m.month)}: ${money(m.result)}\nVendas ${money(m.sales)}\nFornecedores ${money(m.suppliers)}\nSem lucro ${money(m.at_cost)}`,
        })),
        format: compact,
        labelSize: r.months.length > 12 ? 10 : 11.5,
      }),
      chips(chip(null, "Vendas", { color: COLORS.sales }), chip(null, "Fornecedores", { color: COLORS.suppliers })),
    ),
    panel(
      { title: "Mês a mês" },
      dataTable(
        [
          { title: "Mês", render: (m) => (m.total ? "Total" : competence(m.month)) },
          { title: "Vendas", num: true, render: (m) => money(m.sales) },
          { title: "Pix", num: true, render: (m) => m.sales_count, muted: () => true },
          { title: "Clientes", num: true, render: (m) => m.clients, muted: () => true },
          { title: "Fornecedores", num: true, render: (m) => money(m.suppliers) },
          {
            title: "Resultado",
            num: true,
            strong: true,
            render: (m) => h("span", { class: m.result < 0 ? "loss" : "" }, money(m.result)),
          },
        ],
        r.months,
        {
          footer: {
            month: "",
            sales: r.sales,
            sales_count: r.months.reduce((s, m) => s + m.sales_count, 0),
            clients: r.clients.length,
            suppliers: r.suppliers,
            result: r.result,
            total: true,
          },
        },
      ),
    ),
    h(
      "div",
      { class: "cols" },
      panel(
        { title: "Clientes", aside: "quem mais comprou" },
        dataTable(
          [
            { title: "Cliente", render: (c) => [c.name, c.at_cost ? h("span", {}, " ", pill("sem lucro")) : null] },
            { title: "Pix", num: true, render: (c) => c.count, muted: () => true },
            { title: "Total", num: true, strong: true, render: (c) => money(c.total) },
            { title: "Último", render: (c) => dateBr(c.last_day), muted: () => true },
          ],
          r.clients,
        ),
      ),
      panel(
        { title: "Fornecedores" },
        dataTable(
          [
            { title: "Fornecedor", render: (s) => s.name },
            { title: "Pix", num: true, render: (s) => s.count, muted: () => true },
            { title: "Total", num: true, strong: true, render: (s) => money(s.total) },
            { title: "Último", render: (s) => dateBr(s.last_day), muted: () => true },
          ],
          r.suppliers_list,
        ),
      ),
    ),
  );
}

function howPanel() {
  return disclosure(
    { title: "Como funciona" },
    rows([
      ["Pessoas", "quem é cada um, por direção: o que você marcou ou, se nada, a categoria da Conta corrente"],
      ["Venda", "Pix de cliente com valor de revenda e Pix para fornecedor até 5 dias antes ou depois"],
      ["Valor de revenda", "unidades de R$ 25 e/ou R$ 35 (modelos misturados), mais 0, 10 ou 15 de frete"],
      ["Cliente sem lucro", "compra a preço de custo (unidades de R$ 25 e/ou R$ 40) e o seu ganho é só o frete"],
      ["Conferir", "cliente sem fornecedor perto ou com valor fora do padrão (amigo?), ou palpite de cliente novo"],
      ["Sua correção", "vale só para aquele Pix; Voltar ao calculado desfaz"],
      ["Fornecedor que é gasto seu", "marque como Pessoal: não conta como fornecedor perto de venda"],
      ["Fica de fora", "Pix entre contas suas, dinheiro das vendas (Pix seu), Pix devolvido e pagamento por QR"],
      ["Onde fica", "data/conta/pix_papeis.json (fora do git)"],
    ]),
  );
}
