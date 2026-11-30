/**
 * Saídas · Cartões: última fatura com insights, histórico, compromissos e categorização.
 * Links diretos: #/cartoes/historico, #/cartoes/compromissos, #/cartoes/categorizar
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
  dot,
  empty,
  fine,
  insights,
  page,
  pageHead,
  panel,
  pill,
  progress,
  rows,
  screen,
  segmented,
  stamp,
  tabs,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/cartoes";
const SECTIONS = ["fatura", "historico", "compromissos", "categorizar"];
const UNCATEGORIZED = "Sem categoria";
const PALETTE = [
  "Alimentação",
  "Transporte",
  "Lazer",
  "Compras",
  "Serviços",
  "Assinaturas",
  "Saúde",
  "Educação",
  "Viagem",
  "Casa",
  "Pets",
  "IOF e taxas",
];

/** Cor fixa por categoria (categoria criada por você ganha uma cor estável pelo nome). */
function color(category) {
  if (category === UNCATEGORIZED) return "var(--cat-outros)";
  let index = PALETTE.indexOf(category);
  if (index < 0) index = [...category].reduce((s, c) => s + c.charCodeAt(0), 0) % PALETTE.length;
  return `var(--exp-${index + 1})`;
}

export async function mount(root, { get, post, send, path = [] }) {
  const ui = { section: SECTIONS.includes(path[0]) ? path[0] : "fatura", card: null, messages: [], filter: "" };
  const picker = h("input", { type: "file", accept: ".pdf,application/pdf", hidden: true });
  root.append(picker);

  const view = screen(root, {
    load: () => get(`${API}/resumo${ui.card ? `?cartao=${ui.card}` : ""}`),
    draw: (data) => {
      ui.card = data.card;
      return draw(data, ui, act);
    },
    auto: false, // tem campos de categorização
  });

  const act = {
    refresh: () => view.refresh(),
    set(patch) {
      Object.assign(ui, patch);
      view.refresh();
    },
    async categorize(merchant, category, label) {
      try {
        const r = await post(`${API}/categorias`, { merchant, category });
        ui.messages = [alert(`${label}: ${r.message}`, "ok")];
      } catch (error) {
        ui.messages = [alert(error.message, "error")];
      }
      await view.refresh();
    },
    upload: () => picker.click(),
  };

  picker.addEventListener("change", async () => {
    const file = picker.files[0];
    picker.value = "";
    if (!file) return;
    try {
      const r = await send(`${API}/fatura`, file);
      ui.messages = [alert(r.message, "ok")];
    } catch (error) {
      ui.messages = [alert(error.message, "error")];
    }
    await view.refresh();
  });

  await view.refresh();
  return view;
}

function draw(data, ui, act) {
  const head = pageHead({
    eyebrow: "Saídas",
    title: "Cartões",
    sub: data.invoice
      ? `Fatura de ${competence(data.invoice.competence)} · vence em ${dateBr(data.invoice.due)} · ${data.history.length} faturas lidas`
      : "Faturas em PDF na pasta data/cartoes/<cartão>/",
    actions: [
      data.cards.length > 1
        ? segmented(
            data.cards.map((c) => ({ value: c.id, label: `${c.bank} ${c.last4 ?? ""}` })),
            data.card,
            (card) => act.set({ card }),
          )
        : null,
      stamp(),
      button("Atualizar", act.refresh),
      button("Enviar fatura", act.upload, { variant: "primary" }),
    ].filter(Boolean),
  });
  const messages = alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn")));
  if (!data.invoice) {
    return page(
      head,
      messages,
      panel(
        { title: "Nenhuma fatura ainda" },
        empty("Envie o PDF da fatura (botão Enviar fatura) ou coloque em data/cartoes/<banco>/."),
      ),
    );
  }
  const pending = data.uncategorized.length;
  return page(
    head,
    tabs(
      [
        { value: "fatura", label: "Fatura atual" },
        { value: "historico", label: "Histórico", count: data.history.length },
        { value: "compromissos", label: "Compromissos" },
        { value: "categorizar", label: "Categorizar", count: pending || null },
      ],
      ui.section,
      (section) => act.set({ section, messages: [] }),
    ),
    messages,
    ui.section === "fatura" ? invoiceSection(data) : null,
    ui.section === "historico" ? historySection(data) : null,
    ui.section === "compromissos" ? commitmentsSection(data) : null,
    ui.section === "categorizar" ? categorizeSection(data, ui, act) : null,
  );
}

