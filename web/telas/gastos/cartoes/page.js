/**
 * Saídas · Cartões (/api/cartoes/resumo?mes=AAAA-MM&cartao=): gestão, não extrato.
 * Um mês de fatura de cada vez, os cartões somados (ou um só):
 * negócio x pessoal, teto do mês, onde cortar, para onde foi o pessoal e o que já está preso nos próximos meses.
 * Os lançamentos só aparecem ao clicar numa categoria; categorizar é feito ali mesmo.
 * Link direto: #/cartoes/AAAA-MM
 */

import { h } from "/assets/js/core/dom.js";
import { cleanName, competence, dayMonth, money } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  cached,
  empty,
  fine,
  groupedSelect,
  inlinePrompt,
  monthNav,
  page,
  pageHead,
  panel,
  progress,
  screen,
  segmented,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/cartoes";
const UNCATEGORIZED = "Sem categoria";
const SHOWN_CATEGORIES = 8;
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
const monthName = (key) => `${MONTHS[Number(key.slice(5, 7)) - 1]} de ${key.slice(0, 4)}`;
const capital = (text) => text[0].toUpperCase() + text.slice(1);
const tone = (value) => (value < 0 ? "loss" : "");

export async function mount(root, { get, post, send, path = [] }) {
  const ui = {
    month: /^\d{4}-\d{2}$/.test(path[0] ?? "") ? path[0] : null,
    card: null,
    open: null, // categoria aberta (lançamentos)
    messages: [],
  };
  const picker = h("input", { type: "file", accept: ".pdf,application/pdf", hidden: true });
  root.append(picker);
  // "mês|cartão" -> resposta: trocar de mês não espera o servidor nem pisca
  const cache = cached((key) => {
    const [month, card] = key.split("|");
    const q = new URLSearchParams();
    if (month) q.set("mes", month);
    if (card) q.set("cartao", card);
    return get(`${API}/resumo${q.size ? `?${q}` : ""}`);
  });
  const fetchView = (month, card) => cache.get(`${month ?? ""}|${card ?? ""}`);

  const view = screen(root, {
    load: () => fetchView(ui.month, ui.card),
    draw: (data) => {
      const i = data.months.indexOf(data.month);
      for (const m of [data.months[i - 1], data.months[i + 1]]) if (m) cache.warm(`${m}|${ui.card ?? ""}`);
      return draw(data, ui, act);
    },
    auto: false, // tem campos para digitar
  });

  const changed = async (message, variant = "ok") => {
    ui.messages = [alert(message, variant)];
    cache.clear();
    await view.refresh();
  };
  const act = {
    async go(month) {
      ui.month = month;
      ui.open = null;
      history.replaceState(null, "", `#/cartoes/${month}`);
      view.refresh(await fetchView(month, ui.card));
    },
    async card(card) {
      ui.card = card || null;
      ui.open = null;
      view.refresh(await fetchView(ui.month, ui.card));
    },
    toggle(category) {
      ui.open = ui.open === category ? null : category;
      fetchView(ui.month, ui.card).then((data) => view.refresh(data));
    },
    /** Abre a categoria em "Para onde foi" e leva a tela até ela. */
    async show(category) {
      ui.open = category;
      await view.refresh(await fetchView(ui.month, ui.card));
      document.getElementById("spent")?.scrollIntoView({ behavior: "smooth", block: "start" });
    },
    async reload() {
      cache.clear();
      ui.messages = [];
      await view.refresh();
    },
    async categorize(merchant, category, label) {
      try {
        const r = await post(`${API}/categorias`, { merchant, category });
        await changed(`${label}: ${r.message}`);
      } catch (error) {
        await changed(error.message, "error");
      }
    },
    async budget(categoria, valor) {
      try {
        const r = await post(`${API}/teto`, { categoria, valor });
        await changed(r.message);
      } catch (error) {
        await changed(error.message, "error");
      }
    },
    upload: () => picker.click(),
  };

  picker.addEventListener("change", async () => {
    const file = picker.files[0];
    picker.value = "";
    if (!file) return;
    try {
      const r = await send(`${API}/fatura`, file);
      ui.month = null;
      await changed(r.message);
    } catch (error) {
      await changed(error.message, "error");
    }
  });

  await view.refresh();
  return view;
}

// ---- tela ---------------------------------------------------------------------------------

