/**
 * Entradas · Revenda: produtos comprados prontos e revendidos por fora.
 * Pedido ao fornecedor (itens + frete pago) e venda ao cliente (preço + frete cobrado), por formulário.
 * Lucro = recebido dos clientes - pago aos fornecedores. Sem custo médio. Cálculo no servidor.
 * Cliente "Eu" = ficou com você: só a quantidade.
 */

import { del, put } from "/assets/js/core/api.js";
import { h } from "/assets/js/core/dom.js";
import { competence, dateBr, money } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  confirmButton,
  dataTable,
  disclosure,
  empty,
  field,
  formGrid,
  moneyInput,
  page,
  pageHead,
  panel,
  pill,
  preview,
  readReais,
  reais,
  rows,
  screen,
  tabs,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/revenda";

const same = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();

export async function mount(root, { get, post, path = [] }) {
  // links diretos: #/revenda/vendas, #/revenda/pedidos, #/revenda/fornecedores, #/revenda/vendas/registrar, #/revenda/pedidos/registrar
  const section = ["vendas", "pedidos", "fornecedores"].includes(path[0]) ? path[0] : "resumo";
  const form = path[1] === "registrar" ? (section === "pedidos" ? "order" : "sale") : null;
  // supplier: o fornecedor aberto no formulário; editing: o pedido ou a venda sendo alterado;
  // returnTo: o formulário que volta depois de cadastrar um fornecedor (o do pedido)
  const ui = { section, form, messages: [], supplier: null, editing: null, returnTo: null };

  const view = screen(root, {
    load: () => get(`${API}/resumo`),
    draw: (data) => draw(data, ui, actions),
    auto: false, // tem formulário: não recarregar sozinho no meio da digitação
  });

  const actions = {
    refresh: () => view.refresh(),
    set(patch) {
      Object.assign(ui, patch);
      view.redraw();
    },
    async save(kind, body, id) {
      const result = id ? await put(`${API}/${kind}/${id}`, body) : await post(`${API}/${kind}`, body);
      ui.form = kind === "fornecedores" ? ui.returnTo : null;
      ui.returnTo = null;
      ui.editing = null;
      ui.messages = [alert(result.message, "ok")];
      await view.refresh();
    },
    /** Já confirmado na tela (confirmButton): apaga e mostra o resultado. */
    async remove(kind, id) {
      try {
        ui.messages = [alert((await del(`${API}/${kind}/${id}`)).message, "ok")];
      } catch (error) {
        ui.messages = [alert(error.message, "error")];
      }
      await view.refresh();
    },
  };

  await view.refresh();
  return view;
}

// ---- estrutura ---------------------------------------------------------------------------

function draw(data, ui, act) {
  return page(
    pageHead({
      eyebrow: "Entradas",
      title: "Revenda",
      sub: "Lucro = o que os clientes pagaram menos o que você pagou aos fornecedores",
      actions: sectionAction(ui.section, act),
    }),
    tabs(
      [
        { value: "resumo", label: "Resumo" },
        { value: "vendas", label: "Vendas", count: data.sales.length },
        { value: "pedidos", label: "Pedidos", count: data.orders.length },
        { value: "fornecedores", label: "Fornecedores", count: data.registry.filter((s) => s.id).length },
      ],
      ui.section,
      (section) => act.set({ section, messages: [], supplier: null, editing: null, form: null }),
    ),
    alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn"))),
    ui.form === "sale" ? saleForm(data, act, ui.editing) : null,
    ui.form === "order" ? orderForm(data, act, ui.editing) : null,
    ui.form === "supplier" ? supplierForm(ui.supplier, act) : null,
    ui.section === "vendas" ? salesSection(data, act) : null,
    ui.section === "pedidos" ? ordersSection(data, act) : null,
    ui.section === "fornecedores" ? suppliersSection(data, act) : null,
    ui.section === "resumo" ? summarySection(data) : null,
    howPanel(),
  );
}

