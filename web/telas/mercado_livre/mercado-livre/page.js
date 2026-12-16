/**
 * Entradas · Mercado Livre: mês, vendas e estoque (vendas.xlsx + estoque.xlsx).
 * Importação: os produtos entram no estoque com a sua parte do frete e do imposto (proporcional ao custo).
 * Venda: escolhe um produto do estoque; o custo é o que a unidade custou na importação dela.
 * Mês (de dez/2026 em diante): sai a importação no dia da compra; entra o dinheiro da venda no dia em que libera.
 */

import { columnsChart } from "/assets/js/core/charts.js";
import { h } from "/assets/js/core/dom.js";
import { compact, competence, dateBr, dayMonth, money, monthShort, percent } from "/assets/js/core/format.js";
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
  moneyInput,
  monthNav,
  page,
  pageHead,
  panel,
  pill,
  preview,
  progress,
  readReais,
  reais,
  rows,
  screen,
  segmented,
  tabs,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/mercado-livre";
const COLORS = { cost: "var(--cat-outros)", profit: "var(--ok)", loss: "var(--danger)" };

/** Mesma divisão do servidor (domain.split): proporcional aos pesos (quantidade no frete, valor no imposto); tudo zero = partes iguais. */
function split(total, weights) {
  if (!weights.length) return [];
  const w = weights.some((x) => x > 0) ? weights : weights.map(() => 1);
  const base = w.reduce((a, b) => a + b, 0);
  const parts = w.slice(0, -1).map((x) => Math.round((total * x * 100) / base) / 100);
  return [...parts, Math.round((total - parts.reduce((a, b) => a + b, 0)) * 100) / 100];
}
const SECTIONS = ["mes", "analise", "vendas", "estoque"];
const MARGIN_KEY = "ml-margem-alvo";
const savedMargin = () => {
  const raw = localStorage.getItem(MARGIN_KEY);
  const value = raw == null || raw === "" ? Number.NaN : Number(raw);
  return Number.isFinite(value) && value >= 0 ? value : 30;
};

