/**
 * Entradas · Mercado Livre: vendas e estoque (vendas.xlsx + estoque.xlsx, mesmas colunas).
 * Registrar venda escolhe um produto do estoque; o custo vem do custo médio e a venda baixa o estoque.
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
  segmented,
  stamp,
  tabs,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/mercado-livre";
const COLORS = { cost: "var(--cat-outros)", profit: "var(--ok)", loss: "var(--danger)" };

/** "89,90" -> 89.9 (mesma regra do servidor, para o resumo ao vivo). */
function toNumber(text) {
  let raw = String(text ?? "").replace(/R\$|\s/g, "");
  if (raw.includes(",")) raw = raw.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(raw)) raw = raw.replace(/\./g, "");
  const value = Number(raw);
  return raw && Number.isFinite(value) ? value : null;
}
const toInput = (value) => (value == null ? "" : value.toFixed(2).replace(".", ","));

export async function mount(root, { get, post, send, path = [] }) {
  // links diretos: #/mercado-livre/estoque, #/mercado-livre/vendas/registrar, #/mercado-livre/estoque/entrada
  const section = path[0] === "estoque" ? "estoque" : "vendas";
  const form = path[1] === "registrar" ? "sale" : path[1] === "entrada" ? "purchase" : null;
  const ui = { section, year: null, form, preset: null, messages: [] };
  const pickers = Object.fromEntries(
    ["vendas", "estoque"].map((kind) => {
      const input = h("input", { type: "file", accept: ".xlsx", hidden: true });
      input.addEventListener("change", () =>
        upload(input.files[0], kind).finally(() => {
          input.value = "";
        }),
      );
      root.append(input);
      return [kind, input];
    }),
  );

  const view = screen(root, {
    load: () => get(`${API}/resumo${ui.year ? `?ano=${ui.year}` : ""}`),
    draw: (data) => {
      ui.year = data.year ?? "todos";
      return draw(data, ui, actions);
    },
    auto: false, // tem formulário: não recarregar sozinho no meio da digitação
  });

  const actions = {
    refresh: () => view.refresh(),
    set(patch) {
      Object.assign(ui, patch);
      view.refresh();
    },
    say(message, variant = "ok") {
      ui.messages = [alert(message, variant)];
    },
    async save(path, body) {
      const result = await post(`${API}/${path}`, body);
      ui.form = null;
      ui.preset = null;
      actions.say(result.message);
      await view.refresh();
    },
    upload: (kind) => pickers[kind].click(),
  };

  async function upload(file, kind) {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".xlsx")) {
      actions.say("Envie a planilha em .xlsx (Excel).", "error");
    } else {
      try {
        const r = await send(`${API}/planilha${kind ? `?tipo=${kind}` : ""}`, file);
        actions.say(
          `Planilha de ${r.kind} atualizada: ${r.records} linha(s) lida(s).${r.problems.length ? ` ${r.problems.length} com problema, veja os avisos.` : ""}`,
        );
      } catch (error) {
        actions.say(error.message, "error");
      }
    }
    await view.refresh();
  }

  await view.refresh();

  return {
    dispose: () => view.dispose(),
    // arrastar e soltar: tratado pela casca (shell.js); o tipo sai do nome da aba/arquivo
    drop: { label: "planilha de vendas ou estoque (.xlsx)", files: (files) => upload(files[0], null) },
  };
}

// ---- estrutura ---------------------------------------------------------------------------

