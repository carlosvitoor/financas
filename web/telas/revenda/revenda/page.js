/**
 * Entradas · Revenda: produtos comprados prontos e revendidos por fora.
 * Pedido ao fornecedor (itens + frete pago) e venda ao cliente (preço + frete cobrado), por formulário.
 * Lucro de uma venda = recebido - quantidade x custo por unidade (com o frete do pedido). Cálculo no servidor.
 * Cliente "Eu" = ficou com você: só a quantidade; o custo sai do lucro.
 */

import { del, put } from "/assets/js/core/api.js";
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
  empty,
  field,
  formGrid,
  page,
  pageHead,
  panel,
  pill,
  preview,
  rows,
  screen,
  stamp,
  tabs,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/revenda";
const COLORS = { cost: "var(--cat-outros)", forMe: "var(--cat-13)", profit: "var(--ok)", loss: "var(--danger)" };

/** "12,50" -> 12.5 (mesma regra do servidor, para o resumo ao vivo). */
function toNumber(text) {
  let raw = String(text ?? "").replace(/R\$|\s/g, "");
  if (raw.includes(",")) raw = raw.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(raw)) raw = raw.replace(/\./g, "");
  const value = Number(raw);
  return raw && Number.isFinite(value) ? value : null;
}
const toInput = (value) => (value == null ? "" : value.toFixed(2).replace(".", ","));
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
      view.refresh();
    },
    async save(kind, body, id) {
      const result = id ? await put(`${API}/${kind}/${id}`, body) : await post(`${API}/${kind}`, body);
      ui.form = kind === "fornecedores" ? ui.returnTo : null;
      ui.returnTo = null;
      ui.editing = null;
      ui.messages = [alert(result.message, "ok")];
      await view.refresh();
    },
    async remove(kind, id, label) {
      if (!window.confirm(`Apagar ${label}?`)) return;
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
  const t = data.totals;
  return page(
    pageHead({
      eyebrow: "Entradas",
      title: "Revenda",
      sub: "Produtos comprados prontos e revendidos · lucro = recebido (produto + frete) menos o custo com o frete do pedido",
      actions: [
        stamp(),
        button("Atualizar", act.refresh),
        button("Novo pedido", () => act.set({ form: "order", editing: null, messages: [] })),
        button("Registrar venda", () => act.set({ form: "sale", editing: null, messages: [] }), {
          variant: "primary",
        }),
      ],
    }),
    tabs(
      [
        { value: "resumo", label: "Resumo" },
        { value: "vendas", label: "Vendas", count: t.sales },
        { value: "pedidos", label: "Pedidos", count: t.orders },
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

// ---- formulários -------------------------------------------------------------------------

function errorBox() {
  const box = h("div", { style: "margin-top:12px" });
  return { box, show: (message) => box.replaceChildren(alert(message, "error")), clear: () => box.replaceChildren() };
}

function listInput(id, values, attrs) {
  const input = h("input", { type: "text", list: id, autocomplete: "off", ...attrs });
  const datalist = h("datalist", { id }, ...values.map((value) => h("option", { value })));
  return { input, datalist };
}

/** O produto é um só (chaveiro): o custo por unidade é a média de tudo que foi pedido. */
function product(data) {
  return data.products.find((p) => same(p.name, data.product)) ?? null;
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
  const price = h("input", {
    type: "text",
    inputmode: "decimal",
    placeholder: "0,00",
    value: s.for_me ? "" : toInput(s.unit_price),
  });
  const freight = h("input", {
    type: "text",
    inputmode: "decimal",
    value: toInput(s.id && !s.for_me ? s.freight : data.default_freight),
  });
  const day = h("input", { type: "date", value: s.day ?? data.today, max: data.today });
  const note = h("input", { type: "text", placeholder: "opcional", value: s.note ?? "" });
  const summary = preview();
  const errors = errorBox();
  let touchedPrice = Boolean(s.id); // a pessoa digitou o preço (ou está editando): não sobrescrever

  const forMe = () => same(customer.input.value, data.self_name);
  const priceField = field("Preço por unidade (R$)", price, { hint: "o que você cobrou desta pessoa" });
  const freightField = field("Frete cobrado (R$)", freight);
  function suggestPrice() {
    if (touchedPrice || forMe()) return;
    // último preço cobrado deste cliente; senão, o preço médio
    const last = data.sales.find((x) => same(x.customer, customer.input.value) && !x.for_me);
    const value = last?.unit_price ?? product(data)?.avg_price;
    price.value = value != null ? toInput(value) : "";
  }
  function update() {
    const n = Math.max(1, Number(qty.value) || 1);
    const me = forMe();
    priceField.hidden = me; // ficou com você: só a quantidade
    freightField.hidden = me;
    const unit = toNumber(price.value);
    const received = me ? 0 : unit != null ? unit * n + (toNumber(freight.value) ?? 0) : null;
    summary.replaceChildren(...saleSummary(product(data), n, received, me).filter(Boolean));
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

  const submit = button(s.id ? "Salvar alteração" : "Salvar venda", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    customer.datalist,
    formGrid(
      [
        field("Cliente", customer.input, {
          wide: true,
          hint: `fica nome e sobrenome, como no Pix · "${data.self_name}" = ficou com você, sai do lucro`,
        }),
        field("Quantidade", qty),
        priceField,
        freightField,
        field("Data", day),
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
    const problem = saleProblem(customer.input.value, n, me ? 0 : toNumber(price.value));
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
      },
      s.id,
    );
    return null;
  });
  suggestPrice();
  update();
  queueMicrotask(() => customer.input.focus());
  const title = s.id ? `Editar venda de ${dateBr(s.day)}` : "Registrar venda";
  return panel({ title, aside: "recebido por Pix", variant: "form" }, form);
}

/** Primeiro problema da venda antes de enviar (o servidor confere de novo). */
function saleProblem(customer, n, price) {
  if (!customer.trim()) return "Informe o cliente.";
  if (!Number.isInteger(n) || n < 1) return "Quantidade inválida.";
  if (price == null) return "Informe o preço por unidade (ex.: 15,00).";
  return null;
}

/** Resumo ao vivo da venda: recebido, custo e lucro (ou, se ficou com você, quanto sai do lucro). */
function saleSummary(p, n, received, forMe) {
  const cost = p?.unit_cost != null ? p.unit_cost * n : null;
  const perUnit = cost != null ? h("span", { class: "muted" }, ` (${money(p.unit_cost)}/un. em média)`) : null;
  if (cost == null) return [h("span", { class: "muted" }, "Sem pedido registrado: custo desconhecido")];
  if (forMe) return [h("span", {}, "Fica com você · sai do lucro ", h("b", { class: "loss" }, money(cost)), perUnit)];
  const profit = received != null ? received - cost : null;
  return [
    received != null ? h("span", {}, "Recebe ", h("b", {}, money(received))) : null,
    h("span", {}, "Custo ", h("b", {}, money(cost)), perUnit),
    profit != null ? h("span", {}, "Lucro ", h("b", { class: profit < 0 ? "loss" : "pos" }, money(profit))) : null,
  ];
}

/** Primeiro problema do pedido antes de enviar (o servidor confere de novo, com a regra do fornecedor). */
function orderProblem(supplier, items) {
  if (!supplier) return "Escolha o fornecedor (ou cadastre um novo).";
  if (!items.length) return "Inclua pelo menos uma linha no pedido.";
  for (const [index, i] of items.entries()) {
    const label = `Linha ${index + 1}`;
    const n = Number(i.qty.value);
    if (!Number.isInteger(n) || n < 1) return `${label}: quantidade inválida.`;
    if (toNumber(i.unitCost.value) == null) return `${label}: informe o custo por unidade (ex.: 25,00).`;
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
  const freight = h("input", { type: "text", inputmode: "decimal", placeholder: "0,00", value: toInput(o.freight) });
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
    const unitCost = h("input", {
      type: "text",
      inputmode: "decimal",
      placeholder: "0,00",
      value: toInput(cost ?? onlyCost()),
    });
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
      field("Custo por unidade (R$)", unitCost),
      remove,
    );
    for (const input of [qty, unitCost]) input.addEventListener("input", update);
    items.push(item);
    list.append(row);
    update();
    return item;
  }

  function update() {
    const lines = items.map((i) => ({ n: Math.max(1, Number(i.qty.value) || 1), cost: toNumber(i.unitCost.value) }));
    const units = lines.reduce((s, l) => s + l.n, 0);
    const known = lines.filter((l) => l.cost != null);
    const total = known.reduce((s, l) => s + l.cost * l.n, 0) + (toNumber(freight.value) ?? 0);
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
    if (p && !freight.value && p.freight_min === p.freight_max) freight.value = toInput(p.freight_min);
    const cost = onlyCost();
    for (const i of items) if (cost != null && !i.unitCost.value) i.unitCost.value = toInput(cost);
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
        field("Frete pago (R$)", freight, { hint: "do pedido inteiro (mesmo se pago em outro Pix)" }),
        field("Data", day),
        field("Observação", note),
      ],
      [],
    ),
    h(
      "div",
      { class: "stack", style: "margin-top:12px" },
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
  queueMicrotask(() => supplier.select.focus());
  const title = o.id ? `Editar pedido de ${dateBr(o.day)}` : "Novo pedido ao fornecedor";
  return panel({ title, aside: "chaveiros: só o custo importa", variant: "form" }, form);
}

// ---- resumo ------------------------------------------------------------------------------

function summarySection(data) {
  const t = data.totals;
  if (!t.orders && !t.sales) {
    return panel(
      { title: "Nada registrado ainda" },
      empty("Comece por Novo pedido (o que você comprou do fornecedor) e depois Registrar venda a cada cliente."),
    );
  }
  return page(
    tiles(
      tile({
        label: "Lucro até agora",
        value: h("span", { class: t.profit < 0 ? "loss" : "" }, money(t.profit)),
        variant: "hero",
        foot: [
          t.for_me_cost ? `já sem ${money(t.for_me_cost)} que ficou com você` : "",
          !t.for_me_cost && t.margin_pct != null ? `margem ${percent(t.margin_pct, 1)}` : "",
          `${t.sales} venda(s)`,
        ]
          .filter(Boolean)
          .join(" · "),
      }),
      tile({
        label: "Recebido dos clientes",
        value: money(t.received),
        foot: `${t.units_sold} un. vendida(s) · ${money(t.freight_charged)} de frete`,
      }),
      tile({
        label: "Pedidos aos fornecedores",
        value: money(t.spent),
        foot: `${t.orders} pedido(s) · ${t.units_ordered} un. · ${money(t.freight_paid)} de frete`,
      }),
      tile({
        label: "Ficou com você",
        value: `${t.for_me_units} un.`,
        foot: t.for_me_units
          ? `${money(t.for_me_cost)} pelo custo, já saiu do lucro`
          : `registre como venda para "${data.self_name}"`,
      }),
    ),
    data.months.length
      ? panel(
          { title: "Por mês", aside: "coluna = recebido; número = lucro" },
          columnsChart({ columns: columns(data), format: compact, labelSize: data.months.length > 12 ? 10 : 11.5 }),
          chips(
            chip(null, "Custo", { color: COLORS.cost }),
            t.for_me_units ? chip(null, "Ficou com você", { color: COLORS.forMe }) : null,
            chip(null, "Lucro", { color: COLORS.profit }),
            chip(null, "Prejuízo", { color: COLORS.loss }),
          ),
        )
      : null,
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
            { title: "Pagou", num: true, render: (c) => money(c.received) },
            { title: "Lucro", num: true, strong: true, render: (c) => money(c.profit) },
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

function columns(data) {
  const current = data.today.slice(0, 7);
  const multiYear = new Set(data.months.map((m) => m.month.slice(0, 4))).size > 1;
  return data.months.map((m) => {
    const salesProfit = m.profit + m.for_me_cost; // lucro das vendas antes do que ficou com você
    const cost = m.received - salesProfit;
    const lines = [
      `${competence(m.month)}: ${m.sales} venda(s)`,
      `Recebido ${money(m.received)}`,
      m.for_me_cost ? `Ficou com você −${money(m.for_me_cost)}` : null,
      `Lucro ${money(m.profit)}`,
      `Pedidos ${money(m.spent)}`,
    ];
    return {
      label: multiYear ? `${monthShort(m.month)}/${m.month.slice(2, 4)}` : monthShort(m.month),
      current: m.month === current,
      valueLabel: m.sales || m.for_me_cost ? compact(m.profit) : "",
      title: lines.filter(Boolean).join("\n"),
      segments: [
        { color: COLORS.cost, value: Math.min(cost, m.received) },
        { color: COLORS.forMe, value: Math.min(m.for_me_cost, Math.max(salesProfit, 0)) },
        { color: COLORS.profit, value: Math.max(m.profit, 0) },
        { color: COLORS.loss, value: Math.max(-m.profit, 0) },
      ],
    };
  });
}

// ---- listas ------------------------------------------------------------------------------

function rowActions(edit, remove) {
  return h(
    "div",
    { class: "actions" },
    button("Editar", edit, { small: true }),
    button("Apagar", remove, { small: true }),
  );
}

function salesSection(data, act) {
  return panel(
    { title: "Vendas", aside: "da mais recente para a mais antiga" },
    dataTable(
      [
        { title: "Data", render: (s) => dateBr(s.day) },
        { title: "Cliente", render: (s) => [s.customer, s.note ? h("div", { class: "fine" }, s.note) : null] },
        { title: "Qtd", num: true, render: (s) => s.quantity },
        {
          title: "Preço/un.",
          num: true,
          render: (s) => (s.for_me ? pill("ficou com você") : money(s.unit_price)),
          muted: () => true,
        },
        { title: "Frete", num: true, render: (s) => money(s.freight), muted: () => true },
        { title: "Recebido", num: true, render: (s) => money(s.received) },
        {
          title: "Lucro",
          num: true,
          strong: true,
          render: (s) => [
            s.unknown_cost ? pill("sem custo", "warn") : null,
            s.unknown_cost ? " " : null,
            h("span", { class: s.profit < 0 ? "loss" : "" }, money(s.profit)),
          ],
        },
        {
          title: "",
          num: true,
          render: (s) =>
            rowActions(
              () => act.set({ form: "sale", editing: s, messages: [] }),
              () => act.remove("vendas", s.id, `a venda de ${s.quantity} para ${s.customer}`),
            ),
        },
      ],
      data.sales,
      { emptyText: "Nenhuma venda registrada. Use Registrar venda." },
    ),
  );
}

function ordersSection(data, act) {
  const itemsText = (o) => o.items.map((i) => `${i.quantity} a ${money(i.unit_cost)}`).join(" + ");
  return panel(
    { title: "Pedidos aos fornecedores", aside: "do mais recente para o mais antigo" },
    dataTable(
      [
        { title: "Data", render: (o) => dateBr(o.day) },
        { title: "Fornecedor", render: (o) => [o.supplier, o.note ? h("div", { class: "fine" }, o.note) : null] },
        {
          title: "Chaveiros",
          render: (o) =>
            o.items.map((i) =>
              h(
                "div",
                { style: "white-space:nowrap" },
                `${i.quantity} `,
                h("span", { class: "muted" }, `a ${money(i.unit_cost)}`),
              ),
            ),
        },
        { title: "Unidades", num: true, render: (o) => o.units },
        { title: "Frete", num: true, render: (o) => money(o.freight), muted: () => true },
        { title: "Total", num: true, strong: true, render: (o) => money(o.total) },
        {
          title: "",
          num: true,
          render: (o) =>
            rowActions(
              () => act.set({ form: "order", editing: o, messages: [] }),
              () => act.remove("pedidos", o.id, `o pedido de ${itemsText(o)} (${o.supplier})`),
            ),
        },
      ],
      data.orders,
      { emptyText: "Nenhum pedido registrado. Use Novo pedido." },
    ),
  );
}

// ---- fornecedores ------------------------------------------------------------------------

const moneyList = (values) => values.map((v) => money(v)).join(" ou ");

/** A regra do fornecedor numa linha: preço, frete e mínimo. */
function supplierRule(s) {
  const parts = [
    s.unit_costs.length ? `${moneyList(s.unit_costs)} por unidade` : "sem preço fixo",
    s.freight_min === s.freight_max
      ? `frete ${money(s.freight_min)}`
      : `frete ${money(s.freight_min)} a ${money(s.freight_max)}`,
    s.min_units ? `mínimo ${s.min_units} un.` : "",
  ];
  return parts.filter(Boolean).join(" · ");
}

function suppliersSection(data, act) {
  return panel(
    {
      title: "Fornecedores",
      aside: button("Novo fornecedor", () => act.set({ form: "supplier", supplier: null, messages: [] }), {
        variant: "primary",
      }),
    },
    h(
      "p",
      { class: "fine" },
      "Como cada um cobra: serve para conferir os pedidos e, no Mapear Pix, para ler os Pix pagos a ele. Mudar o nome aqui muda também nos pedidos.",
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
                ? button("Apagar", () => act.remove("fornecedores", s.id, `o fornecedor ${s.name} do cadastro`), {
                    small: true,
                  })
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
  const decimal = (v) => (v ? toInput(v) : "");
  const input = (value, attrs = {}) => h("input", { type: "text", value: value ?? "", ...attrs });
  const name = input(s.name, { placeholder: "ex.: Loja Exemplo" });
  const costs = input((s.unit_costs ?? []).map(decimal).join("; "), { placeholder: "ex.: 25; 30" });
  const low = input(decimal(s.freight_min), { inputmode: "decimal", placeholder: "0,00" });
  const high = input(s.freight_max !== s.freight_min ? decimal(s.freight_max) : "", {
    inputmode: "decimal",
    placeholder: "igual ao mínimo",
  });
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
        field("Preço por unidade (R$)", costs, { hint: "um ou mais, separados por ;" }),
        field("Frete de (R$)", low),
        field("até (R$)", high, { hint: "vazio = frete fixo" }),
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
        frete_min: low.value,
        frete_max: high.value,
        minimo: Number(minimum.value) || 0,
        nomes_pix: pix.value,
        observacao: note.value,
      });
    } catch (error) {
      errors.show(error.message);
      submit.disabled = false;
    }
  });
  queueMicrotask(() => name.focus());
  const title = s.id ? `Editar ${s.name}` : s.name ? `Cadastrar ${s.name}` : "Novo fornecedor";
  return panel({ title, aside: "como ele cobra", variant: "form" }, form);
}

function howPanel() {
  return disclosure(
    { title: "Como é calculado" },
    rows([
      ["Produto", "chaveiro: o tipo não importa, só quanto custou"],
      ["Fornecedor", "escolhido do cadastro; o pedido segue a regra dele (preço, frete e mínimo)"],
      ["Custo por unidade", "tudo que você pagou nos pedidos (chaveiros + frete) ÷ chaveiros pedidos: a média"],
      ["Recebido da venda", "preço por unidade × quantidade + frete cobrado"],
      ["Lucro da venda", "recebido − quantidade × custo por unidade"],
      ["Cliente “Eu”", "ficou com você: só a quantidade; preço e frete zero, o custo sai do lucro"],
      ["Compra só sua", "não entra aqui: vai em Gastos (Redução de danos)"],
      ["Onde fica", "data/revenda/revenda.json (fora do git)"],
    ]),
  );
}