export async function mount(root, { get, post, send, path = [] }) {
  // links diretos: #/mercado-livre/estoque, #/mercado-livre/vendas/registrar, #/mercado-livre/estoque/entrada
  const section = SECTIONS.includes(path[0]) ? path[0] : "mes";
  const form = path[1] === "registrar" ? "sale" : path[1] === "entrada" ? "purchase" : null;
  const ui = { section, year: null, month: null, form, preset: null, messages: [], saved: null, margin: savedMargin() };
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
      Object.assign(ui, { saved: null }, patch);
      if ("year" in patch) view.refresh();
      else view.redraw();
    },
    async changeRelease(sale, day) {
      await post(`${API}/recebimento`, { linha: sale.row, produto: sale.product, recebimento: day });
      ui.saved = sale.row;
      await view.refresh();
    },
    say(message, variant = "ok") {
      ui.messages = [alert(message, variant)];
    },
    async save(path, body) {
      const result = await post(`${API}/${path}`, body);
      ui.form = null;
      ui.preset = null;
      ui.saved = null;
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
  const t = data.stock_totals;

  return page(
    pageHead({
      title: "Mercado Livre",
      sub: "Lucro = o que você recebe (já sem tarifas) menos o custo com frete e imposto",
      actions: [
        isSales ? segmented(years, data.year ?? "todos", (y) => act.set({ year: y })) : null,
        isSales
          ? button("Registrar venda", () => act.set({ form: "sale", preset: null }), { variant: "primary" })
          : null,
        ui.section === "estoque"
          ? button("Nova importação", () => act.set({ form: "purchase", preset: null }), { variant: "primary" })
          : null,
      ].filter(Boolean),
    }),
    tabs(
      [
        { value: "mes", label: "Mês" },
        { value: "analise", label: "Análise" },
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
    ui.form === "purchase" ? importForm(data, ui, act) : null,
    ui.form === "tax" ? taxForm(data, ui, act) : null,
    sectionFor(data, ui, act),
    sheetsPanel(data, act),
  );
}

function sectionFor(data, ui, act) {
  if (ui.section === "mes") return cashSection(data, ui, act);
  if (ui.section === "analise") return analysisSection(data, ui, act);
  return ui.section === "vendas" ? salesSection(data, ui, act) : stockSection(data, act);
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

/** Quanto custaram as próximas n unidades a sair (da importação mais antiga para a mais nova). */
function costOf(lots, n) {
  let left = n;
  let total = 0;
  for (const lot of lots) {
    const used = Math.min(left, lot.quantity);
    total += used * lot.unit_cost;
    left -= used;
  }
  return total;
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
        button("Nova importação", () => act.set({ form: "purchase", preset: null }), { variant: "primary" }),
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
  const received = moneyInput();
  const day = h("input", { type: "date", value: data.today, max: data.today });
  const release = h("input", { type: "date", min: data.today });
  day.addEventListener("change", () => {
    release.min = day.value;
  });
  const note = h("input", { type: "text", placeholder: "opcional" });
  const summary = preview();
  const errors = errorBox();
  let touched = false; // a pessoa editou o recebido: não sobrescrever

  const item = () => inStock.find((i) => i.name === select.value);
  function update() {
    const i = item();
    qty.max = i.available;
    const n = Math.max(1, Number(qty.value) || 1);
    if (!touched) received.value = i.unit_expected != null ? reais(i.unit_expected * n) : "";
    const cost = costOf(i.lots, n);
    const value = readReais(received.value);
    summary.replaceChildren(
      h(
        "span",
        {},
        "Custo ",
        h("b", {}, money(cost)),
        h("span", { class: "muted" }, i.lots[0]?.old ? " (estoque antigo, já pago)" : " (com frete e imposto)"),
      ),
      value != null
        ? h("span", {}, "Lucro ", h("b", { class: value - cost < 0 ? "loss" : "pos" }, money(value - cost)))
        : "",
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
        field("Recebido", received, { hint: "total da venda, já sem tarifas" }),
        field("Data da venda", day),
        field("Dinheiro libera em", release, { hint: "em branco = no dia da venda" }),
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
    if (readReais(received.value) == null) return errors.show("Informe quanto você recebeu (ex.: 89,90).");
    if (release.value && release.value < day.value) return errors.show("O dinheiro não pode liberar antes da venda.");
    submit.disabled = true;
    try {
      await act.save("vendas", {
        produto: select.value,
        quantidade: n,
        recebido: received.value,
        data: day.value || null,
        observacao: note.value,
        recebimento: release.value || null,
      });
    } catch (error) {
      errors.show(error.message);
      submit.disabled = false;
    }
  });
  update();
  queueMicrotask(() => qty.focus({ preventScroll: true }));
  return panel({ title: "Registrar venda", aside: "sai do estoque ao salvar", variant: "form" }, form);
}

function importForm(data, ui, act) {
  const listId = "ml-produtos";
  const datalist = h("datalist", { id: listId }, ...data.stock.map((i) => h("option", { value: i.name })));
  const lines = h("div", { class: "stack" });
  const freight = moneyInput();
  const tax = moneyInput();
  const day = h("input", { type: "date", value: data.today, max: data.today });
  const note = h("input", { type: "text", placeholder: "fornecedor, rastreio... (opcional)" });
  const summary = preview();
  const errors = errorBox();
  const items = [];

  function addLine(name = "") {
    const product = h("input", { type: "text", list: listId, placeholder: "nome do produto", value: name });
    const qty = h("input", { type: "number", min: 1, step: 1, value: 1 });
    const unitCost = moneyInput();
    const unitExpected = moneyInput({ placeholder: "opcional" });
    const personal = h("input", { type: "checkbox" });
    const line = { product, qty, unitCost, unitExpected, personal };
    const remove = button(
      "Remover",
      () => {
        items.splice(items.indexOf(line), 1);
        line.node.remove();
        update();
      },
      { small: true },
    );
    line.node = h(
      "div",
      { class: "form-grid" },
      field("Produto", product, { wide: true, hint: "escolha um existente ou digite um novo" }),
      field("Quantidade", qty),
      field("Valor pago por unidade", unitCost, { hint: "em reais; 0 se veio sem custo" }),
      field("Recebe por unidade", unitExpected, { hint: "opcional, já sem tarifas" }),
      field("Pessoal", personal, { hint: "é seu, não é para venda" }),
      h("div", { class: "field" }, " ", remove),
    );
    product.addEventListener("change", () => {
      const known = data.stock.find((i) => i.name.toLowerCase() === product.value.trim().toLowerCase());
      if (known && !unitExpected.value && known.unit_expected != null) unitExpected.value = reais(known.unit_expected);
      update();
    });
    for (const input of [qty, unitCost, unitExpected]) input.addEventListener("input", update);
    personal.addEventListener("change", update);
    items.push(line);
    lines.append(line.node);
    queueMicrotask(() => product.focus({ preventScroll: true }));
    update();
  }

  function values() {
    return items.map((l) => ({
      name: l.product.value.trim(),
      qty: Math.max(1, Number(l.qty.value) || 1),
      unit: readReais(l.unitCost.value) ?? 0,
      personal: l.personal.checked,
    }));
  }

  function update() {
    const list = values();
    const weights = list.map((v) => v.unit * v.qty);
    const f = split(
      readReais(freight.value) ?? 0,
      list.map((v) => v.qty),
    ); // frete por unidade
    const t = split(readReais(tax.value) ?? 0, weights); // imposto pelo valor
    const total = weights.reduce((a, b) => a + b, 0) + f.reduce((a, b) => a + b, 0) + t.reduce((a, b) => a + b, 0);
    summary.replaceChildren(
      h("span", {}, "Total da importação ", h("b", {}, money(total))),
      ...list
        .filter((v) => v.name)
        .map((v, i) =>
          h(
            "span",
            { class: "muted" },
            `${v.name}${v.personal ? " (pessoal, fora do estoque)" : ""}: ${money((v.unit * v.qty + f[i] + t[i]) / v.qty)}/un. (frete ${money(f[i])}, imposto ${money(t[i])})`,
          ),
        ),
    );
  }
  for (const input of [freight, tax]) input.addEventListener("input", update);

  const submit = button("Salvar importação", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    datalist,
    lines,
    h(
      "div",
      { class: "form-actions" },
      button("+ Produto", () => addLine(), { small: true }),
    ),
    formGrid(
      [
        field("Data da compra", day),
        field("Frete", freight, { hint: "total da importação" }),
        field("Imposto", tax, { hint: "total da importação" }),
        field("Observação", note, { wide: true }),
      ],
      [button("Cancelar", () => act.set({ form: null })), submit],
      summary,
    ),
    h(
      "p",
      { class: "fine" },
      "O frete se divide por unidade (é cobrado por peso, não por valor); o imposto, proporcional ao valor pago, como a Receita cobra. Os dois entram no custo de cada produto.",
    ),
    errors.box,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errors.clear();
    const list = items.map((l) => ({ l, name: l.product.value.trim(), n: Number(l.qty.value) }));
    const problem = importProblem(list);
    if (problem) return errors.show(problem);
    submit.disabled = true;
    try {
      await act.save("estoque", {
        itens: list.map(({ l, name, n }) => ({
          produto: name,
          quantidade: n,
          custo_unitario: l.unitCost.value || "0",
          recebido_unitario: l.unitExpected.value || null,
          pessoal: l.personal.checked,
        })),
        frete: freight.value || null,
        imposto: tax.value || null,
        data: day.value || null,
        observacao: note.value,
      });
    } catch (error) {
      errors.show(error.message);
      submit.disabled = false;
    }
  });
  addLine(ui.preset ?? "");
  return panel({ title: "Nova importação", aside: "grava em estoque.xlsx", variant: "form" }, form);
}

function taxForm(data, ui, act) {
  const found = data.imports.find((i) => i.id === ui.preset);
  if (!found) return null;
  const value = moneyInput();
  const summary = preview();
  const errors = errorBox();
  function update() {
    const parts = split(
      readReais(value.value) ?? 0,
      found.items.map((x) => x.cost),
    );
    summary.replaceChildren(
      ...found.items.map((x, i) =>
        h(
          "span",
          { class: "muted" },
          `${x.product}: imposto ${money(x.tax + parts[i])} → ${money((x.full_cost + parts[i]) / x.quantity)}/un.`,
        ),
      ),
    );
  }
  value.addEventListener("input", update);
  const submit = button("Salvar imposto", null, { variant: "primary", type: "submit" });
  const form = h(
    "form",
    {},
    formGrid(
      [
        field("Imposto pago", value, {
          hint: found.tax ? `soma aos ${money(found.tax)} já lançados` : "total da importação",
        }),
      ],
      [button("Cancelar", () => act.set({ form: null, preset: null })), submit],
      summary,
    ),
    errors.box,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    errors.clear();
    if (!readReais(value.value)) return errors.show("Informe quanto pagou de imposto (ex.: 146,51).");
    submit.disabled = true;
    try {
      await act.save("imposto", { importacao: found.id, valor: value.value });
    } catch (error) {
      errors.show(error.message);
      submit.disabled = false;
    }
  });
  update();
  queueMicrotask(() => value.focus({ preventScroll: true }));
  const names = found.items.map((x) => `${x.quantity}x ${x.product}`).join(" · ");
  return panel(
    { title: `Imposto da importação #${found.id} (${dateBr(found.day)})`, aside: names, variant: "form" },
    form,
    h(
      "p",
      { class: "fine" },
      "Divide entre os produtos da importação proporcionalmente ao valor pago (como a Receita cobra) e entra no custo de cada um.",
    ),
  );
}

/**
 * Quando o dinheiro da venda cai, com "Mudar data" na própria linha: o campo abre no lugar da etiqueta,
 * sem redesenhar a tela. Salvar atualiza os números e marca a linha.
 */
function releaseCell(sale, data, ui, act) {
  const day = sale.paid_on ?? sale.day;
  const label = day.slice(0, 4) === data.today.slice(0, 4) ? dayMonth(day) : dateBr(day); // outro ano: mostra o ano
  const cell = h("div", { class: "inline" });
  const closed = [
    day > data.today ? pill(`libera ${label}`, "projected") : pill(`liberou ${label}`, "ok"),
    button("Mudar data", edit, { small: true }),
    ui.saved === sale.row ? pill("salvo", "ok") : null,
  ].filter(Boolean);
  const close = () => {
    cell.replaceChildren(...closed);
    closed[1].focus({ preventScroll: true });
  };
  function edit() {
    const input = h("input", { type: "date", min: sale.day, value: day, "aria-label": "Dinheiro libera em" });
    const errors = errorBox();
    const save = button("Salvar", submit, { small: true, variant: "primary" });
    async function submit() {
      errors.clear();
      if (!input.value) return errors.show("Escolha o dia.");
      save.disabled = true;
      try {
        await act.changeRelease(sale, input.value);
      } catch (error) {
        errors.show(error.message);
        save.disabled = false;
      }
    }
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter") save.click(); // o mesmo caminho do botão, inclusive o aviso de erro
      if (event.key === "Escape") close();
    });
    const controls = h("span", { class: "confirm" }, input, save, button("Cancelar", close, { small: true }));
    cell.replaceChildren(controls, errors.box);
    input.focus({ preventScroll: true });
  }
  cell.append(...closed);
  return cell;
}