// ---- fatura atual -----------------------------------------------------------------------

function invoiceSection(data) {
  const inv = data.invoice;
  const card = data.cards.find((c) => c.id === data.card);
  const used = card?.limit_total ? card.limit_total - (card.limit_available ?? 0) : null;
  const avg = data.previous_average;
  const change = avg ? (inv.spent - avg) / avg : null;
  const next = data.commitments[0];
  return page(
    tiles(
      tile({
        label: `Fatura de ${competence(inv.competence)}`,
        value: money(inv.to_pay),
        variant: "hero",
        foot: `vence ${dateBr(inv.due)} · ${inv.count} lançamentos`,
      }),
      tile({
        label: "Contra a sua média",
        value:
          change == null
            ? "-"
            : h(
                "span",
                { class: change > 0 ? "delta-up" : "delta-down" },
                `${change > 0 ? "+" : ""}${percent(change * 100)}`,
              ),
        foot: avg ? `média das últimas faturas: ${money(avg)}` : "",
      }),
      tile({
        label: "Limite usado",
        value: used != null ? percent((used / card.limit_total) * 100) : "-",
        extra:
          used != null
            ? progress(
                [{ value: used, color: used / card.limit_total > 0.7 ? "var(--danger)" : "var(--primary)" }],
                card.limit_total,
              )
            : null,
        foot: card?.limit_total ? `${money(card.limit_available)} livres de ${money(card.limit_total)}` : "",
      }),
      tile({
        label: next ? `Já comprometido em ${competence(next.competence)}` : "Já comprometido",
        value: next ? money(next.installments + next.subscriptions) : "-",
        foot: next ? `${money(next.installments)} de parcelas + ${money(next.subscriptions)} de assinaturas` : "",
      }),
    ),
    panel({ title: "O que esta fatura diz", aside: "comparada com as faturas anteriores" }, insights(data.insights)),
    h(
      "div",
      { class: "cols" },
      panel(
        { title: "Por categoria", aside: "vs. média das faturas anteriores" },
        progress(
          data.categories.filter((c) => c.value > 0).map((c) => ({ value: c.value, color: color(c.category) })),
          data.invoice.spent,
          { split: true },
        ),
        h("div", { style: "margin-top:10px" }),
        dataTable(
          [
            { title: "Categoria", render: (c) => [dot(null, color(c.category)), " ", c.category] },
            { title: "Nesta fatura", num: true, strong: true, render: (c) => money(c.value) },
            {
              title: "Média",
              num: true,
              render: (c) => (c.average != null ? money(c.average) : "-"),
              muted: () => true,
            },
            {
              title: "Diferença",
              num: true,
              render: (c) =>
                c.delta == null
                  ? "-"
                  : h(
                      "span",
                      { class: c.delta > 0 ? "delta-up" : "delta-down" },
                      `${c.delta > 0 ? "+" : ""}${money(c.delta)}`,
                    ),
            },
          ],
          data.categories,
        ),
      ),
      panel(
        { title: "Onde mais gastou", aside: "nesta fatura" },
        dataTable(
          [
            {
              title: "Estabelecimento",
              render: (m) => [m.name, h("div", { class: "fine" }, `${m.count} compra(s) · ${m.category}`)],
            },
            { title: "Total", num: true, strong: true, render: (m) => money(m.total) },
          ],
          data.top_merchants,
        ),
      ),
    ),
    disclosure(
      { title: `Todos os lançamentos (${data.transactions.length})`, aside: "da fatura atual" },
      transactionsTable(data.transactions),
    ),
  );
}

