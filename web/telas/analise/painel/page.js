/**
 * Visão geral · Painel (/api/painel/resumo?mes=AAAA-MM): o mês inteiro contra as suas duas metas
 * (quanto sobrar e o teto do variável) e as leituras que mais pesam em reais.
 * Cada leitura e cada linha leva à tela de onde vem. Sem tabela, sem média.
 * Link direto: #/painel/AAAA-MM
 */

import { h } from "/assets/js/core/dom.js";
import { money } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  cached,
  inline,
  moneyInput,
  monthNav,
  page,
  pageHead,
  panel,
  progress,
  screen,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/painel";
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
// de onde vem cada linha do resultado (o id da tela no menu)
const SCREEN_OF = {
  Salário: "salario",
  Cartão: "cartoes",
  "Despesas fixas": "fixas",
  "Conta corrente": "conta",
  "Mercado Livre": "mercado-livre",
  Revenda: "revenda",
  "Ajuda da terapia": "conta",
  Rendimentos: "patrimonio",
};
const WITH_MONTH = new Set(["mes", "cartoes", "conta"]); // telas que abrem direto num mês

export async function mount(root, { get, post, path = [] }) {
  const ui = { month: /^\d{4}-\d{2}$/.test(path[0] ?? "") ? path[0] : null, messages: [] };
  // mês -> resposta: trocar de mês não espera o servidor nem pisca
  const cache = cached((month) => get(`${API}/resumo${month ? `?mes=${month}` : ""}`));
  const view = screen(root, {
    load: () => cache.get(ui.month ?? ""),
    draw: (data) => {
      const i = data.months.indexOf(data.month);
      for (const m of [data.months[i - 1], data.months[i + 1]]) if (m) cache.warm(m);
      return draw(data, ui, act);
    },
    auto: false, // tem campos para digitar
  });
  const act = {
    async go(month) {
      ui.month = month;
      ui.messages = [];
      history.replaceState(null, "", `#/painel/${month}`);
      view.refresh(await cache.get(month));
    },
    open(screenId, month) {
      location.hash = WITH_MONTH.has(screenId) ? `#/${screenId}/${month}` : `#/${screenId}`;
    },
    async goal(tipo, valor) {
      try {
        ui.messages = [alert((await post(`${API}/metas`, { tipo, valor })).message, "ok")];
      } catch (error) {
        ui.messages = [alert(error.message, "error")];
      }
      cache.clear();
      await view.refresh();
    },
    async reload() {
      ui.messages = [];
      cache.clear();
      await view.refresh();
    },
  };
  await view.refresh();
  return view;
}

// ---- tela ---------------------------------------------------------------------------------

function draw(data, ui, act) {
  ui.month = data.month;
  const noGoals = data.goal_save == null && data.goal_cap == null;
  return page(
    monthNav({
      months: data.months,
      month: data.month,
      home: data.today.slice(0, 7),
      label: (m) => capital(monthName(m)),
      onGo: act.go,
    }),
    pageHead({
      eyebrow: "Visão geral",
      title: "Painel",
      sub: subtitle(data),
      actions: [],
    }),
    alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn"))),
    noGoals ? goalsPanel(data, act, true) : null,
    goalTiles(data),
    data.readings.length ? readingsPanel(data, act) : null,
    resultPanel(data, act),
    noGoals ? null : goalsPanel(data, act, false),
  );
}

function subtitle(data) {
  if (data.future)
    return "Mês que ainda vai chegar: só o que já está contratado (salário, vendas já feitas, fixas e cartão já comprometido).";
  if (data.current) return "Mês atual: o que já aconteceu + o que já está contratado até o fim do mês.";
  return "Mês fechado: o que de fato entrou e saiu.";
}

// ---- metas ------------------------------------------------------------------------------------

function goalTiles(data) {
  return tiles(
    saveTile(data),
    capTile(data),
    tile({
      label: "Entra no mês",
      value: h("span", { class: "pos" }, money(data.came_in + data.coming_in)),
      foot: data.coming_in ? `${money(data.coming_in)} ainda vem` : "tudo já entrou",
    }),
    tile({
      label: "Sai no mês",
      value: h("span", { class: "loss" }, money(data.went_out + data.coming_out)),
      foot: data.coming_out ? `${money(data.coming_out)} ainda vence` : "tudo já saiu",
    }),
  );
}