/** O que impede salvar a importação (ou null). */
function importProblem(list) {
  if (!list.length) return "Inclua pelo menos um produto.";
  if (list.every(({ l }) => l.personal.checked)) return "Inclua pelo menos um produto para venda.";
  for (const { l, name, n } of list) {
    if (!name) return "Informe o nome de todos os produtos.";
    if (!Number.isInteger(n) || n < 1) return `${name}: quantidade inválida.`;
    if (l.unitCost.value && readReais(l.unitCost.value) == null) return `${name}: valor inválido (ex.: 35,00).`;
  }
  return null;
}

// ---- seção Análise -----------------------------------------------------------------------

function analysisSection(data, ui, act) {
  const a = data.analysis;
  const c = a.capital;
  if (!c.invested)
    return panel({ title: "Sem importações ainda" }, empty("Cadastre uma importação para ver a análise."));
  return page(
    tiles(
      tile({
        label: "Falta recuperar",
        value: money(c.missing),
        variant: "hero",
        extra: progress(
          [
            { value: c.recovered, color: "var(--ok)" },
            { value: c.to_receive, ghost: true },
          ],
          c.invested,
        ),
        foot: `${c.progress_pct != null ? percent(c.progress_pct, 0) : "0%"} do investido já voltou ou está a receber`,
      }),
      tile({ label: "Investido", value: money(c.invested), foot: "produtos + frete + imposto (sem itens pessoais)" }),
      tile({
        label: "Já voltou",
        value: h("span", { class: "pos" }, money(c.recovered)),
        foot: c.to_receive ? `mais ${money(c.to_receive)} a receber` : "dinheiro de vendas já liberado",
      }),
      tile({
        label: "Parado no estoque",
        value: money(c.stock_value),
        foot: [
          `lucro das vendas: ${money(c.profit)}`,
          a.days_to_sell != null ? `vende em ~${Math.round(a.days_to_sell)} dias` : "",
        ]
          .filter(Boolean)
          .join(" · "),
      }),
    ),
    priceTable(a.turnover, ui, act),
    efficiencyTable(a.efficiency),
  );
}