/** Cada aba tem só o botão do que ela mostra. */
function sectionAction(section, act) {
  const [label, form] =
    {
      vendas: ["Registrar venda", "sale"],
      pedidos: ["Novo pedido", "order"],
      fornecedores: ["Novo fornecedor", "supplier"],
    }[section] ?? [];
  if (!label) return [];
  const open = () => act.set({ form, editing: null, supplier: null, messages: [] });
  return [button(label, open, { variant: "primary" })];
}

// ---- formulários -------------------------------------------------------------------------

function errorBox() {
  const box = h("div", { class: "gap-top" });
  const show = (message) => {
    box.replaceChildren(alert(message, "error"));
    box.scrollIntoView({ block: "center" }); // não salvou: o motivo nunca fica fora da tela
  };
  return { box, show, clear: () => box.replaceChildren() };
}

function listInput(id, values, attrs) {
  const input = h("input", { type: "text", list: id, autocomplete: "off", ...attrs });
  const datalist = h("datalist", { id }, ...values.map((value) => h("option", { value })));
  return { input, datalist };
}

/** Preço que já vem na venda: o último cobrado deste cliente; cliente novo, o que você mais usa. */
function usualPrice(data, customer) {
  const sold = data.sales.filter((x) => !x.for_me);
  const last = sold.find((x) => same(x.customer, customer));
  if (last) return last.unit_price;
  const times = new Map();
  for (const x of sold) times.set(x.unit_price, (times.get(x.unit_price) ?? 0) + 1);
  return [...times].sort((a, b) => b[1] - a[1])[0]?.[0] ?? null;
}

function submitWith(form, submit, errors, send) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errors.clear();
    submit.disabled = true;
    try {
      const problem = await send();
      if (problem) {
        errors.show(problem);
        submit.disabled = false;
      }
    } catch (error) {
      errors.show(error.message);
      submit.disabled = false;
    }
  });
}

function saleForm(data, act, editing) {
  const s = editing ?? {};
  const customer = listInput("revenda-clientes", [data.self_name, ...data.customers.map((c) => c.name)], {
    placeholder: `nome e sobrenome do Pix, ou "${data.self_name}" se ficou com você`,
    value: s.customer ?? "",
  });
  const qty = h("input", { type: "number", min: 1, step: 1, value: s.quantity ?? 1 });
  const price = moneyInput({ value: s.for_me ? null : s.unit_price });
  const freight = moneyInput({ value: s.id && !s.for_me ? s.freight : data.default_freight });
  const order = orderSelect(data, s);
  const day = h("input", { type: "date", value: s.day ?? data.today }); // pode ser futura: venda combinada
  const note = h("input", { type: "text", placeholder: "opcional", value: s.note ?? "" });
  const summary = preview();
  const errors = errorBox();
  let touchedPrice = Boolean(s.id); // a pessoa digitou o preço (ou está editando): não sobrescrever

  const forMe = () => same(customer.input.value, data.self_name);
  const priceField = field("Vendeu cada um por", price, {
    hint: "já vem preenchido; mude só se cobrou diferente",
  });
  const freightField = field("Frete cobrado", freight);
  function suggestPrice() {
    if (touchedPrice || forMe()) return;
    price.value = reais(usualPrice(data, customer.input.value));
  }
  function update() {
    const n = Math.max(1, Number(qty.value) || 1);
    const me = forMe();
    priceField.hidden = me; // ficou com você: só a quantidade
    freightField.hidden = me;
    const unit = readReais(price.value);
    const received = me ? 0 : unit != null ? unit * n + (readReais(freight.value) ?? 0) : null;
    summary.replaceChildren(...saleSummary(received, me), order.after(n));
  }
  customer.input.addEventListener("change", () => {
    suggestPrice();
    update();
  });
  price.addEventListener("input", () => {
    touchedPrice = true;
    update();
  });
  for (const input of [qty, freight]) input.addEventListener("input", update);
  order.select.addEventListener("change", update);

  const submit = button(s.id ? "Salvar alteração" : "Salvar venda", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    customer.datalist,
    formGrid(
      [
        field("Cliente", customer.input, {
          wide: true,
          hint: `fica nome e sobrenome, como no Pix · "${data.self_name}" = ficou com você`,
        }),
        field("De qual pedido saiu", order.select, { wide: true }),
        field("Quantidade", qty),
        priceField,
        freightField,
        field("Data", day, { hint: "pode ser futura" }),
        field("Observação", note),
      ],
      [button("Cancelar", () => act.set({ form: null, editing: null })), submit],
      summary,
    ),
    errors.box,
  );
  submitWith(form, submit, errors, async () => {
    const n = Number(qty.value);
    const me = forMe();
    const problem = saleProblem(customer.input.value, n, me ? 0 : readReais(price.value));
    if (problem) return problem;
    await act.save(
      "vendas",
      {
        cliente: customer.input.value,
        produto: data.product,
        quantidade: n,
        preco_unitario: me ? "" : price.value,
        frete: me ? "" : freight.value,
        data: day.value || null,
        observacao: note.value,
        pedido: Number(order.select.value) || null,
      },
      s.id,
    );
    return null;
  });
  suggestPrice();
  update();
  queueMicrotask(() => customer.input.focus({ preventScroll: true }));
  const title = s.id ? `Editar venda de ${dateBr(s.day)}` : "Registrar venda";
  return panel({ title, aside: "recebido por Pix", variant: "form" }, form);
}

