/**
 * Entradas · Revenda: produtos comprados prontos e revendidos por fora.
 * Pedido ao fornecedor (itens + frete pago) e venda ao cliente (preço + frete cobrado), por formulário.
 * Lucro de uma venda = recebido - quantidade x custo por unidade (com o frete do pedido). Cálculo no servidor.
 * "Fiquei com": unidades do pedido que ficaram para você; o custo sai do lucro (sobrou no bolso).
 */

import { del } from "/assets/js/core/api.js";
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
const COLORS = { cost: "var(--cat-outros)", kept: "var(--cat-13)", profit: "var(--ok)", loss: "var(--danger)" };
const SECTIONS = { vendas: "sale", pedidos: "order", "pra-mim": "keep" }; // aba -> formulário dela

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
  // links diretos: #/revenda/<vendas|pedidos|pra-mim>[/registrar]
  const section = path[0] in SECTIONS ? path[0] : "resumo";
  const form = path[1] === "registrar" ? (SECTIONS[section] ?? "sale") : null;
  const ui = { section, form, messages: [] };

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
    async save(kind, body) {
      const result = await post(`${API}/${kind}`, body);
      ui.form = null;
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
      sub: "Produtos comprados prontos e revendidos · sobrou no bolso = lucro das vendas menos o custo do que ficou para você",
      actions: [
        stamp(),
        button("Atualizar", act.refresh),
        button("Novo pedido", () => act.set({ form: "order", messages: [] })),
        button("Fiquei com", () => act.set({ form: "keep", messages: [] })),
        button("Registrar venda", () => act.set({ form: "sale", messages: [] }), { variant: "primary" }),
      ],
    }),
    tabs(
      [
        { value: "resumo", label: "Resumo" },
        { value: "vendas", label: "Vendas", count: t.sales },
        { value: "pedidos", label: "Pedidos", count: t.orders },
        { value: "pra-mim", label: "Pra você", count: data.kept.length },
      ],
      ui.section,
      (section) => act.set({ section, messages: [] }),
    ),
    alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn"))),
    ui.form === "sale" ? saleForm(data, act) : null,
    ui.form === "order" ? orderForm(data, act) : null,
    ui.form === "keep" ? keepForm(data, act) : null,
    ui.section === "vendas" ? salesSection(data, act) : null,
    ui.section === "pedidos" ? ordersSection(data, act) : null,
    ui.section === "pra-mim" ? keptSection(data, act) : null,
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

function onlyProduct(data) {
  return data.products.length === 1 ? data.products[0].name : "";
}

function saleForm(data, act) {
  const customer = listInput(
    "revenda-clientes",
    data.customers.map((c) => c.name),
    { placeholder: "nome de quem fez o Pix" },
  );
  const product = listInput(
    "revenda-produtos-venda",
    data.products.map((p) => p.name),
    { placeholder: "ex.: chaveiro 3D", value: onlyProduct(data) },
  );
  const qty = h("input", { type: "number", min: 1, step: 1, value: 1 });
  const price = h("input", { type: "text", inputmode: "decimal", placeholder: "0,00" });
  const freight = h("input", { type: "text", inputmode: "decimal", value: toInput(data.default_freight) });
  const day = h("input", { type: "date", value: data.today, max: data.today });
  const note = h("input", { type: "text", placeholder: "opcional" });
  const summary = preview();
  const errors = errorBox();
  let touchedPrice = false; // a pessoa digitou o preço: não sobrescrever

  const item = () => data.products.find((p) => same(p.name, product.input.value));
  function suggestPrice() {
    if (touchedPrice) return;
    // último preço cobrado deste cliente por este produto; senão, o preço médio do produto
    const last = data.sales.find((s) => same(s.customer, customer.input.value) && same(s.product, product.input.value));
    const value = last?.unit_price ?? item()?.avg_price;
    price.value = value != null ? toInput(value) : "";
  }
  function update() {
    const n = Math.max(1, Number(qty.value) || 1);
    const unit = toNumber(price.value);
    const received = unit != null ? unit * n + (toNumber(freight.value) ?? 0) : null;
    summary.replaceChildren(...saleSummary(item(), n, received).filter(Boolean));
  }
  for (const input of [customer.input, product.input]) {
    input.addEventListener("change", () => {
      suggestPrice();
      update();
    });
  }
  price.addEventListener("input", () => {
    touchedPrice = true;
    update();
  });
  for (const input of [qty, freight]) input.addEventListener("input", update);

  const submit = button("Salvar venda", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    customer.datalist,
    product.datalist,
    formGrid(
      [
        field("Cliente", customer.input, { wide: true, hint: "o mesmo nome do Pix, para conferir com o extrato" }),
        field("Produto", product.input),
        field("Quantidade", qty),
        field("Preço por unidade (R$)", price, { hint: "o que você cobrou desta pessoa" }),
        field("Frete cobrado (R$)", freight),
        field("Data", day),
        field("Observação", note),
      ],
      [button("Cancelar", () => act.set({ form: null })), submit],
      summary,
    ),
    errors.box,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errors.clear();
    const n = Number(qty.value);
    if (!customer.input.value.trim()) return errors.show("Informe o cliente.");
    if (!product.input.value.trim()) return errors.show("Informe o produto.");
    if (!Number.isInteger(n) || n < 1) return errors.show("Quantidade inválida.");
    if (toNumber(price.value) == null) return errors.show("Informe o preço por unidade (ex.: 15,00).");
    submit.disabled = true;
    try {
      await act.save("vendas", {
        cliente: customer.input.value,
        produto: product.input.value,
        quantidade: n,
        preco_unitario: price.value,
        frete: freight.value,
        data: day.value || null,
        observacao: note.value,
      });
    } catch (error) {
      errors.show(error.message);
      submit.disabled = false;
    }
  });
  suggestPrice();
  update();
  queueMicrotask(() => customer.input.focus());
  return panel({ title: "Registrar venda", aside: "recebido por Pix", variant: "form" }, form);
}