function priceTable(list, ui, act) {
  const m = ui.margin / 100;
  const input = h("input", { type: "number", min: 0, step: 5, value: ui.margin, class: "input--sm" });
  input.addEventListener("change", () => {
    const value = Math.max(0, Number(input.value) || 0);
    localStorage.setItem(MARGIN_KEY, String(value));
    act.set({ margin: value });
  });
  const control = h("label", { class: "form-row" }, "Margem-alvo ", input, " % sobre o custo");
  const expectedMargin = (t) => (t.unit_expected != null && t.next_cost ? t.unit_expected / t.next_cost - 1 : null);
  return panel(
    { title: "Preço mínimo e giro", aside: control },
    dataTable(
      [
        { title: "Produto", render: (t) => t.name },
        { title: "Disp.", num: true, render: (t) => t.available },
        {
          title: "Parado",
          num: true,
          render: (t) => (t.days == null ? "-" : t.days > 60 ? pill(`${t.days} dias`, "warn") : `${t.days} dias`),
        },
        {
          title: "Empata em",
          num: true,
          render: (t) => (t.next_cost != null ? money(t.next_cost) : "-"),
          muted: () => true,
        },
        {
          title: `Receber p/ ${ui.margin}%`,
          num: true,
          strong: true,
          render: (t) => (t.next_cost != null ? money(t.next_cost * (1 + m)) : "-"),
        },
        {
          title: "Previsto",
          num: true,
          render: (t) => {
            const em = expectedMargin(t);
            if (em == null) return h("span", { class: "muted" }, "-");
            return [money(t.unit_expected), " ", pill(percent(em * 100, 0), em >= m ? "ok" : "warn")];
          },
        },
        { title: "Do capital", num: true, render: (t) => (t.share_pct != null ? percent(t.share_pct, 0) : "-") },
      ],
      list,
      { emptyText: "Nada no estoque." },
    ),
    h(
      "p",
      { class: "fine" },
      "Valores por unidade, em recebido líquido (já sem as tarifas do Mercado Livre). Empata em = quanto a próxima unidade a vender custou, com frete e imposto. Produtos sem imposto lançado ainda vão subir.",
    ),
  );
}