/** Escolha do pedido de onde saiu a venda: já vem no mais antigo que ainda tem sobra. */
function orderSelect(data, sale) {
  const own = (o) => (sale.orders ?? []).filter((p) => p.order_id === o.id).reduce((n, p) => n + p.units, 0);
  const free = (o) => o.left + own(o); // ao editar, as unidades desta venda voltam a estar livres
  const options = data.orders.filter((o) => free(o) > 0 || o.id === sale.order_id).reverse();
  const current = sale.id ? sale.order_id : options[0]?.id;
  const select = h(
    "select",
    { "aria-label": "De qual pedido saiu" },
    ...options.map((o) =>
      h(
        "option",
        { value: o.id, selected: o.id === current },
        `${dateBr(o.day)} · ${o.supplier} · ${free(o)} de ${o.units} livre(s)`,
      ),
    ),
    h(
      "option",
      { value: "", selected: current == null },
      options.length ? "Automático: o mais antigo com sobra" : "Nenhum pedido com sobra",
    ),
  );
  /** Como fica o pedido depois desta venda. */
  const after = (n) => {
    const o = options.find((x) => String(x.id) === select.value);
    if (!o) return h("span", { class: "muted" }, options.length ? "" : "Falta registrar o pedido destas unidades");
    const rest = free(o) - n;
    if (rest < 0) return h("span", { class: "loss" }, `Passa ${-rest} un. do pedido: saem de outro que tenha sobra`);
    return h("span", { class: "muted" }, rest ? `Sobram ${rest} un. do pedido` : "Vende o pedido todo");
  };
  return { select, after };
}

/** Primeiro problema da venda antes de enviar (o servidor confere de novo). */
function saleProblem(customer, n, price) {
  if (!customer.trim()) return "Informe o cliente.";
  if (!Number.isInteger(n) || n < 1) return "Quantidade inválida.";
  if (price == null) return "Informe o preço por unidade (ex.: 15,00).";
  return null;
}

/** Resumo ao vivo da venda: quanto você recebe. */
function saleSummary(received, forMe) {
  if (forMe) return [h("span", {}, "Fica com você: nada a receber")];
  return received != null ? [h("span", {}, "Recebe ", h("b", {}, money(received)))] : [];
}

/** Primeiro problema do pedido antes de enviar (o servidor confere de novo, com a regra do fornecedor). */
function orderProblem(supplier, items) {
  if (!supplier) return "Escolha o fornecedor (ou cadastre um novo).";
  if (!items.length) return "Inclua pelo menos uma linha no pedido.";
  for (const [index, i] of items.entries()) {
    const label = `Linha ${index + 1}`;
    const n = Number(i.qty.value);
    if (!Number.isInteger(n) || n < 1) return `${label}: quantidade inválida.`;
    if (readReais(i.unitCost.value) == null) return `${label}: informe o custo por unidade (ex.: 25,00).`;
  }
  return null;
}

