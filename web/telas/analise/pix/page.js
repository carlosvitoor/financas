/**
 * Visão geral · Mapear Pix (provisória): quem é cada pessoa dos seus Pix.
 * Cliente, fornecedor, pessoal ou avulsa (só entrada). O papel vale para a pessoa inteira e pode
 * ter exceção por valor (ex.: R$ 280 da mãe = pessoal; os outros valores dela = avulsa).
 * Base para refazer Negócios. Os palpites vêm das categorias que você já escolheu na Conta corrente.
 */

import { h } from "/assets/js/core/dom.js";
import { dateBr, money } from "/assets/js/core/format.js";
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

export async function mount(root, { get, post }) {
  const ui = { direction: "entrada", only: "pendentes", messages: [] };
  const view = screen(root, {
    load: () => get(`${API}/resumo`),
    draw: (data) => draw(data, ui, actions),
    auto: false, // não redesenhar sozinho no meio do mapeamento
  });
  const actions = {
    refresh: () => view.refresh(),
    set(patch) {
      Object.assign(ui, patch);
      view.refresh();
    },
    async save(body) {
      try {
        await post(`${API}/papel`, body);
        ui.messages = [];
      } catch (error) {
        ui.messages = [alert(error.message, "error")];
      }
      await view.refresh();
    },
    async acceptAll() {
      ui.messages = [alert((await post(`${API}/aceitar-sugestoes`, {})).message, "ok")];
      await view.refresh();
    },
  };
  await view.refresh();
  return view;
}

function draw(data, ui, act) {
  const label = Object.fromEntries(Object.values(data.roles).flatMap((list) => list.map((r) => [r.value, r.label])));
  const pendingOf = (d) => data.people.filter((p) => p.direction === d && p.pending).length;
  const people = data.people.filter((p) => p.direction === ui.direction && (ui.only === "todas" || p.pending));
  return page(
    pageHead({
      eyebrow: "Visão geral",
      title: "Mapear Pix",
      sub: "Provisório: diga quem é cada pessoa dos seus Pix, para refazer Negócios em cima disso",
      actions: [
        stamp(),
        button("Atualizar", act.refresh),
        data.suggestions
          ? button(`Aceitar ${data.suggestions} sugestão(ões)`, act.acceptAll, { variant: "primary" })
          : null,
      ].filter(Boolean),
    }),
    alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn"))),
    summaryTiles(data, label),
    tabs(
      [
        { value: "entrada", label: "Entradas", count: pendingOf("entrada") },
        { value: "saida", label: "Saídas", count: pendingOf("saida") },
      ],
      ui.direction,
      (direction) => act.set({ direction, messages: [] }),
    ),
    panel(
      {
        title: ui.direction === "entrada" ? "Quem te mandou Pix" : "Para quem você mandou Pix",
        aside: segmented(
          [
            { value: "pendentes", label: "Falta mapear" },
            { value: "todas", label: "Todas" },
          ],
          ui.only,
          (only) => act.set({ only }),
        ),
      },
      peopleTable(people, data.roles[ui.direction], label, act, ui.only),
    ),
    howPanel(),
  );
}

function summaryTiles(data, label) {
  const total = (direction, role) => data.totals[direction]?.[role] ?? 0;
  const done = data.pix - data.pending;
  return tiles(
    tile({
      label: "Falta mapear",
      value: `${data.pending} Pix`,
      variant: "hero",
      foot: data.pix ? `${done} de ${data.pix} já têm papel` : "nenhum Pix nos extratos",
    }),
    tile({ label: `${label.cliente} (entrou)`, value: money(total("entrada", "cliente")) }),
    tile({ label: `${label.fornecedor} (saiu)`, value: money(total("saida", "fornecedor")) }),
    tile({
      label: label.pessoal,
      value: money(total("entrada", "pessoal")),
      foot: `entrou · saiu ${money(total("saida", "pessoal"))} · avulsa ${money(total("entrada", "avulsa"))}`,
    }),
  );
}

function peopleTable(people, roles, label, act, only) {
  const options = roles.map((r) => ({ value: r.value, label: r.label }));
  return dataTable(
    [
      { title: "Pessoa", render: (p) => personCell(p, label) },
      { title: "Pix", num: true, render: (p) => p.count, muted: () => true },
      { title: "Total", num: true, strong: true, render: (p) => money(p.total) },
      { title: "Último", render: (p) => dateBr(p.last_day), muted: () => true },
      { title: "Papel", render: (p) => roleCell(p, options, label, act) },
    ],
    people,
    { emptyText: only === "pendentes" ? "Tudo mapeado por aqui." : "Nenhum Pix nos extratos." },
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

function roleCell(p, options, label, act) {
  const save = (papel, valor = null) => act.save({ direcao: p.direction, chave: p.key, valor, papel });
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
      ["Papel", "vale para todos os Pix da pessoa, passados e futuros; entrada e saída são separadas"],
      ["Por valor", "quando a pessoa manda valores diferentes: ex. R$ 280 da mãe = pessoal, o resto = avulsa"],
      ["Avulsa", "entrada que não é de cliente nem pessoal (só para o que entra)"],
      ["Sugestão", "vem da categoria que você já escolheu na Conta corrente; nada é salvo sem você aceitar"],
      ["Fica de fora", "Pix entre contas suas, dinheiro das vendas (Pix seu), Pix devolvido e pagamento por QR"],
      ["Onde fica", "data/conta/pix_papeis.json (fora do git)"],
    ]),
  );
}