function efficiencyTable(list) {
  const pct = (v) => (v == null ? "-" : percent(v, 0));
  return panel(
    { title: "Eficiência das importações", aside: "frete e imposto sobre o valor dos produtos" },
    dataTable(
      [
        { title: "Nº", render: (e) => (e.id ? `#${e.id}` : "-") },
        { title: "Data", render: (e) => (e.day ? dateBr(e.day) : "-") },
        { title: "Un.", num: true, render: (e) => e.units },
        { title: "Produtos", num: true, render: (e) => money(e.products), muted: () => true },
        { title: "Frete", num: true, render: (e) => money(e.freight), muted: () => true },
        {
          title: "Frete %",
          num: true,
          strong: true,
          render: (e) => (e.heavy ? pill(pct(e.freight_pct), "warn") : pct(e.freight_pct)),
        },
        { title: "Imposto %", num: true, render: (e) => (e.tax ? pct(e.tax_pct) : pill("sem imposto")) },
        { title: "Extra por unidade", num: true, render: (e) => money(e.extra_per_unit) },
      ],
      list,
    ),
  );
}

// ---- seção Mês ---------------------------------------------------------------------------

function cashSection(data, ui, act) {
  const months = data.cash;
  if (!months.length) return panel({ title: "Sem meses ainda" }, empty("A visão do mês começa em dezembro de 2026."));
  const current = data.today.slice(0, 7);
  const chosen = months.find((m) => m.month === ui.month) ?? months.find((m) => m.month === current) ?? months[0];
  const keys = months.map((m) => m.month);
  const nav = monthNav({
    months: keys,
    month: chosen.month,
    home: keys.includes(current) ? current : keys[0],
    label: (m) => competence(m),
    onGo: (month) => act.set({ month }),
  });
  const s = chosen.sold;
  const future = (iso) => iso > data.today;

  return page(
    nav,
    tiles(
      tile({
        label: "Lucro das vendas do mês",
        value: h("span", { class: s.profit < 0 ? "loss" : "" }, money(s.profit)),
        variant: "hero",
        foot: s.sales
          ? `${s.sales} venda(s) · recebido ${money(s.received)} · custo ${money(s.cost)}`
          : "nenhuma venda no mês",
      }),
      tile({
        label: "Entrou",
        value: h("span", { class: "pos" }, money(chosen.came_in)),
        foot: chosen.pending
          ? `fora isso, ${money(chosen.pending)} das vendas do mês liberam depois`
          : "dinheiro das vendas que liberou no mês",
      }),
      tile({
        label: "Saiu",
        value: h("span", { class: "loss" }, money(chosen.went_out)),
        foot: "importações do mês (produtos + frete + imposto)",
      }),
      tile({
        label: "Saldo do mês",
        value: h("span", { class: chosen.balance < 0 ? "loss" : "" }, money(chosen.balance)),
        foot: `a receber de todas as vendas: ${money(data.to_receive)} · estoque parado ${money(data.stock_totals.value)}`,
      }),
    ),
    panel(
      { title: "Vendas do mês", aside: "o lucro conta no mês da venda" },
      dataTable(
        [
          { title: "Data", render: (v) => dateBr(v.day) },
          { title: "Produto", render: (v) => [v.product, v.note ? h("div", { class: "fine" }, v.note) : null] },
          { title: "Qtd", num: true, render: (v) => v.quantity },
          { title: "Custo", num: true, render: (v) => money(v.cost), muted: () => true },
          { title: "Recebido", num: true, render: (v) => money(v.received) },
          {
            title: "Lucro",
            num: true,
            strong: true,
            render: (v) => h("span", { class: v.profit < 0 ? "loss" : "" }, money(v.profit)),
          },
          {
            title: "Dinheiro",
            render: (v) => releaseCell(v, data, ui, act),
          },
        ],
        chosen.sales,
        { emptyText: "Nenhuma venda neste mês." },
      ),
    ),
    panel(
      { title: "Entrou e saiu", aside: "importação no dia da compra · venda no dia em que o dinheiro libera" },
      dataTable(
        [
          { title: "Data", render: (e) => dateBr(e.day) },
          {
            title: "",
            render: (e) =>
              e.kind === "importacao"
                ? pill("importação", "warn")
                : pill(future(e.day) ? "vai liberar" : "liberado", future(e.day) ? "projected" : "ok"),
          },
          { title: "O quê", render: (e) => [e.label, e.detail ? h("div", { class: "fine" }, e.detail) : null] },
          {
            title: "Valor",
            num: true,
            strong: true,
            render: (e) =>
              h(
                "span",
                { class: e.direction === "entrada" ? "pos" : "loss" },
                `${e.direction === "entrada" ? "+" : "−"}${money(e.amount)}`,
              ),
          },
        ],
        chosen.events,
        { emptyText: "Nada entrou nem saiu neste mês." },
      ),
    ),
  );
}