/** Resumo ao vivo da venda: recebido, custo, lucro e quanto fica com você. */
function saleSummary(p, n, received) {
  const cost = p?.unit_cost != null ? p.unit_cost * n : null;
  const costText =
    cost != null
      ? h("span", {}, "Custo ", h("b", {}, money(cost)), h("span", { class: "muted" }, ` (${money(p.unit_cost)}/un.)`))
      : h("span", { class: "muted" }, "Produto sem pedido: custo desconhecido");
  const profit = received != null && cost != null ? received - cost : null;
  return [
    received != null ? h("span", {}, "Recebe ", h("b", {}, money(received))) : null,
    costText,
    profit != null ? h("span", {}, "Lucro ", h("b", { class: profit < 0 ? "loss" : "pos" }, money(profit))) : null,
    p?.ordered ? leftAfter(p, n) : null,
  ];
}

/** Quantas unidades do pedido ainda ficam sem destino depois deste registro. */
function leftAfter(p, n) {
  const left = p.on_hand - n;
  return h("span", { class: left < 0 ? "loss" : "muted" }, `Sem destino depois: ${left} un.`);
}

function keepForm(data, act) {
  const product = listInput(
    "revenda-produtos-pra-mim",
    data.products.map((p) => p.name),
    { placeholder: "qual modelo ficou com você", value: onlyProduct(data) },
  );
  const qty = h("input", { type: "number", min: 1, step: 1, value: 1 });
  const day = h("input", { type: "date", value: data.today }); // pode vir junto de um pedido com data futura
  const note = h("input", { type: "text", placeholder: "opcional" });
  const summary = preview();
  const errors = errorBox();

  function update() {
    const p = data.products.find((x) => same(x.name, product.input.value));
    const n = Math.max(1, Number(qty.value) || 1);
    const cost = p?.unit_cost != null ? p.unit_cost * n : null;
    summary.replaceChildren(
      ...[
        cost != null
          ? h(
              "span",
              {},
              "Sai do lucro ",
              h("b", { class: "loss" }, money(cost)),
              h("span", { class: "muted" }, ` (${money(p.unit_cost)}/un.)`),
            )
          : h(
              "span",
              { class: "muted" },
              product.input.value.trim()
                ? "Produto sem pedido: custo desconhecido"
                : "Escolha o modelo para ver o custo",
            ),
        p?.ordered ? leftAfter(p, n) : null,
      ].filter(Boolean),
    );
  }
  product.input.addEventListener("change", update);
  qty.addEventListener("input", update);

  const submit = button("Salvar", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    product.datalist,
    formGrid(
      [
        field("Produto", product.input, { wide: true, hint: "do pedido de revenda; compra só sua vai em Gastos" }),
        field("Quantidade", qty),
        field("Data", day),
        field("Observação", note),
      ],
      [button("Cancelar", () => act.set({ form: null })), submit],
      summary,
    ),
    errors.box,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errors.clear();
    const n = Number(qty.value);
    if (!product.input.value.trim()) return errors.show("Informe o produto.");
    if (!Number.isInteger(n) || n < 1) return errors.show("Quantidade inválida.");
    submit.disabled = true;
    try {
      await act.save("pra-mim", {
        produto: product.input.value,
        quantidade: n,
        data: day.value || null,
        observacao: note.value,
      });
    } catch (error) {
      errors.show(error.message);
      submit.disabled = false;
    }
  });
  update();
  queueMicrotask(() => product.input.focus());
  return panel({ title: "Fiquei com", aside: "unidades do pedido que ficaram para você", variant: "form" }, form);
}