function transactionsTable(list) {
  return dataTable(
    [
      { title: "Data", render: (t) => dayMonth(t.day) },
      {
        title: "Estabelecimento",
        render: (t) => [
          t.name,
          " ",
          t.installment ? pill(`parcela ${t.installment}`, "info") : null,
          t.international ? pill("internacional") : null,
          t.kind === "estorno" ? pill("estorno", "ok") : null,
        ],
      },
      {
        title: "Categoria",
        render: (t) => [
          dot(null, color(t.category)),
          " ",
          t.category,
          t.source === "você" ? h("span", { class: "fine" }, " (sua)") : null,
        ],
        muted: (t) => t.category === UNCATEGORIZED,
      },
      {
        title: "Valor",
        num: true,
        strong: true,
        render: (t) => h("span", { class: t.amount < 0 ? "pos" : "" }, money(t.amount)),
      },
    ],
    list,
  );
}

// ---- histórico --------------------------------------------------------------------------

function historySection(data) {
  const categories = [...new Set(data.history.flatMap((i) => Object.keys(i.by_category)))]
    .map((c) => ({ c, total: data.history.reduce((s, i) => s + (i.by_category[c] ?? 0), 0) }))
    .sort((a, b) => b.total - a.total)
    .map((x) => x.c);
  const total = data.history.reduce((s, i) => s + i.spent, 0);
  const biggest = data.history.reduce((a, b) => (b.spent > a.spent ? b : a));
  const topKnown = categories.find((c) => c !== UNCATEGORIZED);
  return page(
    tiles(
      tile({ label: "Gasto no período", value: money(total), variant: "hero", foot: `${data.history.length} faturas` }),
      tile({ label: "Média por fatura", value: money(total / data.history.length), foot: "" }),
      tile({ label: "Maior fatura", value: money(biggest.spent), foot: competence(biggest.competence) }),
      tile({
        label: "Categoria que mais pesa",
        value: topKnown ?? "-",
        foot: topKnown ? money(data.history.reduce((s, i) => s + (i.by_category[topKnown] ?? 0), 0)) : "",
      }),
    ),
    panel(
      { title: "Gasto por fatura", aside: "mês do vencimento, por categoria" },
      columnsChart({
        columns: data.history.map((i) => ({
          label: `${monthShort(i.competence)}/${i.competence.slice(2, 4)}`,
          current: i.competence === data.invoice.competence,
          title: [
            `${competence(i.competence)}: ${money(i.spent)}`,
            ...categories.filter((c) => i.by_category[c]).map((c) => `${c}: ${money(i.by_category[c])}`),
          ].join("\n"),
          segments: categories.map((c) => ({ color: color(c), value: Math.max(i.by_category[c] ?? 0, 0) })),
          valueLabel: compact(i.spent),
        })),
        format: compact,
        labelSize: data.history.length > 12 ? 10 : 11.5,
      }),
      chips(...categories.map((c) => chip(null, c, { color: color(c) }))),
    ),
    panel(
      { title: "Faturas" },
      dataTable(
        [
          { title: "Fatura", render: (i) => competence(i.competence) },
          { title: "Vencimento", render: (i) => dateBr(i.due), muted: () => true },
          { title: "Lançamentos", num: true, render: (i) => i.count },
          { title: "Gasto", num: true, strong: true, render: (i) => money(i.spent) },
          { title: "Boleto", num: true, render: (i) => money(i.to_pay), muted: () => true },
        ],
        [...data.history].reverse(),
      ),
      fine("Gasto = soma das compras da fatura. Boleto = total a pagar (desconta pagamentos antecipados e créditos)."),
    ),
  );
}

// ---- compromissos -----------------------------------------------------------------------