// ---- importações -------------------------------------------------------------------------

function importsPanel(data, act) {
  const st = data.import_stats;
  if (!st.count) return null;
  return panel(
    {
      title: "Importações",
      aside: [
        `${st.count} importação(ões) · ${st.units} unidade(s)`,
        data.imports.filter((i) => !i.tax).length
          ? `${data.imports.filter((i) => !i.tax).length} sem imposto lançado`
          : "",
      ]
        .filter(Boolean)
        .join(" · "),
    },
    tiles(
      tile({
        label: "Imposto pago",
        value: money(st.tax),
        foot: [
          st.tax_per_import != null ? `média ${money(st.tax_per_import)} por importação` : "nenhum lançado ainda",
          st.tax_per_unit != null ? `${money(st.tax_per_unit)} por unidade` : "",
          st.taxed < st.count ? `conta só as ${st.taxed} com imposto lançado` : "",
        ]
          .filter(Boolean)
          .join(" · "),
      }),
      tile({
        label: "Imposto sobre o produto",
        value: st.tax_rate_pct != null ? percent(st.tax_rate_pct, 1) : "-",
        foot:
          st.tax_rate_pct != null
            ? "do valor pago nos produtos, nas importações com imposto"
            : "precisa de imposto lançado numa importação com produto pago",
      }),
      tile({
        label: "Frete pago",
        value: money(st.freight),
        foot: st.freight_per_import != null ? `média ${money(st.freight_per_import)} por importação` : "",
      }),
      tile({
        label: "Frete + imposto por unidade",
        value: st.extra_per_unit != null ? money(st.extra_per_unit) : "-",
        foot: `total investido ${money(st.total)} (produtos ${money(st.products)})`,
      }),
    ),
    h("div", { class: "gap-top" }, importsTable(data.imports, act)),
  );
}