const NEW_SUPPLIER = "__novo__";

function supplierSelect(data, current) {
  const registered = data.registry.filter((s) => s.id);
  const select = h(
    "select",
    { "aria-label": "Fornecedor" },
    h("option", { value: "" }, "Escolha o fornecedor"),
    ...registered.map((s) => h("option", { value: s.name, selected: same(s.name, current ?? "") }, s.name)),
    h("option", { value: NEW_SUPPLIER }, "+ Cadastrar novo fornecedor"),
  );
  return { select, profile: () => registered.find((s) => same(s.name, select.value)) };
}

function orderForm(data, act, editing) {
  const o = editing ?? {};
  const supplier = supplierSelect(data, o.supplier);
  const freight = moneyInput({ value: o.freight });
  const day = h("input", { type: "date", value: o.day ?? data.today }); // pedido pode ser para um dia futuro
  const note = h("input", { type: "text", placeholder: "opcional", value: o.note ?? "" });
  const list = h("div", { class: "stack" });
  const supplierHint = h("div", { class: "fine" });
  const items = [];
  const summary = preview();
  const errors = errorBox();

  function onlyCost() {
    const costs = supplier.profile()?.unit_costs ?? [];
    return costs.length === 1 ? costs[0] : null;
  }

  function addItem(quantity = 1, cost = null) {
    const qty = h("input", { type: "number", min: 1, step: 1, value: quantity });
    const unitCost = moneyInput({ value: cost ?? onlyCost() });
    const item = { qty, unitCost };
    const remove = button(
      "Tirar",
      () => {
        items.splice(items.indexOf(item), 1);
        row.remove();
        update();
      },
      { small: true },
    );
    const row = h(
      "div",
      { class: "form-row" },
      field("Quantidade", qty),
      field("Você paga em cada um", unitCost),
      remove,
    );
    for (const input of [qty, unitCost]) input.addEventListener("input", update);
    items.push(item);
    list.append(row);
    update();
    return item;
  }

  function update() {
    const lines = items.map((i) => ({ n: Math.max(1, Number(i.qty.value) || 1), cost: readReais(i.unitCost.value) }));
    const units = lines.reduce((s, l) => s + l.n, 0);
    const known = lines.filter((l) => l.cost != null);
    const total = known.reduce((s, l) => s + l.cost * l.n, 0) + (readReais(freight.value) ?? 0);
    summary.replaceChildren(
      ...[
        known.length ? h("span", {}, "Total do pedido ", h("b", {}, money(total))) : null,
        h("span", { class: "muted" }, `${units} chaveiro(s)`),
        known.length ? null : h("span", { class: "muted" }, "Informe o custo por unidade"),
      ].filter(Boolean),
    );
  }
  function onSupplier() {
    if (supplier.select.value === NEW_SUPPLIER) {
      act.set({ form: "supplier", supplier: null, returnTo: "order", editing: null });
      return;
    }
    const p = supplier.profile();
    const cost = onlyCost();
    for (const i of items) if (cost != null && !i.unitCost.value) i.unitCost.value = reais(cost);
    supplierHint.replaceChildren(p ? supplierRule(p) : "");
    update();
  }
  freight.addEventListener("input", update);
  supplier.select.addEventListener("change", onSupplier);

  const submit = button(o.id ? "Salvar alteração" : "Salvar pedido", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    formGrid(
      [
        field("Fornecedor", h("div", { class: "stack" }, supplier.select, supplierHint), { wide: true }),
        field("Frete pago", freight, { hint: "do pedido inteiro (mesmo se pago em outro Pix)" }),
        field("Data", day),
        field("Observação", note),
      ],
      [],
    ),
    h(
      "div",
      { class: "stack gap-top" },
      list,
      h(
        "div",
        {},
        button("+ Outro custo", () => addItem().qty.focus()),
      ),
    ),
    formGrid([], [button("Cancelar", () => act.set({ form: null, editing: null })), submit], summary),
    errors.box,
  );
  submitWith(form, submit, errors, async () => {
    const problem = orderProblem(supplier.profile()?.name, items);
    if (problem) return problem;
    await act.save(
      "pedidos",
      {
        fornecedor: supplier.select.value,
        itens: items.map((i) => ({
          produto: data.product,
          quantidade: Number(i.qty.value),
          custo_unitario: i.unitCost.value,
        })),
        frete: freight.value || "0",
        data: day.value || null,
        observacao: note.value,
      },
      o.id,
    );
    return null;
  });
  for (const i of o.items ?? [{ quantity: 1, unit_cost: null }]) addItem(i.quantity, i.unit_cost);
  if (o.supplier) onSupplier();
  queueMicrotask(() => supplier.select.focus({ preventScroll: true }));
  const title = o.id ? `Editar pedido de ${dateBr(o.day)}` : "Novo pedido ao fornecedor";
  return panel({ title, aside: "chaveiros: só o custo importa", variant: "form" }, form);
}