function commitmentsSection(data) {
  const monthlySubs = data.subscriptions.reduce((s, x) => s + x.monthly, 0);
  const futureParcels = data.installments.reduce((s, p) => s + p.remaining_total, 0);
  return page(
    tiles(
      tile({
        label: "Parcelas a pagar",
        value: money(futureParcels),
        variant: "hero",
        foot: `${data.installments.length} compra(s) parcelada(s) em andamento`,
      }),
      tile({
        label: "Assinaturas por mês",
        value: money(monthlySubs),
        foot: `${data.subscriptions.length} cobrança(s) recorrente(s)`,
      }),
      tile({ label: "Assinaturas por ano", value: money(monthlySubs * 12), foot: "se nada mudar" }),
      tile({
        label: "Próxima fatura já tem",
        value: data.commitments[0] ? money(data.commitments[0].installments + data.commitments[0].subscriptions) : "-",
        foot: "antes de qualquer compra nova",
      }),
    ),
    panel(
      { title: "Próximas faturas", aside: "o que já está contratado" },
      columnsChart({
        columns: data.commitments.map((c) => ({
          label: `${monthShort(c.competence)}/${c.competence.slice(2, 4)}`,
          title: `${competence(c.competence)}\nParcelas: ${money(c.installments)}\nAssinaturas: ${money(c.subscriptions)}`,
          segments: [
            { color: "var(--exp-3)", value: c.installments },
            { color: "var(--exp-1)", value: c.subscriptions },
          ],
        })),
        format: compact,
      }),
      chips(chip(null, "Parcelas", { color: "var(--exp-3)" }), chip(null, "Assinaturas", { color: "var(--exp-1)" })),
    ),
    h(
      "div",
      { class: "cols" },
      panel(
        { title: "Compras parceladas", aside: "da fatura atual" },
        dataTable(
          [
            { title: "Compra", render: (p) => [p.name, h("div", { class: "fine" }, `comprado em ${dateBr(p.day)}`)] },
            { title: "Parcela", num: true, render: (p) => `${p.current}/${p.total}` },
            { title: "Valor", num: true, render: (p) => money(p.amount) },
            { title: "Falta", num: true, strong: true, render: (p) => money(p.remaining_total) },
            { title: "Termina", render: (p) => competence(p.ends), muted: () => true },
          ],
          data.installments,
          { emptyText: "Nenhuma compra parcelada em andamento." },
        ),
      ),
      panel(
        { title: "Assinaturas e recorrentes", aside: "mesmo valor, todo mês" },
        dataTable(
          [
            {
              title: "Serviço",
              render: (s) => [
                s.name,
                h("div", { class: "fine" }, `${s.months} faturas · última em ${dateBr(s.last_day)}`),
              ],
            },
            { title: "Por mês", num: true, strong: true, render: (s) => money(s.monthly) },
            { title: "Por ano", num: true, render: (s) => money(s.monthly * 12), muted: () => true },
          ],
          data.subscriptions,
          { emptyText: "Nenhuma cobrança recorrente encontrada." },
        ),
        fine(
          "Detectadas pelas faturas: aparecem em 3 ou mais meses com valor parecido (ou 2, se for um serviço conhecido).",
        ),
      ),
    ),
  );
}

// ---- categorizar ------------------------------------------------------------------------

function categorySelect(row, options, act) {
  const select = h(
    "select",
    { "aria-label": `Categoria de ${row.name}` },
    h(
      "option",
      { value: "", selected: row.category === UNCATEGORIZED },
      row.category === UNCATEGORIZED ? "Escolher..." : "(categoria do banco)",
    ),
    // agrupado (grupo → categoria) quando a API manda os grupos
    ...(options.groups ?? [{ group: null, categories: options }]).flatMap((g) => {
      const items = g.categories.map((o) =>
        h("option", { value: o, selected: o === row.category && row.source === "você" }, o),
      );
      return g.group ? h("optgroup", { label: g.group }, ...items) : items;
    }),
    h("option", { value: "__nova__" }, "+ Nova categoria..."),
  );
  if (row.source !== "você" && row.category !== UNCATEGORIZED) select.value = "";
  const holder = h("span", {}, select);
  select.addEventListener("change", () => {
    if (select.value === "__nova__") {
      const input = h("input", { class: "cell-input", type: "text", placeholder: "Nome da categoria" });
      const save = button(
        "Salvar",
        () => input.value.trim() && act.categorize(row.merchant, input.value.trim(), row.name),
        { small: true },
      );
      input.addEventListener("keydown", (e) => e.key === "Enter" && save.click());
      holder.replaceChildren(input, " ", save);
      input.focus();
      return;
    }
    act.categorize(row.merchant, select.value || null, row.name);
  });
  return holder;
}