/** Uma linha por produto, embaixo do cabeçalho da importação (número, data e totais da caixa). */
function importsTable(list, act) {
  const rows = list.flatMap((imp) => [{ imp }, ...imp.items.map((item) => ({ imp, item }))]);
  const head = (r) => !r.item;
  const val = (r, field) => (head(r) ? r.imp[field] : r.item[field === "products" ? "cost" : field]);
  const strongIf = (r, node) => (head(r) ? h("b", {}, node) : node);
  return dataTable(
    [
      {
        title: "Importação / produto",
        render: (r) =>
          head(r)
            ? h("b", {}, `#${r.imp.id ?? "-"} · ${r.imp.day ? dateBr(r.imp.day) : "sem data"}`)
            : h("div", { class: "indent" }, r.item.product, r.item.personal ? [" ", pill("pessoal")] : null),
      },
      { title: "Qtd", num: true, render: (r) => strongIf(r, String(head(r) ? r.imp.units : r.item.quantity)) },
      { title: "Valor", num: true, render: (r) => strongIf(r, money(val(r, "products"))), muted: (r) => !head(r) },
      { title: "Frete", num: true, render: (r) => strongIf(r, money(val(r, "freight"))), muted: (r) => !head(r) },
      {
        title: "Imposto",
        num: true,
        render: (r) => (head(r) && !r.imp.tax ? pill("sem imposto", "warn") : strongIf(r, money(val(r, "tax")))),
        muted: (r) => !head(r),
      },
      {
        title: "Custo final",
        num: true,
        render: (r) =>
          head(r)
            ? h("b", {}, money(r.imp.total))
            : h("span", { class: r.item.personal ? "muted" : "" }, `${money(r.item.unit_cost)}/un.`),
      },
      {
        title: "",
        num: true,
        render: (r) =>
          head(r) && r.imp.id
            ? button(r.imp.tax ? "+ Imposto" : "Lançar imposto", () => act.set({ form: "tax", preset: r.imp.id }), {
                small: true,
              })
            : null,
      },
    ],
    rows,
  );
}