function saveTile(data) {
  const sobra = data.current || data.future ? data.expected : data.saved;
  let foot = "defina quanto quer guardar por mês";
  if (data.goal_save != null) {
    const gap = sobra >= data.goal_save ? "dentro" : `faltam ${money(data.goal_save - sobra)}`;
    foot = `meta: guardar ${money(data.goal_save)} · ${gap}`;
  }
  let label = "Sobrou no mês";
  if (data.current) label = "Sobra prevista do mês";
  else if (data.future) label = "Sobra do contratado";
  return tile({ label, value: money(sobra), foot, variant: "hero" });
}

function capTile(data) {
  const cap = data.goal_cap;
  if (cap == null) {
    return tile({
      label: "Gasto variável",
      value: money(data.cap_used),
      foot: "cartão pessoal + Conta corrente (sem fixas)",
    });
  }
  const over = data.cap_used > cap;
  return tile({
    label: "Gasto variável",
    value: h("span", { class: over ? "loss" : "" }, money(data.cap_used)),
    foot: `de ${money(cap)} · ${over ? `passou ${money(data.cap_used - cap)}` : `cabem ${money(cap - data.cap_used)}`}`,
    extra: progress([{ value: Math.min(data.cap_used, cap), color: over ? "var(--danger)" : "var(--primary)" }], cap),
  });
}

function goalsPanel(data, act, first) {
  const field = (tipo, label, value, hint) => {
    const input = moneyInput({ value, label, onEnter: (v) => act.goal(tipo, readMoney(v)) });
    return h(
      "div",
      { class: "stack stack--tight" },
      h("b", {}, label),
      h("span", { class: "muted" }, hint),
      inline(
        input,
        button("Salvar", () => act.goal(tipo, readMoney(input.value)), { small: true }),
        value != null ? button("Tirar", () => act.goal(tipo, null), { small: true }) : null,
      ),
    );
  };
  return panel(
    {
      title: first ? "Comece pelas suas metas" : "Suas metas",
      aside: first ? "o Painel mede o mês contra elas" : "valem para todos os meses",
    },
    h(
      "div",
      { class: "cat-budgets" },
      field("sobra", "Guardar por mês", data.goal_save, "quanto quer que sobre de tudo que entra (negócios junto)"),
      field("teto", "Teto do variável", data.goal_cap, "cartão pessoal + Conta corrente; as fixas não entram"),
    ),
  );
}

/** "1.500,00" -> 1500 (vazio -> null). */
function readMoney(text) {
  const clean = String(text ?? "")
    .replace(/[^\d,.-]/g, "")
    .replace(/\./g, "")
    .replace(",", ".");
  return clean ? Number(clean) : null;
}

// ---- leituras ---------------------------------------------------------------------------------

function readingsPanel(data, act) {
  return panel(
    { title: "O que mais pesa", aside: "do que mais pesa em reais para o que menos pesa · clique para ver" },
    h(
      "ul",
      { class: "insights" },
      ...data.readings.map((r) => {
        const item = h(
          "li",
          { class: `insight insight--${r.tone} insight--link`, tabindex: "0", role: "button" },
          h("div", { class: "insight-title" }, r.title),
          r.detail ? h("div", { class: "insight-detail" }, r.detail) : null,
        );
        const open = () => act.open(r.screen, data.month);
        item.addEventListener("click", open);
        item.addEventListener("keydown", (e) => e.key === "Enter" && open());
        return item;
      }),
    ),
  );
}

// ---- resultado ------------------------------------------------------------------------------

function resultPanel(data, act) {
  const block = (title, parts, color) => {
    const max = Math.max(...parts.map((p) => p.done + p.coming), 1);
    return h(
      "div",
      { class: "stack stack--tight" },
      h("b", {}, title),
      ...parts.map((p) => {
        const row = h(
          "button",
          { type: "button", class: "spent-row spent-row--delta" },
          h("span", { class: "spent-name" }, p.label),
          h(
            "span",
            { class: "spent-bar" },
            progress(
              [
                { value: p.done, color },
                { value: p.coming, color, ghost: true },
              ],
              max,
            ),
          ),
          h("b", { class: "num" }, money(p.done + p.coming)),
          h("span", { class: "muted spent-pct" }, p.coming ? `${money(p.coming)} ainda vem` : ""),
        );
        row.addEventListener("click", () => act.open(SCREEN_OF[p.label] ?? "mes", data.month));
        return row;
      }),
    );
  };
  return panel(
    { title: "De onde veio e para onde foi", aside: "listrado = já contratado, ainda vem · clique para ver" },
    h(
      "div",
      { class: "stack" },
      data.in_parts.length ? block("Entrou", data.in_parts, "var(--ok)") : null,
      data.out_parts.length ? block("Saiu", data.out_parts, "var(--primary)") : null,
    ),
  );
}