function draw(data, ui, act) {
  const inStock = data.stock.filter((i) => i.available > 0);
  const isSales = ui.section === "vendas";
  const years = [...data.years.map((y) => ({ value: y, label: String(y) })), { value: "todos", label: "Tudo" }];
  const primary = isSales
    ? button("Registrar venda", () => act.set({ form: "sale", preset: null }), { variant: "primary" })
    : button("Entrada no estoque", () => act.set({ form: "purchase", preset: null }), { variant: "primary" });
  const t = data.stock_totals;

  return page(
    pageHead({
      eyebrow: "Entradas",
      title: "Mercado Livre",
      sub: "Vendas e estoque · lucro = recebido (já sem tarifas) menos custo · arraste uma planilha para esta tela",
      actions: [
        isSales ? segmented(years, data.year ?? "todos", (y) => act.set({ year: y })) : null,
        stamp(),
        button("Atualizar", act.refresh),
        primary,
      ].filter(Boolean),
    }),
    tabs(
      [
        { value: "vendas", label: "Vendas", count: data.totals.sales },
        { value: "estoque", label: "Estoque", count: t.units },
      ],
      ui.section,
      (section) => act.set({ section, form: null, messages: [] }),
    ),
    alerts(
      ...ui.messages,
      ...data.problems.map((p) => alert(p, "warn")),
      t.oversold
        ? alert(
            `${t.oversold} produto(s) com mais vendas do que entradas no estoque. Registre as entradas que faltam.`,
            "warn",
          )
        : null,
      isSales && data.losses
        ? alert(
            `${data.losses} venda(s) com prejuízo em ${data.year ?? "todo o período"}: o recebido ficou abaixo do custo.`,
            "warn",
          )
        : null,
    ),
    ui.form === "sale" ? saleForm(data, inStock, ui, act) : null,
    ui.form === "purchase" ? purchaseForm(data, ui, act) : null,
    isSales ? salesSection(data) : stockSection(data, act),
    sheetsPanel(data, act),
  );
}

// ---- formulários -------------------------------------------------------------------------

function errorBox() {
  const box = h("div", { style: "margin-top:12px" });
  return { box, show: (message) => box.replaceChildren(alert(message, "error")), clear: () => box.replaceChildren() };
}