// ---- seção Vendas ------------------------------------------------------------------------

function salesSection(data, ui, act) {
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
        label: "Melhor mês",
        value: best ? competence(best.month) : "-",
        foot: best ? `lucro de ${money(best.profit)}` : "",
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
          { title: "Dinheiro", render: (s) => releaseCell(s, data, ui, act) },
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

/** Quanto custou cada unidade que está no estoque; se as importações custaram diferente, uma linha para cada. */
function realCost(i) {
  const bought = i.lots.filter((lot) => !lot.old);
  const same = new Set(bought.map((lot) => lot.unit_cost)).size === 1;
  const lines = same
    ? [h("div", {}, money(bought[0].unit_cost))]
    : bought.map((lot) =>
        h(
          "div",
          {},
          money(lot.unit_cost),
          " ",
          h("span", { class: "muted fine" }, `${lot.quantity} un. da #${lot.importacao}`),
        ),
      );
  const old = i.lots.some((lot) => lot.old)
    ? h(
        "div",
        { class: "muted fine" },
        i.old_unit_paid ? `antigo: pago ${money(i.old_unit_paid)}/un.` : "antigo, já pago",
      )
    : null;
  const all = [...lines, old].filter(Boolean);
  return all.length ? h("div", {}, ...all) : "-";
}

function stockSection(data, act) {
  const t = data.stock_totals;
  if (!data.stock.length) {
    return panel(
      { title: "Estoque vazio" },
      empty("Use Nova importação para cadastrar o que você comprou para vender, ou preencha a planilha estoque.xlsx."),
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
      tile({ label: "Dinheiro parado", value: money(t.value), foot: "o que você pagou no que ainda não vendeu" }),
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
      { title: "Produtos no estoque", aside: "disponível = entradas - vendas · custo com frete e imposto" },
      dataTable(
        [
          { title: "Produto", render: (i) => i.name },
          { title: "Disponível", num: true, render: availability },
          { title: "Entrou", num: true, render: (i) => i.bought, muted: () => true },
          { title: "Vendido", num: true, render: (i) => i.sold, muted: () => true },
          { title: "Custou (un.)", num: true, render: realCost },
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
                ? button("Vender", () => act.set({ form: "sale", preset: i.name }), { small: true })
                : button("Repor", () => act.set({ form: "purchase", preset: i.name }), { small: true }),
          },
        ],
        data.stock,
      ),
    ),
    importsPanel(data, act),
  );
}

// ---- planilhas ---------------------------------------------------------------------------

function sheetsPanel(data, act) {
  const when = (f) =>
    f.modified ? `atualizada em ${dateBr(f.modified.slice(0, 10))} ${f.modified.slice(11, 16)}` : "ainda não criada";
  return disclosure(
    { title: "Planilhas", aside: "vendas.xlsx e estoque.xlsx" },
    h(
      "div",
      { class: "stack" },
      ...data.files.map((f) =>
        h(
          "div",
          { class: "inline inline--between" },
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
        [
          "Estoque",
          "cada linha é um produto de uma importação: Custo, Frete e Imposto (a parte dele); mesma data = mesma importação",
        ],
        [
          "Vendas",
          "cada linha é uma venda; Recebido = o que caiu, já sem tarifas; Recebimento = quando o dinheiro libera",
        ],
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