// ---- resumo ------------------------------------------------------------------------------

function summarySection(data) {
  const t = data.totals;
  if (!data.orders.length && !data.sales.length) {
    return panel(
      { title: "Nada registrado ainda" },
      empty("Comece pela aba Pedidos (o que você comprou do fornecedor) e depois registre cada cliente na aba Vendas."),
    );
  }
  return page(
    tiles(
      tile({
        label: "Lucro",
        value: h("span", { class: t.profit < 0 ? "loss" : "" }, money(t.profit)),
        variant: "hero",
        foot: t.on_hand ? `recebeu − pagou · ainda faltam vender ${t.on_hand} un.` : "recebeu − pagou · tudo vendido",
      }),
      tile({
        label: "Você recebeu",
        value: money(t.received),
        foot: `${t.sales} venda(s) · ${t.units_sold} un. · ${money(t.freight_charged)} de frete`,
      }),
      tile({
        label: "Você pagou",
        value: money(t.spent),
        foot: `${t.orders} pedido(s) · ${t.units_ordered} un. · ${money(t.freight_paid)} de frete`,
      }),
      tile({
        label: "Ficou com você",
        value: `${t.for_me_units} un.`,
        foot: `registre como venda para "${data.self_name}"`,
      }),
    ),
    nextPanel(data),
    data.months.length ? monthsPanel(data) : null,
    h(
      "div",
      { class: "cols" },
      panel(
        { title: "Clientes", aside: "quem mais comprou" },
        dataTable(
          [
            { title: "Cliente", render: (c) => c.name },
            {
              title: "Compras",
              num: true,
              render: (c) => (c.units === c.sales ? c.sales : `${c.sales} (${c.units} un.)`),
            },
            { title: "Pagou", num: true, strong: true, render: (c) => money(c.received) },
          ],
          data.customers,
          { emptyText: "Nenhuma venda ainda." },
        ),
      ),
      panel(
        { title: "Fornecedores" },
        dataTable(
          [
            { title: "Fornecedor", render: (s) => s.name },
            { title: "Pedidos", num: true, render: (s) => `${s.orders} (${s.units} un.)` },
            { title: "Pago", num: true, strong: true, render: (s) => money(s.spent) },
            { title: "Último", render: (s) => dateBr(s.last_order), muted: () => true },
          ],
          data.suppliers,
          { emptyText: "Nenhum pedido ainda." },
        ),
      ),
    ),
  );
}

/** Pedidos e vendas com data futura: entram nos números de cima só quando o dia chegar. */
function nextPanel(data) {
  const t = data.totals;
  const coming = [
    ...data.sales.filter((s) => s.day > data.today).map((s) => ({ ...s, sale: true, who: s.customer, n: s.quantity })),
    ...data.orders.filter((o) => o.day > data.today).map((o) => ({ ...o, who: o.supplier, n: o.units })),
  ].sort((a, b) => a.day.localeCompare(b.day));
  if (!coming.length) return null;
  return panel(
    {
      title: "Marcado para os próximos dias",
      aside: `a receber ${money(t.to_receive)} · a pagar ${money(t.to_pay)}`,
      foot: `Se tudo acontecer, o lucro vai para ${money(t.profit + t.to_receive - t.to_pay)}.`,
    },
    dataTable(
      [
        { title: "Data", render: (x) => dateBr(x.day) },
        { title: "", render: (x) => pill(x.sale ? "venda" : "pedido", "projected") },
        { title: "Quem", render: (x) => x.who },
        { title: "Qtd", num: true, render: (x) => x.n },
        { title: "A receber", num: true, strong: true, render: (x) => (x.sale ? money(x.received) : "-") },
        { title: "A pagar", num: true, strong: true, render: (x) => (x.sale ? "-" : money(x.total)) },
      ],
      coming,
    ),
  );
}