function saleForm(data, inStock, ui, act) {
  if (!inStock.length) {
    return panel(
      { title: "Registrar venda", variant: "form" },
      empty("Nenhum produto com estoque disponível. Registre uma entrada no estoque antes de vender."),
      h(
        "div",
        { class: "form-actions" },
        button("Cancelar", () => act.set({ form: null })),
        button("Entrada no estoque", () => act.set({ section: "estoque", form: "purchase" }), { variant: "primary" }),
      ),
    );
  }
  const select = h(
    "select",
    {},
    ...inStock.map((i) =>
      h("option", { value: i.name, selected: i.name === ui.preset }, `${i.name} · ${i.available} disponível(is)`),
    ),
  );
  const qty = h("input", { type: "number", min: 1, step: 1, value: 1 });
  const received = h("input", { type: "text", inputmode: "decimal", placeholder: "0,00" });
  const day = h("input", { type: "date", value: data.today, max: data.today });
  const note = h("input", { type: "text", placeholder: "opcional" });
  const summary = preview();
  const errors = errorBox();
  let touched = false; // a pessoa editou o recebido: não sobrescrever

  const item = () => inStock.find((i) => i.name === select.value);
  function update() {
    const i = item();
    qty.max = i.available;
    const n = Math.max(1, Number(qty.value) || 1);
    if (!touched) received.value = i.unit_expected != null ? toInput(i.unit_expected * n) : "";
    const cost = (i.unit_cost ?? 0) * n;
    const value = toNumber(received.value);
    summary.replaceChildren(
      h(
        "span",
        {},
        "Custo ",
        h("b", {}, money(cost)),
        h("span", { class: "muted" }, ` (médio ${money(i.unit_cost ?? 0)}/un.)`),
      ),
      value != null
        ? h("span", {}, "Lucro ", h("b", { class: value - cost < 0 ? "loss" : "pos" }, money(value - cost)))
        : null,
      h("span", { class: "muted" }, `Estoque depois: ${i.available - n} un.`),
    );
  }
  select.addEventListener("change", () => {
    touched = false;
    update();
  });
  qty.addEventListener("input", update);
  received.addEventListener("input", () => {
    touched = true;
    update();
  });

  const submit = button("Salvar venda", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    formGrid(
      [
        field("Produto do estoque", select, { wide: true }),
        field("Quantidade", qty),
        field("Recebido (R$)", received, { hint: "total da venda, já sem tarifas" }),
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
    if (!Number.isInteger(n) || n < 1) return errors.show("Quantidade inválida.");
    if (n > item().available) return errors.show(`Só há ${item().available} unidade(s) de ${item().name}.`);
    if (toNumber(received.value) == null) return errors.show("Informe quanto você recebeu (ex.: 89,90).");
    submit.disabled = true;
    try {
      await act.save("vendas", {
        produto: select.value,
        quantidade: n,
        recebido: received.value,
        data: day.value || null,
        observacao: note.value,
      });
    } catch (error) {
      errors.show(error.message);
      submit.disabled = false;
    }
  });
  update();
  queueMicrotask(() => qty.focus());
  return panel({ title: "Registrar venda", aside: "sai do estoque ao salvar", variant: "form" }, form);
}

function purchaseForm(data, ui, act) {
  const listId = "ml-produtos";
  const product = h("input", { type: "text", list: listId, placeholder: "nome do produto", value: ui.preset ?? "" });
  const datalist = h("datalist", { id: listId }, ...data.stock.map((i) => h("option", { value: i.name })));
  const qty = h("input", { type: "number", min: 1, step: 1, value: 1 });
  const unitCost = h("input", { type: "text", inputmode: "decimal", placeholder: "0,00" });
  const unitExpected = h("input", { type: "text", inputmode: "decimal", placeholder: "opcional" });
  const day = h("input", { type: "date", value: data.today, max: data.today });
  const note = h("input", { type: "text", placeholder: "fornecedor, lote... (opcional)" });
  const summary = preview();
  const errors = errorBox();

  function prefill() {
    const known = data.stock.find((i) => i.name.toLowerCase() === product.value.trim().toLowerCase());
    if (known && !unitCost.value && known.unit_cost != null) unitCost.value = toInput(known.unit_cost);
    if (known && !unitExpected.value && known.unit_expected != null) unitExpected.value = toInput(known.unit_expected);
    update();
  }
  function update() {
    const n = Math.max(1, Number(qty.value) || 1);
    const cost = toNumber(unitCost.value);
    const expected = toNumber(unitExpected.value);
    summary.replaceChildren(
      cost != null ? h("span", {}, "Custo total ", h("b", {}, money(cost * n))) : null,
      expected != null ? h("span", {}, "Recebido previsto ", h("b", {}, money(expected * n))) : null,
      cost != null && expected != null
        ? h(
            "span",
            {},
            "Lucro previsto ",
            h("b", { class: expected - cost < 0 ? "loss" : "pos" }, money((expected - cost) * n)),
          )
        : null,
    );
  }
  product.addEventListener("change", prefill);
  for (const input of [qty, unitCost, unitExpected]) input.addEventListener("input", update);

  const submit = button("Salvar entrada", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    datalist,
    formGrid(
      [
        field("Produto", product, { wide: true, hint: "escolha um existente ou digite um novo" }),
        field("Quantidade", qty),
        field("Custo por unidade (R$)", unitCost),
        field("Recebe por unidade (R$)", unitExpected, { hint: "quanto o ML deve pagar, já sem tarifas" }),
        field("Data", day),
        field("Observação", note, { wide: true }),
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
    if (!product.value.trim()) return errors.show("Informe o produto.");
    if (!Number.isInteger(n) || n < 1) return errors.show("Quantidade inválida.");
    if (toNumber(unitCost.value) == null) return errors.show("Informe o custo por unidade (ex.: 35,00).");
    submit.disabled = true;
    try {
      await act.save("estoque", {
        produto: product.value,
        quantidade: n,
        custo_unitario: unitCost.value,
        recebido_unitario: unitExpected.value || null,
        data: day.value || null,
        observacao: note.value,
      });
    } catch (error) {
      errors.show(error.message);
      submit.disabled = false;
    }
  });
  if (ui.preset) queueMicrotask(prefill);
  queueMicrotask(() => (ui.preset ? qty : product).focus());
  return panel({ title: "Entrada no estoque", aside: "grava em estoque.xlsx", variant: "form" }, form);
}

// ---- seção Vendas ------------------------------------------------------------------------

function salesSection(data) {
  const t = data.totals;
  const period = data.year ? String(data.year) : "todo o período";
  if (!t.sales)
    return panel(
      { title: `Nenhuma venda em ${period}` },
      empty("Use Registrar venda (escolhendo um produto do estoque) ou preencha a planilha vendas.xlsx."),
    );
  const best = data.best_month;
  return page(
    tiles(
      tile({
        label: `Lucro em ${period}`,
        value: money(t.profit),
        variant: "hero",
        foot: [
          t.margin_pct != null ? `margem ${percent(t.margin_pct, 1)}` : "",
          t.roi_pct != null ? `retorno ${percent(t.roi_pct, 1)} sobre o custo` : "",
        ]
          .filter(Boolean)
          .join(" · "),
      }),
      tile({ label: "Recebido", value: money(t.received), foot: `já sem tarifas · ${t.sales} venda(s)` }),
      tile({ label: "Custo dos produtos", value: money(t.cost), foot: `${t.units} unidade(s) vendida(s)` }),
      tile({
        label: "Lucro médio por venda",
        value: money(t.avg_profit ?? 0),
        foot: best ? `melhor mês: ${competence(best.month)} (${money(best.profit)})` : "",
      }),
    ),
    panel(
      { title: "Lucro por mês", aside: "coluna = recebido; parte verde = lucro" },
      columnsChart({ columns: columns(data), format: compact, labelSize: data.months.length > 12 ? 10 : 11.5 }),
      chips(
        chip(null, "Custo", { color: COLORS.cost }),
        chip(null, "Lucro", { color: COLORS.profit }),
        chip(null, "Prejuízo", { color: COLORS.loss }),
      ),
    ),
    panel(
      { title: "Produtos", aside: "do mais lucrativo ao menos" },
      dataTable(
        [
          { title: "Produto", render: (p) => p.name },
          {
            title: "Vendas",
            num: true,
            render: (p) => (p.units === p.sales ? p.sales : `${p.sales} (${p.units} un.)`),
          },
          { title: "Recebido", num: true, render: (p) => money(p.received), muted: () => true },
          { title: "Custo", num: true, render: (p) => money(p.cost), muted: () => true },
          {
            title: "Lucro",
            num: true,
            strong: true,
            render: (p) => h("span", { class: p.profit < 0 ? "loss" : "" }, money(p.profit)),
          },
          { title: "Margem", num: true, render: (p) => (p.margin_pct != null ? percent(p.margin_pct, 1) : "-") },
          { title: "Última venda", render: (p) => dateBr(p.last_sale), muted: () => true },
        ],
        data.products,
      ),
    ),
    panel(
      { title: "Últimas vendas", aside: data.recent.length === 20 ? "as 20 mais recentes" : "" },
      dataTable(
        [
          { title: "Data", render: (s) => dateBr(s.day) },
          { title: "Produto", render: (s) => [s.product, s.note ? h("div", { class: "fine" }, s.note) : null] },
          { title: "Qtd", num: true, render: (s) => s.quantity },
          { title: "Custo", num: true, render: (s) => money(s.cost), muted: () => true },
          { title: "Recebido", num: true, render: (s) => money(s.received) },
          {
            title: "Lucro",
            num: true,
            strong: true,
            render: (s) =>
              s.profit < 0
                ? [pill("prejuízo", "warn"), " ", h("span", { class: "loss" }, money(s.profit))]
                : money(s.profit),
          },
        ],
        data.recent,
      ),
    ),
  );
}

function columns(data) {
  const current = data.today.slice(0, 7);
  const multiYear = data.year == null;
  return data.months.map((m) => ({
    label: multiYear ? `${monthShort(m.month)}/${m.month.slice(2, 4)}` : monthShort(m.month),
    current: m.month === current,
    valueLabel: m.sales ? compact(m.profit) : "",
    title: m.sales
      ? `${competence(m.month)}: ${m.sales} venda(s)\nRecebido ${money(m.received)}\nCusto ${money(m.cost)}\nLucro ${money(m.profit)}`
      : `${competence(m.month)}: sem vendas`,
    segments: [
      { color: COLORS.cost, value: Math.min(m.cost, m.received) },
      { color: COLORS.profit, value: Math.max(m.profit, 0) },
      { color: COLORS.loss, value: Math.max(m.cost - m.received, 0) },
    ],
  }));
}

// ---- seção Estoque -----------------------------------------------------------------------

function availability(i) {
  if (i.available < 0)
    return [pill("vendido sem estoque", "warn"), " ", h("span", { class: "loss" }, String(i.available))];
  if (i.available === 0) return pill("zerado");
  return h("b", {}, String(i.available));
}

function stockSection(data, act) {
  const t = data.stock_totals;
  if (!data.stock.length) {
    return panel(
      { title: "Estoque vazio" },
      empty(
        "Use Entrada no estoque para cadastrar o que você comprou para vender, ou preencha a planilha estoque.xlsx.",
      ),
    );
  }
  return page(
    tiles(
      tile({
        label: "Em estoque",
        value: `${t.units} un.`,
        variant: "hero",
        foot: `${t.products} produto(s) disponível(is)`,
      }),
      tile({ label: "Dinheiro parado", value: money(t.value), foot: "disponível x custo médio" }),
      tile({
        label: "Lucro previsto do estoque",
        value: t.expected_profit != null ? h("span", { class: "pos" }, money(t.expected_profit)) : "-",
        foot:
          t.expected_profit != null
            ? "se vender tudo pelo recebido previsto"
            : "informe o recebido previsto nas entradas",
      }),
      tile({
        label: "Zerados",
        value: String(t.out_of_stock),
        foot: t.oversold ? `${t.oversold} com venda sem estoque` : "produtos sem unidade disponível",
      }),
    ),
    panel(
      { title: "Produtos no estoque", aside: "disponível = entradas - vendas" },
      dataTable(
        [
          { title: "Produto", render: (i) => i.name },
          { title: "Disponível", num: true, render: availability },
          { title: "Entrou", num: true, render: (i) => i.bought, muted: () => true },
          { title: "Vendido", num: true, render: (i) => i.sold, muted: () => true },
          { title: "Custo médio", num: true, render: (i) => (i.unit_cost != null ? money(i.unit_cost) : "-") },
          {
            title: "Recebe/un.",
            num: true,
            render: (i) => (i.unit_expected != null ? money(i.unit_expected) : "-"),
            muted: (i) => i.unit_expected == null,
          },
          { title: "Valor parado", num: true, render: (i) => money(i.stock_value) },
          {
            title: "Lucro previsto",
            num: true,
            strong: true,
            render: (i) => (i.expected_profit != null && i.available > 0 ? money(i.expected_profit) : "-"),
          },
          {
            title: "",
            num: true,
            render: (i) =>
              i.available > 0
                ? button("Vender", () => act.set({ section: "vendas", form: "sale", preset: i.name }), { small: true })
                : button("Repor", () => act.set({ form: "purchase", preset: i.name }), { small: true }),
          },
        ],
        data.stock,
      ),
    ),
  );
}

// ---- planilhas ---------------------------------------------------------------------------

function sheetsPanel(data, act) {
  const when = (f) =>
    f.modified ? `atualizada em ${dateBr(f.modified.slice(0, 10))} ${f.modified.slice(11, 16)}` : "ainda não criada";
  return disclosure(
    { title: "Planilhas", aside: "vendas.xlsx e estoque.xlsx · mesmas colunas" },
    h(
      "div",
      { class: "stack" },
      ...data.files.map((f) =>
        h(
          "div",
          { class: "form-row", style: "justify-content:space-between" },
          h("div", {}, h("b", {}, f.name), h("div", { class: "fine" }, when(f))),
          h(
            "div",
            { class: "actions" },
            h("a", { class: "btn", href: `${API}/planilha?tipo=${f.kind}`, download: f.name }, "Baixar"),
            button("Enviar nova versão", () => act.upload(f.kind)),
          ),
        ),
      ),
      rows([
        ["Colunas", "Data, Produto, Quantidade, Custo, Recebido, Lucro (automático), Observação"],
        ["Estoque", "cada linha é uma compra; Recebido = quanto espera receber (opcional)"],
        ["Vendas", "cada linha é uma venda; Recebido = o que caiu, já sem tarifas"],
        ["Disponível", "calculado: tudo que entrou no estoque menos tudo que foi vendido"],
      ]),
      h(
        "p",
        { class: "fine" },
        "Ficam em data/mercado-livre/. Ao enviar uma versão nova, a anterior é guardada como .anterior.xlsx.",
      ),
    ),
  );
}