/** Primeiro problema do pedido antes de enviar (o servidor confere de novo). */
function orderProblem(supplier, items) {
  if (!supplier.trim()) return "Informe o fornecedor.";
  if (!items.length) return "Inclua pelo menos um modelo no pedido.";
  for (const [index, i] of items.entries()) {
    const label = `Item ${index + 1}`;
    const n = Number(i.qty.value);
    if (!i.product.value.trim()) return `${label}: informe o produto.`;
    if (!Number.isInteger(n) || n < 1) return `${label}: quantidade inválida.`;
    if (toNumber(i.unitCost.value) == null) return `${label}: informe o custo por unidade (ex.: 6,50).`;
  }
  return null;
}

function orderForm(data, act) {
  const supplier = listInput(
    "revenda-fornecedores",
    data.suppliers.map((s) => s.name),
    { placeholder: "de quem você comprou" },
  );
  const products = h(
    "datalist",
    { id: "revenda-produtos-pedido" },
    ...data.products.map((p) => h("option", { value: p.name })),
  );
  const freight = h("input", { type: "text", inputmode: "decimal", placeholder: "0,00" });
  const day = h("input", { type: "date", value: data.today }); // pedido pode ser para um dia futuro
  const note = h("input", { type: "text", placeholder: "opcional" });
  const list = h("div", { class: "stack" });
  const items = [];
  const summary = preview();
  const errors = errorBox();

  function lastCost(name) {
    // custo do último pedido deste produto a este fornecedor
    for (const o of data.orders) {
      if (!same(o.supplier, supplier.input.value)) continue;
      const item = o.items.find((i) => same(i.product, name));
      if (item) return item.unit_cost;
    }
    return null;
  }

  function addItem(name = "") {
    const product = h("input", {
      type: "text",
      list: "revenda-produtos-pedido",
      autocomplete: "off",
      placeholder: "ex.: chaveiro 3D",
      value: name,
    });
    const qty = h("input", { type: "number", min: 1, step: 1, value: 1 });
    const unitCost = h("input", { type: "text", inputmode: "decimal", placeholder: "0,00" });
    const item = { product, qty, unitCost };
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
      field("Produto", product),
      field("Quantidade", qty),
      field("Custo por unidade (R$)", unitCost),
      remove,
    );
    product.addEventListener("change", () => {
      const cost = lastCost(product.value);
      if (cost != null && !unitCost.value) unitCost.value = toInput(cost);
      update();
    });
    for (const input of [qty, unitCost]) input.addEventListener("input", update);
    items.push(item);
    list.append(row);
    update();
    return item;
  }

  const read = () =>
    items.map((i) => ({
      name: i.product.value.trim(),
      n: Math.max(1, Number(i.qty.value) || 1),
      cost: toNumber(i.unitCost.value),
    }));

  function update() {
    const lines = read();
    const units = lines.reduce((s, l) => s + l.n, 0);
    const paid = toNumber(freight.value) ?? 0;
    const known = lines.filter((l) => l.cost != null);
    const total = known.reduce((s, l) => s + l.cost * l.n, 0) + paid;
    summary.replaceChildren(
      ...[
        known.length ? h("span", {}, "Total do pedido ", h("b", {}, money(total))) : null,
        h("span", { class: "muted" }, `${units} unidade(s)`),
        known.length ? null : h("span", { class: "muted" }, "Informe o custo por unidade de cada item"),
      ].filter(Boolean),
    );
  }
  freight.addEventListener("input", update);
  supplier.input.addEventListener("change", () => {
    for (const i of items) {
      const cost = lastCost(i.product.value);
      if (cost != null && !i.unitCost.value) i.unitCost.value = toInput(cost);
    }
    update();
  });

  const submit = button("Salvar pedido", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    supplier.datalist,
    products,
    formGrid(
      [
        field("Fornecedor", supplier.input, { wide: true }),
        field("Frete pago (R$)", freight, { hint: "do pedido inteiro" }),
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
        button("+ Outro modelo", () => addItem().product.focus()),
      ),
    ),
    formGrid([], [button("Cancelar", () => act.set({ form: null })), submit], summary),
    errors.box,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errors.clear();
    const problem = orderProblem(supplier.input.value, items);
    if (problem) return errors.show(problem);
    submit.disabled = true;
    try {
      await act.save("pedidos", {
        fornecedor: supplier.input.value,
        itens: items.map((i) => ({
          produto: i.product.value,
          quantidade: Number(i.qty.value),
          custo_unitario: i.unitCost.value,
        })),
        frete: freight.value || "0",
        data: day.value || null,
        observacao: note.value,
      });
    } catch (error) {
      errors.show(error.message);
      submit.disabled = false;
    }
  });
  addItem(onlyProduct(data));
  queueMicrotask(() => supplier.input.focus());
  return panel({ title: "Novo pedido ao fornecedor", aside: "um frete para o pedido inteiro", variant: "form" }, form);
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
        label: "Sobrou no bolso",
        value: h("span", { class: t.pocket < 0 ? "loss" : "" }, money(t.pocket)),
        variant: "hero",
        foot: [
          t.kept_cost ? `lucro das vendas ${money(t.profit)} − ${money(t.kept_cost)} pra você` : "",
          !t.kept_cost && t.margin_pct != null ? `margem ${percent(t.margin_pct, 1)}` : "",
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
        label: "Ficou pra você",
        value: `${t.kept_units} un.`,
        foot: t.kept_units
          ? `${money(t.kept_cost)} pelo custo, saiu do lucro`
          : "use Fiquei com quando ficar com algum",
      }),
    ),
    data.months.length
      ? panel(
          { title: "Por mês", aside: "coluna = recebido; número = sobrou no bolso" },
          columnsChart({ columns: columns(data), format: compact, labelSize: data.months.length > 12 ? 10 : 11.5 }),
          chips(
            chip(null, "Custo", { color: COLORS.cost }),
            chip(null, "Pra você", { color: COLORS.kept }),
            chip(null, "Sobrou no bolso", { color: COLORS.profit }),
            chip(null, "Prejuízo", { color: COLORS.loss }),
          ),
        )
      : null,
    panel(
      { title: "Produtos", aside: "sem destino = pedido − vendido − pra você" },
      dataTable(
        [
          { title: "Produto", render: (p) => p.name },
          { title: "Pedido", num: true, render: (p) => p.ordered, muted: () => true },
          { title: "Vendido", num: true, render: (p) => p.sold, muted: () => true },
          { title: "Pra você", num: true, render: (p) => p.kept, muted: () => true },
          {
            title: "Sem destino",
            num: true,
            strong: true,
            render: (p) =>
              p.on_hand ? h("span", { class: p.on_hand < 0 ? "loss" : "warn-text" }, String(p.on_hand)) : 0,
          },
          { title: "Custo/un.", num: true, render: (p) => (p.unit_cost != null ? money(p.unit_cost) : "-") },
          { title: "Preço médio", num: true, render: (p) => (p.avg_price != null ? money(p.avg_price) : "-") },
        ],
        data.products,
      ),
    ),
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
    const cost = m.received - m.profit;
    const pocket = m.profit - m.kept_cost;
    const lines = [
      `${competence(m.month)}: ${m.sales} venda(s)`,
      `Recebido ${money(m.received)}`,
      `Lucro das vendas ${money(m.profit)}`,
      m.kept_cost ? `Pra você −${money(m.kept_cost)}` : null,
      `Sobrou no bolso ${money(pocket)}`,
      `Pedidos ${money(m.spent)}`,
    ];
    return {
      label: multiYear ? `${monthShort(m.month)}/${m.month.slice(2, 4)}` : monthShort(m.month),
      current: m.month === current,
      valueLabel: m.sales || m.kept_cost ? compact(pocket) : "",
      title: lines.filter(Boolean).join("\n"),
      segments: [
        { color: COLORS.cost, value: Math.min(cost, m.received) },
        { color: COLORS.kept, value: Math.min(m.kept_cost, Math.max(m.profit, 0)) },
        { color: COLORS.profit, value: Math.max(pocket, 0) },
        { color: COLORS.loss, value: Math.max(-pocket, 0) },
      ],
    };
  });
}