/** Data na lista, com a etiqueta de quem ainda vai acontecer. */
const listDay = (x, data) => [dateBr(x.day), x.day > data.today ? [" ", pill("marcado", "projected")] : null].flat();

/** Pagou, recebeu e lucrou em cada mês. Pedido pago num mês e vendido no outro aparece em cada mês como foi. */
function monthsPanel(data) {
  const profit = (m) => h("span", { class: m.profit < 0 ? "loss" : "pos" }, money(m.profit));
  return panel(
    { title: "Por mês", aside: "lucro = recebeu − pagou no mês" },
    dataTable(
      [
        { title: "Mês", render: (m) => competence(m.month) },
        { title: "Você pagou", num: true, render: (m) => money(m.spent) },
        { title: "Você recebeu", num: true, render: (m) => money(m.received) },
        { title: "Lucro", num: true, strong: true, render: profit },
      ],
      [...data.months].reverse(),
    ),
  );
}

// ---- listas ------------------------------------------------------------------------------

function rowActions(edit, remove, label) {
  return h(
    "div",
    { class: "actions" },
    button("Editar", edit, { small: true }),
    confirmButton("Apagar", `Apagar ${label}?`, remove),
  );
}

/** De qual pedido saiu a venda (pode ser mais de um). */
function saleOrders(s, data) {
  return s.orders.map((p) => {
    const o = data.orders.find((x) => x.id === p.order_id);
    if (!o) return h("div", {}, pill(`${p.units} un. sem pedido`, "warn"));
    const units = s.orders.length > 1 ? ` (${p.units})` : "";
    return h("div", { class: "nowrap" }, `${dateBr(o.day).slice(0, 5)} · ${o.supplier}${units}`);
  });
}

function salesSection(data, act) {
  return panel(
    { title: "Vendas", aside: "da mais recente para a mais antiga" },
    dataTable(
      [
        { title: "Data", render: (s) => listDay(s, data) },
        { title: "Cliente", render: (s) => [s.customer, s.note ? h("div", { class: "fine" }, s.note) : null] },
        { title: "Pedido", render: (s) => saleOrders(s, data) },
        { title: "Qtd", num: true, render: (s) => s.quantity },
        {
          title: "Preço/un.",
          num: true,
          render: (s) => (s.for_me ? pill("ficou com você") : money(s.unit_price)),
          muted: () => true,
        },
        { title: "Frete", num: true, render: (s) => money(s.freight), muted: () => true },
        { title: "Recebido", num: true, strong: true, render: (s) => money(s.received) },
        {
          title: "",
          num: true,
          render: (s) =>
            rowActions(
              () => act.set({ form: "sale", editing: s, messages: [] }),
              () => act.remove("vendas", s.id),
              `a venda de ${s.quantity} para ${s.customer}`,
            ),
        },
      ],
      data.sales,
      { emptyText: "Nenhuma venda registrada. Use Registrar venda." },
    ),
  );
}

/** As vendas que saíram do pedido, para abrir embaixo dele. */
function orderSales(o) {
  if (!o.sales.length) return h("span", { class: "fine" }, "Nenhuma venda deste pedido ainda.");
  const line = (s) =>
    h(
      "li",
      {},
      `${dateBr(s.day)} · ${s.for_me ? "ficou com você" : s.customer} · ${s.units} un.`,
      s.for_me ? "" : ` · ${money(s.received)}`,
      s.chosen ? "" : h("span", { class: "muted" }, " · pela ordem das datas"),
    );
  return h(
    "details",
    {},
    h("summary", {}, `Ver ${o.sales.length} venda(s) deste pedido`),
    h("ul", { class: "fine" }, ...o.sales.map(line)),
  );
}