function draw(data, ui, act) {
  ui.month = data.month;
  const head = pageHead({
    eyebrow: "Saídas",
    title: "Cartões",
    sub: subtitle(data),
    actions: [
      data.all_cards.length > 1
        ? segmented(
            [{ value: "", label: "Todos" }, ...data.all_cards.map((c) => ({ value: c.id, label: c.bank }))],
            data.card ?? "",
            (card) => act.card(card),
          )
        : null,
      button("Enviar fatura", act.upload, { variant: "primary" }),
    ].filter(Boolean),
  });
  const messages = alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn")));
  if (!data.months.length) {
    return page(
      head,
      messages,
      panel(
        { title: "Nenhuma fatura ainda" },
        empty("Envie o PDF da fatura (botão Enviar fatura) ou coloque em data/cartoes/<banco>/."),
      ),
    );
  }
  const closed = data.cards.some((c) => c.closed);
  return page(
    monthNav({
      months: data.months,
      month: data.month,
      home: data.months.filter((m) => m <= data.today.slice(0, 7)).at(-1) ?? data.months[0],
      label: (m) => `Fatura de ${monthName(m)}`,
      onGo: act.go,
    }),
    head,
    messages,
    topTiles(data),
    closed ? spentPanel(data, ui, act) : null,
    data.business_lines.length ? businessPanel(data, ui, act) : null,
    commitmentsPanel(data),
    data.uncategorized.length
      ? fine(`${data.uncategorized.length} estabelecimento(s) sem categoria: classifique na aba Classificar.`)
      : null,
  );
}

function subtitle(data) {
  const parts = data.cards.map((c) =>
    c.closed
      ? `${c.bank}: fechada, vence ${dayMonth(c.due)}`
      : `${c.bank}: ainda não fechou (vence ${dayMonth(c.due)}), só o que já está preso nela`,
  );
  return parts.length ? `${parts.join(" · ")}.` : "Nenhum cartão com fatura neste mês.";
}

// ---- números do topo ------------------------------------------------------------------------

function topTiles(data) {
  const used = data.personal + data.committed_personal;
  const personalFoot = data.open
    ? data.personal
      ? `${money(data.personal)} gastos + ${money(data.committed_personal)} já presos nas faturas abertas`
      : "faturas ainda abertas: só parcelas e assinaturas já compradas"
    : "o que você consumiu (sem estoque e fornecedores)";
  const byCard = data.cards.map((c) => `${c.bank} ${money(c.to_pay)}${c.closed ? "" : " (até agora)"}`).join(" · ");
  return tiles(
    tile({
      label: "Pessoal",
      value: money(used),
      variant: "hero",
      foot: personalFoot,
    }),
    tile({
      label: "Negócio",
      value: money(data.business),
      foot: data.business ? "estoque e fornecedores: não é consumo seu" : "nada de negócio nas faturas fechadas",
    }),
    tile({ label: "A pagar", value: h("span", { class: "loss" }, money(data.to_pay)), foot: byCard || "—" }),
  );
}

// ---- para onde foi --------------------------------------------------------------------------

function spentPanel(data, ui, act) {
  const lines = data.categories.filter((c) => c.value > 0);
  const total = lines.reduce((s, c) => s + c.value, 0);
  const max = Math.max(...lines.map((c) => c.value), 1);
  const shown =
    ui.open && !lines.slice(0, SHOWN_CATEGORIES).some((c) => c.category === ui.open)
      ? [...lines.slice(0, SHOWN_CATEGORIES), lines.find((c) => c.category === ui.open)].filter(Boolean)
      : lines.slice(0, SHOWN_CATEGORIES);
  const rest = lines.filter((c) => !shown.includes(c));
  const restTotal = rest.reduce((s, c) => s + c.value, 0);
  const section = panel(
    { title: "Para onde foi o pessoal", aside: `${money(total)} nas faturas fechadas · clique numa categoria` },
    h(
      "div",
      { class: "spent-list" },
      ...shown.map((c) => categoryRow(c, total, max, data, ui, act)),
      rest.length ? moreRow(rest, restTotal, total, max, data, ui, act) : null,
    ),
  );
  section.id = "spent";
  return section;
}

function categoryRow(c, total, max, data, ui, act) {
  const isOpen = ui.open === c.category;
  const row = h(
    "button",
    { type: "button", class: `spent-row${isOpen ? " spent-row--open" : ""}`, "aria-expanded": String(isOpen) },
    h("span", { class: "spent-name" }, c.category),
    h(
      "span",
      { class: "spent-bar" },
      progress([{ value: c.value, color: c.category === UNCATEGORIZED ? "var(--cat-outros)" : "var(--primary)" }], max),
    ),
    h("b", { class: "num" }, money(c.value)),
    h("span", { class: "muted spent-pct" }, `${Math.round((c.value / (total || 1)) * 100)}%`),
  );
  row.addEventListener("click", () => act.toggle(c.category));
  return h("div", {}, row, isOpen ? entries(data, (t) => t.category === c.category && !t.business, act) : null);
}

function moreRow(rest, restTotal, total, max, data, ui, act) {
  const key = "__outras__";
  const isOpen = ui.open === key;
  const row = h(
    "button",
    { type: "button", class: `spent-row${isOpen ? " spent-row--open" : ""}` },
    h("span", { class: "spent-name" }, `Outras ${rest.length} categorias`),
    h("span", { class: "spent-bar" }, progress([{ value: restTotal, color: "var(--cat-outros)" }], max)),
    h("b", { class: "num" }, money(restTotal)),
    h("span", { class: "muted spent-pct" }, `${Math.round((restTotal / (total || 1)) * 100)}%`),
  );
  row.addEventListener("click", () => act.toggle(key));
  const names = new Set(rest.map((c) => c.category));
  return h("div", {}, row, isOpen ? entries(data, (t) => names.has(t.category) && !t.business, act) : null);
}