function merchantTable(list, options, act, emptyText) {
  return dataTable(
    [
      {
        title: "Estabelecimento",
        render: (m) => [m.name, h("div", { class: "fine" }, `${m.count} compra(s) · última em ${dateBr(m.last_day)}`)],
      },
      { title: "Total", num: true, strong: true, render: (m) => money(m.total) },
      {
        title: "Hoje",
        render: (m) => [
          dot(null, color(m.category)),
          " ",
          m.category,
          m.source !== "—" ? h("span", { class: "fine" }, ` (${m.source === "você" ? "sua" : m.source})`) : null,
        ],
        muted: (m) => m.category === UNCATEGORIZED,
      },
      { title: "Categoria", render: (m) => categorySelect(m, options, act) },
    ],
    list,
    { emptyText },
  );
}

/** O que já está em cada categoria: abre a categoria e vê (ou corrige) os estabelecimentos dela. */
function byCategoryPanel(data, options, act) {
  const groups = new Map();
  for (const m of data.merchants) {
    if (m.category === UNCATEGORIZED) continue;
    if (!groups.has(m.category)) groups.set(m.category, []);
    groups.get(m.category).push(m);
  }
  const sorted = [...groups.entries()]
    .map(([category, list]) => ({
      category,
      list,
      total: list.reduce((s, m) => s + m.total, 0),
      mine: list.filter((m) => m.source === "você").length,
    }))
    .sort((a, b) => b.total - a.total);
  return panel(
    { title: "Por categoria", aside: "abra uma categoria para ver e corrigir o que está nela" },
    h(
      "div",
      { class: "stack", style: "gap:8px" },
      ...sorted.map((g) =>
        disclosure(
          {
            title: h("span", {}, dot(null, color(g.category)), " ", g.category),
            aside: `${money(g.total)} · ${g.list.length} estabelecimento(s)${g.mine ? ` · ${g.mine} escolhido(s) por você` : ""}`,
          },
          () => merchantTable(g.list, options, act),
        ),
      ),
    ),
    fine('"(sua)" = você escolheu; "(banco)" = veio do Itaú; "(automática)" = serviço de assinatura conhecido.'),
  );
}

function categorizeSection(data, ui, act) {
  const options = Object.assign([...data.category_options], {
    groups: data.category_groups?.length ? data.category_groups : null,
  });
  const pendingTotal = data.uncategorized.reduce((s, m) => s + m.total, 0);
  const search = h("input", {
    class: "search",
    type: "search",
    placeholder: "Buscar estabelecimento...",
    value: ui.filter,
  });
  const holder = h("div");
  const renderAll = () => {
    ui.filter = search.value;
    const term = search.value.trim().toLowerCase();
    const list = data.merchants.filter(
      (m) => !term || m.name.toLowerCase().includes(term) || m.category.toLowerCase().includes(term),
    );
    holder.replaceChildren(
      merchantTable(list.slice(0, 80), options, act, "Nenhum estabelecimento encontrado."),
      list.length > 80 ? fine(`Mostrando 80 de ${list.length}. Use a busca.`) : null,
    );
  };
  search.addEventListener("input", renderAll);
  renderAll();
  return page(
    byCategoryPanel(data, options, act), // fechado e curto: no topo, para conferir o que já foi categorizado
    panel(
      {
        title: `Sem categoria (${data.uncategorized.length})`,
        aside: data.uncategorized.length ? `${money(pendingTotal)} em todas as faturas · comece pelos maiores` : "",
      },
      data.uncategorized.length
        ? merchantTable(data.uncategorized, options, act)
        : empty("Tudo categorizado. Os insights já usam as suas categorias."),
      fine(
        "A categoria vale para o estabelecimento inteiro: todas as compras dele, das faturas passadas e das próximas.",
      ),
    ),
    panel({ title: "Todos os estabelecimentos", aside: search }, holder),
    disclosure(
      { title: "Como as categorias funcionam" },
      rows([
        ["Categoria do banco", "o Itaú já classifica a maioria das compras; agrupamos em categorias estáveis"],
        ["Sem categoria", 'o que o banco chama de "outros"/"diversos" ou não classifica'],
        ["Sua categoria", "vale para o estabelecimento inteiro e sempre vence a do banco"],
        ["Voltar ao banco", 'escolha "(categoria do banco)" na lista'],
      ]),
    ),
  );
}