function ordersSection(data, act) {
  const itemsText = (o) => o.items.map((i) => `${i.quantity} a ${money(i.unit_cost)}`).join(" + ");
  return panel(
    { title: "Pedidos aos fornecedores", aside: "do mais recente para o mais antigo" },
    dataTable(
      [
        { title: "Data", render: (o) => listDay(o, data) },
        { title: "Fornecedor", render: (o) => [o.supplier, o.note ? h("div", { class: "fine" }, o.note) : null] },
        {
          title: "Pediu",
          num: true,
          render: (o) => [
            h("b", {}, o.units),
            ...o.items.map((i) => h("div", { class: "fine nowrap" }, `${i.quantity} a ${money(i.unit_cost)}`)),
          ],
        },
        {
          title: "Vendeu",
          num: true,
          render: (o) => [o.sold, o.for_me ? h("div", { class: "fine nowrap" }, `+ ${o.for_me} com você`) : null],
        },
        { title: "Sobrou", num: true, render: (o) => (o.left ? pill(`${o.left} un.`, "warn") : pill("nada", "ok")) },
        {
          title: "Pagou",
          num: true,
          render: (o) => [
            money(o.total),
            h("div", { class: "fine nowrap" }, o.day > data.today ? "a pagar" : `frete ${money(o.freight)}`),
          ],
        },
        {
          title: "Recebeu",
          num: true,
          render: (o) => [
            money(o.received),
            o.to_receive ? h("div", { class: "fine nowrap" }, `+ ${money(o.to_receive)} a receber`) : null,
          ],
        },
        {
          title: "Lucro",
          num: true,
          strong: true,
          render: (o) => [
            h("span", { class: o.profit < 0 ? "loss" : "pos" }, money(o.profit)),
            o.to_receive || o.day > data.today ? h("div", { class: "fine nowrap" }, "com o que está marcado") : null,
          ],
        },
        {
          title: "",
          num: true,
          render: (o) =>
            rowActions(
              () => act.set({ form: "order", editing: o, messages: [] }),
              () => act.remove("pedidos", o.id),
              `o pedido de ${itemsText(o)} (${o.supplier})`,
            ),
        },
      ],
      data.orders,
      { emptyText: "Nenhum pedido registrado. Use Novo pedido.", detail: orderSales },
    ),
  );
}

// ---- fornecedores ------------------------------------------------------------------------

const moneyList = (values) => values.map((v) => money(v)).join(" ou ");

/** A regra do fornecedor numa linha: preço e mínimo. */
function supplierRule(s) {
  const parts = [
    s.unit_costs.length ? `${moneyList(s.unit_costs)} por unidade` : "sem preço fixo",
    s.min_units ? `mínimo ${s.min_units} un.` : "",
  ];
  return parts.filter(Boolean).join(" · ");
}

function suppliersSection(data, act) {
  return panel(
    {
      title: "Fornecedores",
    },
    h(
      "p",
      { class: "fine" },
      "Como cada um cobra: serve para conferir os pedidos. Mudar o nome aqui muda também nos pedidos.",
    ),
    dataTable(
      [
        {
          title: "Fornecedor",
          render: (s) => [
            s.name,
            s.id ? null : [" ", pill("sem cadastro", "warn")],
            s.pix_names.length ? h("div", { class: "fine" }, `no extrato: ${s.pix_names.join(" · ")}`) : null,
          ],
        },
        {
          title: "Como cobra",
          render: (s) => [s.id ? supplierRule(s) : "-", s.note ? h("div", { class: "fine" }, s.note) : null],
        },
        { title: "Pedidos", num: true, render: (s) => (s.orders ? `${s.orders} (${s.units} un.)` : "-") },
        { title: "Pago", num: true, strong: true, render: (s) => (s.orders ? money(s.spent) : "-") },
        { title: "Último", render: (s) => (s.last_order ? dateBr(s.last_order) : "-"), muted: () => true },
        {
          title: "",
          num: true,
          render: (s) =>
            h(
              "div",
              { class: "actions" },
              button(s.id ? "Editar" : "Cadastrar", () => act.set({ form: "supplier", supplier: s, messages: [] }), {
                small: true,
              }),
              s.id
                ? confirmButton("Apagar", `Apagar o fornecedor ${s.name} do cadastro?`, () =>
                    act.remove("fornecedores", s.id),
                  )
                : null,
            ),
        },
      ],
      data.registry,
      { emptyText: "Nenhum fornecedor ainda. Use Novo fornecedor." },
    ),
  );
}

