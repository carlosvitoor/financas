/**
 * Saídas · Conta corrente (/api/conta/resumo?mes=AAAA-MM): o seu comportamento na conta, por assunto.
 * Só o que nenhuma outra tela explica: sem faturas, salário, despesas fixas, Revenda, Mercado Livre e cofrinhos
 * (o rodapé diz quanto foi para cada uma). Cada mês é comparado com o anterior no mesmo período, sem média.
 * Os lançamentos só aparecem ao clicar num assunto ou numa pessoa; categorizar é feito ali mesmo.
 * Link direto: #/conta/AAAA-MM
 */

import { h } from "/assets/js/core/dom.js";
import { dayMonth, money } from "/assets/js/core/format.js";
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
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/conta";
const IGNORE = "Não contar";
const SHOWN_PEOPLE = 6;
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
const shortMonth = (key) => MONTHS[Number(key.slice(5, 7)) - 1];
const capital = (text) => text[0].toUpperCase() + text.slice(1);

export async function mount(root, { get, post, send, path = [] }) {
  const ui = {
    month: /^\d{4}-\d{2}$/.test(path[0] ?? "") ? path[0] : null,
    open: null, // "saida:Assunto" | "entrada:Assunto" | "pessoa:chave"
    allPeople: false,
    messages: [],
  };
  const picker = h("input", { type: "file", accept: ".pdf,application/pdf", hidden: true });
  root.append(picker);
  // mês -> resposta: trocar de mês não espera o servidor nem pisca
  const cache = cached((month) => get(`${API}/resumo${month ? `?mes=${month}` : ""}`));
  const fetchView = (month) => cache.get(month ?? "");

  const view = screen(root, {
    load: () => fetchView(ui.month),
    draw: (data) => {
      const i = data.months.indexOf(data.month);
      for (const m of [data.months[i - 1], data.months[i + 1]]) if (m) cache.warm(m);
      return draw(data, ui, act);
    },
    auto: false, // tem campos para escolher
  });

  const redraw = async () => view.refresh(await fetchView(ui.month));
  const changed = async (message, variant = "ok") => {
    ui.messages = [alert(message, variant)];
    cache.clear();
    await view.refresh();
  };
  const act = {
    async go(month) {
      ui.month = month;
      ui.open = null;
      history.replaceState(null, "", `#/conta/${month}`);
      await redraw();
    },
    toggle(key) {
      ui.open = ui.open === key ? null : key;
      view.redraw(); // os mesmos dados: não precisa do servidor
    },
    async show(key) {
      ui.open = key;
      await redraw();
      document.getElementById(key.startsWith("entrada:") ? "came-in" : "went-out")?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    },
    morePeople() {
      ui.allPeople = true;
      view.redraw();
    },
    async reload() {
      ui.messages = [];
      cache.clear();
      await view.refresh();
    },
    async categorize(line, category) {
      try {
        const r = await post(`${API}/categorias`, { key: line.key, direction: line.direction, category });
        await changed(`${line.name}: ${r.message}`);
      } catch (error) {
        await changed(error.message, "error");
      }
    },
    async resale(line, on) {
      try {
        const r = await post(`${API}/revenda`, { id: line.id, revenda: on });
        await changed(`${line.name}: ${r.message}`);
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
      const r = await send(`${API}/extrato`, file);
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
    title: "Conta corrente",
    sub: subtitle(data),
    actions: [button("Enviar extrato", act.upload, { variant: "primary" })],
  });
  const messages = alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn")));
  if (!data.month) {
    return page(
      head,
      messages,
      panel(
        { title: "Nenhum extrato ainda" },
        empty("Envie o PDF do extrato (botão Enviar extrato) ou coloque em data/conta/."),
      ),
    );
  }
  return page(
    monthNav({
      months: data.months,
      month: data.month,
      home: data.months.at(-1),
      label: (m) => capital(monthName(m)),
      onGo: act.go,
    }),
    head,
    messages,
    topTiles(data),
    data.changes.length ? changesPanel(data, act) : null,
    subjectsPanel(data, ui, act, "saida"),
    subjectsPanel(data, ui, act, "entrada"),
    data.people.length ? peoplePanel(data, ui, act) : null,
    data.uncategorized.length ? uncategorizedPanel(data, act) : null,
    data.marked.length ? markedPanel(data, act) : null,
    elsewhere(data),
  );
}

function subtitle(data) {
  if (!data.month) return "O que entra e sai da conta fora das outras telas.";
  const parts = ["Pix, débitos e entradas que nenhuma outra tela explica"];
  if (data.until) parts.push(`extrato até ${dayMonth(data.until)}`);
  if (data.previous_month) {
    parts.push(
      data.until
        ? `comparado com ${shortMonth(data.previous_month)} até o mesmo dia`
        : `comparado com ${shortMonth(data.previous_month)}`,
    );
  }
  return `${parts.join(" · ")}.`;
}

/** "R$ 120 a mais que novembro" (sem mês anterior, nada). `costly`: mais é ruim (saídas). */
function versus(now, before, data, costly = true) {
  if (before == null || !data.previous_month) return null;
  const diff = now - before;
  if (Math.abs(diff) < 0.5) return h("span", { class: "muted" }, `igual a ${shortMonth(data.previous_month)}`);
  const bad = costly ? diff > 0 : diff < 0;
  return h(
    "span",
    { class: bad ? "loss" : "pos" },
    `${diff > 0 ? "▲" : "▼"} ${money(Math.abs(diff))} ${diff > 0 ? "a mais" : "a menos"} que ${shortMonth(data.previous_month)}`,
  );
}

function topTiles(data) {
  const t = data.totals;
  const b = data.before ?? {};
  return tiles(
    tile({
      label: "Saiu",
      value: money(t.went_out),
      foot: versus(t.went_out, b.went_out, data) ?? "fora faturas, fixas e Revenda",
      variant: "hero",
    }),
    tile({
      label: "Entrou",
      value: money(t.came_in),
      foot: versus(t.came_in, b.came_in, data, false) ?? "fora salário e vendas",
    }),
    tile({
      label: "Saiu por Pix",
      value: money(t.pix_out),
      foot: versus(t.pix_out, b.pix_out, data) ?? "",
    }),
    tile({
      label: "Débitos e boletos",
      value: money(t.debits),
      foot: versus(t.debits, b.debits, data) ?? "débito automático, boleto, imposto",
    }),
  );
}

function changesPanel(data, act) {
  return panel(
    { title: "O que mudou", aside: `em relação a ${shortMonth(data.previous_month)} · clique para ver` },
    h(
      "ul",
      { class: "insights" },
      ...data.changes.map((c) => {
        const item = h(
          "li",
          { class: `insight insight--${c.tone} insight--link`, tabindex: "0", role: "button" },
          h("div", { class: "insight-title" }, c.title),
          h("div", { class: "insight-detail" }, c.detail),
        );
        const open = () => act.show(`${c.direction}:${c.subject}`);
        item.addEventListener("click", open);
        item.addEventListener("keydown", (e) => e.key === "Enter" && open());
        return item;
      }),
    ),
  );
}

// ---- por assunto ----------------------------------------------------------------------------

function subjectsPanel(data, ui, act, direction) {
  const out = direction === "saida";
  const subjects = out ? data.out_subjects : data.in_subjects;
  const total = out ? data.totals.went_out : data.totals.came_in;
  const section = panel(
    {
      title: out ? "Para onde foi" : "De onde veio",
      aside: subjects.length ? `${money(total)} · clique num assunto` : null,
    },
    subjects.length
      ? h(
          "div",
          { class: "spent-list" },
          ...subjects.map((s) => subjectRow(s, Math.max(...subjects.map((x) => x.value), 1), data, ui, act)),
        )
      : empty(out ? "Nada saiu da conta fora das outras telas." : "Nada entrou fora do salário e das vendas."),
  );
  section.id = out ? "went-out" : "came-in";
  return section;
}

function subjectRow(s, max, data, ui, act) {
  const key = `${s.direction}:${s.name}`;
  const isOpen = ui.open === key;
  const row = h(
    "button",
    {
      type: "button",
      class: `spent-row spent-row--delta${isOpen ? " spent-row--open" : ""}`,
      "aria-expanded": String(isOpen),
    },
    h("span", { class: "spent-name" }, s.name, h("span", { class: "muted" }, ` · ${s.count}x`)),
    h(
      "span",
      { class: "spent-bar" },
      progress([{ value: s.value, color: s.direction === "saida" ? "var(--primary)" : "var(--ok)" }], max),
    ),
    h("b", { class: "num" }, money(s.value)),
    h("span", { class: "spent-pct" }, versus(s.value, s.previous, data, s.direction === "saida") ?? ""),
  );
  row.addEventListener("click", () => act.toggle(key));
  return h("div", {}, row, isOpen ? entries(s.lines, data, act) : null);
}

/** Lançamentos, com a troca de categoria ali mesmo (e "É da Revenda" no que é de Negócios). */
function entries(lines, data, act) {
  if (!lines.length) return h("div", { class: "spent-entries" }, empty("Nenhum lançamento neste mês."));
  return h(
    "ul",
    { class: "spent-entries" },
    ...lines.map((l) =>
      h(
        "li",
        {},
        h("span", { class: "muted" }, dayMonth(l.day)),
        h(
          "span",
          { class: "spent-entry-name" },
          l.name,
          h("span", { class: "muted" }, ` · ${l.how}`),
          l.business
            ? h(
                "span",
                { class: "entry-action" },
                button("É da Revenda", () => act.resale(l, true), { small: true }),
              )
            : null,
        ),
        categoryPicker(data, l, act),
        h("b", { class: `num${l.direction === "entrada" ? " pos" : ""}` }, money(l.amount)),
      ),
    ),
  );
}

function categoryPicker(data, l, act) {
  const groups = l.direction === "saida" ? data.out_options : data.in_options;
  const select = groupedSelect(
    groups,
    l.category,
    (value) => {
      if (value === "__nova__") {
        select.value = l.category;
        inlinePrompt(select, {
          placeholder: "Nome da nova categoria",
          onSave: (name) => act.categorize(l, name),
        });
        return;
      }
      act.categorize(l, value || null);
    },
    { extra: [[IGNORE, "Não contar (não é gasto nem renda)"]] },
  );
  select.classList.add("spent-select");
  select.setAttribute("aria-label", `Categoria de ${l.name}`);
  return select;
}

// ---- pessoas --------------------------------------------------------------------------------

function peoplePanel(data, ui, act) {
  const people = ui.allPeople ? data.people : data.people.slice(0, SHOWN_PEOPLE);
  const max = Math.max(...data.people.map((p) => p.sent + p.received), 1);
  return panel(
    { title: "Pix com pessoas", aside: "para quem você mandou e de quem recebeu · clique para ver" },
    h(
      "div",
      { class: "spent-list" },
      ...people.map((p) => {
        const key = `pessoa:${p.key}`;
        const isOpen = ui.open === key;
        const row = h(
          "button",
          {
            type: "button",
            class: `spent-row spent-row--delta${isOpen ? " spent-row--open" : ""}`,
            "aria-expanded": String(isOpen),
          },
          h("span", { class: "spent-name" }, p.name, h("span", { class: "muted" }, ` · ${p.count}x`)),
          h(
            "span",
            { class: "spent-bar" },
            progress(
              [
                { value: p.sent, color: "var(--primary)" },
                { value: p.received, color: "var(--ok)" },
              ],
              max,
            ),
          ),
          // o maior na coluna do valor; se houve os dois, o outro ao lado
          ...(p.sent >= p.received
            ? [signed(-p.sent), p.received ? signed(p.received, "spent-pct") : h("span")]
            : [signed(p.received), p.sent ? signed(-p.sent, "spent-pct") : h("span")]),
        );
        row.addEventListener("click", () => act.toggle(key));
        return h("div", {}, row, isOpen ? entries(p.lines, data, act) : null);
      }),
      !ui.allPeople && data.people.length > SHOWN_PEOPLE
        ? h(
            "div",
            { class: "gap-top" },
            button(`Ver as outras ${data.people.length - SHOWN_PEOPLE} pessoas`, act.morePeople, { small: true }),
          )
        : null,
    ),
  );
}

/** "−R$ 180,00" / "+R$ 280,00" (entrada em verde). */
function signed(value, extra = "") {
  const cls = `num${value > 0 ? " pos" : ""}${extra ? ` ${extra}` : ""}`;
  return h("b", { class: cls }, `${value > 0 ? "+" : "−"}${money(Math.abs(value))}`);
}

// ---- pendências -----------------------------------------------------------------------------

function uncategorizedPanel(data, act) {
  return panel(
    {
      title: `${data.uncategorized.length} lançamento(s) sem categoria`,
      aside: "escolha a categoria: vale para os próximos dessa pessoa também",
    },
    entries(data.uncategorized, data, act),
  );
}

function markedPanel(data, act) {
  return panel(
    { title: "Você marcou como Revenda", aside: "saem desta tela; desfaça se foi engano" },
    h(
      "ul",
      { class: "spent-entries" },
      ...data.marked.map((l) =>
        h(
          "li",
          {},
          h("span", { class: "muted" }, dayMonth(l.day)),
          h("span", { class: "spent-entry-name" }, l.name, h("span", { class: "muted" }, ` · ${l.how}`)),
          button("Desfazer", () => act.resale(l, false), { small: true }),
          h("b", { class: `num${l.direction === "entrada" ? " pos" : ""}` }, money(l.amount)),
        ),
      ),
    ),
  );
}

/** Rodapé de conferência: nada sumiu, só está em outra tela (ou é a ajuda que paga a terapia). */
function elsewhere(data) {
  const list = (items) => items.map((e) => `${e.screen} ${money(e.value)}`).join(" · ");
  const parts = [];
  if (data.elsewhere_out.length) parts.push(`Saídas fora desta tela: ${list(data.elsewhere_out)}.`);
  if (data.elsewhere_in.length) parts.push(`Entradas fora desta tela: ${list(data.elsewhere_in)}.`);
  return parts.length ? fine(parts.join(" ")) : null;
}
