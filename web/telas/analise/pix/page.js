/**
 * Visão geral · Mapear Pix (provisória): o papel de cada Pix da conta, base para refazer Negócios.
 * Pessoas: quem é cada um (cliente, fornecedor, pessoal, avulsa), com exceção por valor.
 * Pix um a um: o papel calculado de cada Pix, com o motivo; a sua correção vale só para aquele Pix.
 * Pix de cliente só é venda com valor de revenda e Pix para fornecedor até 5 dias antes ou depois.
 */

import { h } from "/assets/js/core/dom.js";
import { dateBr, money, monthShort } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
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
  const ui = { section: "pix", direction: "entrada", only: "conferir", month: "", messages: [] };
  const view = screen(root, {
    load: () => get(`${API}/resumo`),
    draw: (data) => draw(data, ui, actions),
    auto: false, // não redesenhar sozinho no meio do mapeamento
  });
  const send = async (path, body) => {
    try {
      const result = await post(`${API}/${path}`, body);
      ui.messages = path === "aceitar-sugestoes" ? [alert(result.message, "ok")] : [];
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
    acceptAll: () => send("aceitar-sugestoes", {}),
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
      sub: "Provisório: o papel de cada Pix, para refazer Negócios em cima disso",
      actions: [
        stamp(),
        button("Atualizar", act.refresh),
        data.suggestions
          ? button(`Aceitar ${data.suggestions} sugestão(ões) de pessoas`, act.acceptAll, { variant: "primary" })
          : null,
      ].filter(Boolean),
    }),
    alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn"))),
    summaryTiles(data, label),
    tabs(
      [
        { value: "pix", label: "Pix um a um", count: data.pending + data.to_check },
        { value: "pessoas", label: "Pessoas", count: data.people_pending },
      ],
      ui.section,
      (section) => act.set({ section, messages: [] }),
    ),
    ui.section === "pix" ? pixSection(data, ui, act, label) : peopleSection(data, ui, act, label),
    howPanel(),
  );
}

function summaryTiles(data, label) {
  const total = (direction, role) => data.totals[direction]?.[role] ?? 0;
  return tiles(
    tile({
      label: "Falta mapear",
      value: `${data.pending} Pix`,
      variant: "hero",
      foot: `${data.to_check} para conferir · ${data.pix.length} Pix no total`,
    }),
    tile({
      label: `${label.cliente} (vendas)`,
      value: money(total("entrada", "cliente")),
      foot: `${label.fornecedor}: ${money(total("saida", "fornecedor"))}`,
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
  const shown = data.pix.filter(
    (p) => (ui.only === "todos" || !p.role || p.source === "conferir") && (!ui.month || p.day.startsWith(ui.month)),
  );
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
            { value: "conferir", label: "Falta mapear ou conferir" },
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
      { emptyText: ui.only === "conferir" ? "Nada para mapear ou conferir aqui." : "Nenhum Pix." },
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
  const people = data.people.filter((p) => p.direction === ui.direction && (ui.only === "todos" || !p.role));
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
      "Quem é cada pessoa é só o ponto de partida: cada Pix pode ser corrigido em Pix um a um. Fornecedor que é gasto seu (não da revenda) marque como Pessoal.",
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
      p.suggestion ? pill(`sugestão: ${label[p.suggestion]}`, "info") : null,
    ),
  ];
}

function personRole(p, options, label, act) {
  const save = (papel, valor = null) => act.person({ direcao: p.direction, chave: p.key, valor, papel });
  return h(
    "div",
    { class: "stack" },
    segmented(options, p.role, (role) => save(role)),
    p.amounts.length > 1 ? amountRules(p, options, label, save) : null,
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

function howPanel() {
  return disclosure(
    { title: "Como funciona" },
    rows([
      ["Pessoas", "quem é cada um, por direção; é o ponto de partida de cada Pix, não a palavra final"],
      ["Venda", "Pix de cliente com valor de revenda e Pix para fornecedor até 5 dias antes ou depois"],
      ["Valor de revenda", "múltiplo de R$ 25 ou R$ 35, mais 0, 10 ou 15 de frete"],
      ["Conferir", "cliente sem fornecedor perto ou com valor fora do padrão (amigo?), ou palpite de cliente novo"],
      ["Sua correção", "vale só para aquele Pix; Voltar ao calculado desfaz"],
      ["Fornecedor que é gasto seu", "marque como Pessoal: não conta como fornecedor perto de venda"],
      ["Fica de fora", "Pix entre contas suas, dinheiro das vendas (Pix seu), Pix devolvido e pagamento por QR"],
      ["Onde fica", "data/conta/pix_papeis.json (fora do git)"],
    ]),
  );
}