function supplierForm(current, act) {
  const s = current ?? {};
  const decimal = (v) => (v ? reais(v) : "");
  const input = (value, attrs = {}) => h("input", { type: "text", value: value ?? "", ...attrs });
  const name = input(s.name, { placeholder: "ex.: Loja Exemplo" });
  const costs = input((s.unit_costs ?? []).map(decimal).join("; "), { placeholder: "ex.: 25; 30" });
  const minimum = h("input", { type: "number", min: 0, step: 1, value: s.min_units ?? 0 });
  const pix = input((s.pix_names ?? []).join("; "), { placeholder: "ex.: LOJA EXEMPLO LTDA" });
  const note = input(s.note, { placeholder: "ex.: 20+ a R$ 25; 10 a 19 a R$ 30" });
  const errors = errorBox();
  const submit = button("Salvar fornecedor", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    formGrid(
      [
        field("Nome", name, { hint: "como aparece nos pedidos" }),
        field("Preço por unidade", costs, { hint: "um ou mais, separados por ;" }),
        field("Pedido mínimo (un.)", minimum, { hint: "0 = sem mínimo" }),
        field("Nome no extrato", pix, { wide: true, hint: "quem recebe o Pix; mais de um, separe com ;" }),
        field("Regra em palavras", note, { wide: true }),
      ],
      [button("Cancelar", () => act.set({ form: null, supplier: null })), submit],
    ),
    errors.box,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errors.clear();
    if (!name.value.trim()) return errors.show("Informe o nome do fornecedor.");
    submit.disabled = true;
    try {
      await act.save("fornecedores", {
        id: s.id ?? 0,
        nome: name.value,
        custos_unitarios: costs.value,
        minimo: Number(minimum.value) || 0,
        nomes_pix: pix.value,
        observacao: note.value,
      });
    } catch (error) {
      errors.show(error.message);
      submit.disabled = false;
    }
  });
  queueMicrotask(() => name.focus({ preventScroll: true }));
  const title = s.id ? `Editar ${s.name}` : s.name ? `Cadastrar ${s.name}` : "Novo fornecedor";
  return panel({ title, aside: "como ele cobra", variant: "form" }, form);
}

function howPanel() {
  return disclosure(
    { title: "Como é calculado" },
    rows([
      ["Produto", "chaveiro: o tipo não importa, só quanto custou"],
      [
        "Fornecedor",
        "escolhido do cadastro; o pedido segue a regra dele (preço e mínimo); o frete é o que você digitar",
      ],
      ["Você pagou", "tudo que foi aos fornecedores: chaveiros + frete dos pedidos"],
      ["Você recebeu", "preço por unidade × quantidade + frete cobrado"],
      ["Lucro", "o que recebeu − o que pagou, sem média nem estimativa"],
      ["Lucro do pedido", "o que as vendas dele renderam − o que ele custou, com os fretes"],
      [
        "De qual pedido saiu",
        "o que você escolher na venda; sem escolha, o pedido mais antigo que ainda tem sobra (dá para trocar em Editar)",
      ],
      ["Cliente “Eu”", "ficou com você: só a quantidade; nada a receber"],
      ["Compra só sua", "não entra aqui: vai em Gastos (Redução de danos)"],
      ["Onde fica", "data/revenda/revenda.json (fora do git)"],
    ]),
  );
}