/** Lançamentos de uma categoria, com a troca de categoria ali mesmo. */
function entries(data, filter, act) {
  const list = data.transactions.filter(filter);
  const banks = new Map(data.all_cards.map((c) => [c.id, c.bank]));
  if (!list.length) return h("div", { class: "spent-entries" }, empty("Nenhum lançamento."));
  return h(
    "ul",
    { class: "spent-entries" },
    ...list.map((t) =>
      h(
        "li",
        {},
        h("span", { class: "muted" }, dayMonth(t.day)),
        h(
          "span",
          { class: "spent-entry-name" },
          cleanName(t.name),
          t.installment ? h("span", { class: "muted" }, ` · parcela ${t.installment}`) : null,
          data.all_cards.length > 1 ? h("span", { class: "muted" }, ` · ${banks.get(t.card) ?? t.card}`) : null,
        ),
        t.source === "automática" && t.name.startsWith("IOF")
          ? h("span", { class: "muted" }, t.category)
          : categoryPicker(data, t, act),
        h("b", { class: `num${t.amount < 0 ? " pos" : ""}` }, money(t.amount)),
      ),
    ),
  );
}

function categoryPicker(data, t, act) {
  const select = groupedSelect(data.category_groups, t.category, (value) => {
    if (value === "__nova__") {
      select.value = t.category;
      inlinePrompt(select, {
        placeholder: "Nome da nova categoria",
        onSave: (name) => act.categorize(t.merchant, name, t.name),
      });
      return;
    }
    act.categorize(t.merchant, value || null, t.name);
  });
  select.classList.add("spent-select");
  select.setAttribute("aria-label", `Categoria de ${t.name}`);
  return select;
}

// ---- negócio --------------------------------------------------------------------------------

function businessPanel(data, ui, act) {
  return panel(
    { title: "Negócio", aside: "fica fora do pessoal" },
    h(
      "div",
      { class: "spent-list" },
      ...data.business_lines.map((c) => {
        const key = `negocio:${c.category}`;
        const isOpen = ui.open === key;
        const row = h(
          "button",
          { type: "button", class: `spent-row${isOpen ? " spent-row--open" : ""}` },
          h("span", { class: "spent-name" }, c.category),
          h(
            "span",
            { class: "spent-bar" },
            progress([{ value: c.value, color: "var(--cat-outros)" }], data.business || 1),
          ),
          h("b", { class: "num" }, money(c.value)),
          h("span", { class: "muted spent-pct" }, `${c.count}x`),
        );
        row.addEventListener("click", () => act.toggle(key));
        return h("div", {}, row, isOpen ? entries(data, (t) => t.business && t.category === c.category, act) : null);
      }),
    ),
  );
}

// ---- compromissos -----------------------------------------------------------------------------

function commitmentsPanel(data) {
  const months = data.commitments.filter((c) => c.installments + c.subscriptions > 0);
  if (!months.length) return null;
  const max = Math.max(...months.map((c) => c.installments + c.subscriptions), 1);
  const budget = data.budget_total;
  return panel(
    {
      title: "Já preso nos próximos meses",
      aside: "parcelas já compradas + assinaturas, por fatura",
    },
    h(
      "div",
      { class: "commit-list" },
      ...months.map((c) => {
        const total = c.installments + c.subscriptions;
        return h(
          "div",
          { class: "commit-row" },
          h("span", { class: "commit-month" }, capital(competence(c.competence))),
          h(
            "span",
            { class: "spent-bar" },
            progress(
              [
                { value: c.installments, color: "var(--primary)" },
                { value: c.subscriptions, color: "var(--primary)", ghost: true },
              ],
              max,
              { split: true },
            ),
          ),
          h("b", { class: "num" }, money(total)),
          h(
            "span",
            { class: "commit-note fine" },
            budget != null
              ? h("span", { class: tone(budget - c.personal) }, `cabe ${money(budget - c.personal)} de novo`)
              : null,
            c.ending.length
              ? h(
                  "span",
                  {},
                  `${budget != null ? " · " : ""}última parcela: ${c.ending.map((e) => `${cleanName(e.name)} (${money(e.amount)})`).join(", ")}`,
                )
              : null,
          ),
        );
      }),
    ),
    data.subscriptions.length
      ? h(
          "p",
          { class: "fine" },
          `Assinaturas (parte clara da barra): ${data.subscriptions.map((s) => `${cleanName(s.name)} ${money(s.monthly)}`).join(" · ")}.`,
        )
      : null,
  );
}

// ---- sem categoria ----------------------------------------------------------------------------