// ---- listas ------------------------------------------------------------------------------

function salesSection(data, act) {
  return panel(
    { title: "Vendas", aside: "da mais recente para a mais antiga" },
    dataTable(
      [
        { title: "Data", render: (s) => dateBr(s.day) },
        { title: "Cliente", render: (s) => [s.customer, s.note ? h("div", { class: "fine" }, s.note) : null] },
        { title: "Produto", render: (s) => s.product, muted: () => true },
        { title: "Qtd", num: true, render: (s) => s.quantity },
        { title: "Preço/un.", num: true, render: (s) => money(s.unit_price), muted: () => true },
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
            button(
              "Apagar",
              () => act.remove("vendas", s.id, `a venda de ${s.quantity}x ${s.product} para ${s.customer}`),
              {
                small: true,
              },
            ),
        },
      ],
      data.sales,
      { emptyText: "Nenhuma venda registrada. Use Registrar venda." },
    ),
  );
}

function ordersSection(data, act) {
  const itemsText = (o) => o.items.map((i) => `${i.quantity}x ${i.product}`).join(" + ");
  return panel(
    { title: "Pedidos aos fornecedores", aside: "do mais recente para o mais antigo" },
    dataTable(
      [
        { title: "Data", render: (o) => dateBr(o.day) },
        { title: "Fornecedor", render: (o) => [o.supplier, o.note ? h("div", { class: "fine" }, o.note) : null] },
        {
          title: "Itens",
          render: (o) =>
            o.items.map((i) =>
              h(
                "div",
                {},
                `${i.quantity}x ${i.product} `,
                h("span", { class: "muted" }, `· ${money(i.unit_cost)}/un.`),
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
            button("Apagar", () => act.remove("pedidos", o.id, `o pedido de ${itemsText(o)} (${o.supplier})`), {
              small: true,
            }),
        },
      ],
      data.orders,
      { emptyText: "Nenhum pedido registrado. Use Novo pedido." },
    ),
  );
}

function keptSection(data, act) {
  return panel(
    { title: "Ficou pra você", aside: "unidades dos pedidos que não foram vendidas; o custo saiu do lucro" },
    dataTable(
      [
        { title: "Data", render: (k) => dateBr(k.day) },
        { title: "Produto", render: (k) => [k.product, k.note ? h("div", { class: "fine" }, k.note) : null] },
        { title: "Qtd", num: true, render: (k) => k.quantity },
        {
          title: "Saiu do lucro",
          num: true,
          strong: true,
          render: (k) => [
            k.unknown_cost ? pill("sem custo", "warn") : null,
            k.unknown_cost ? " " : null,
            money(k.cost),
          ],
        },
        {
          title: "",
          num: true,
          render: (k) =>
            button("Apagar", () => act.remove("pra-mim", k.id, `${k.quantity}x ${k.product} que ficou para você`), {
              small: true,
            }),
        },
      ],
      data.kept,
      { emptyText: "Nada ficou para você ainda. Use Fiquei com quando ficar com unidades de um pedido." },
    ),
  );
}

function howPanel() {
  return disclosure(
    { title: "Como é calculado" },
    rows([
      ["Frete do pedido", "repartido entre os modelos do pedido pela quantidade de unidades"],
      ["Custo por unidade", "tudo que você pagou nos pedidos do produto (itens + parte do frete) ÷ unidades pedidas"],
      ["Recebido da venda", "preço por unidade × quantidade + frete cobrado"],
      ["Lucro da venda", "recebido − quantidade × custo por unidade"],
      ["Fiquei com", "unidades de um pedido de revenda que ficaram para você; compra só sua vai em Gastos"],
      ["Sobrou no bolso", "lucro das vendas − custo do que ficou para você"],
      ["Sem destino", "pedido − vendido − pra você; deve ficar em 0 (você não guarda estoque)"],
      ["Onde fica", "data/revenda/revenda.json (fora do git)"],
    ]),
  );
}
