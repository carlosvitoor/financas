/**
 * Entradas · Negócios: quanto entrou dos compradores x quanto saiu para os fornecedores, mês a mês.
 * Marcar um comprador/fornecedor muda a categoria dele na Conta corrente (vale para todos os Pix dele).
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
  fine,
  page,
  pageHead,
  panel,
  screen,
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

export async function mount(root, { get, post }) {
  const ui = { messages: [], filter: "" };
  const view = screen(root, {
    load: () => get("/api/negocios/resumo"),
    draw: (data) => draw(data, ui, act),
    auto: false,
  });
  const act = {
    refresh: () => view.refresh(),
    async assign(party, direction, category) {
      try {
        await post("/api/conta/categorias", { key: party.key, direction, category });
        ui.messages = [
          alert(category ? `${party.name}: agora em "${category}".` : `${party.name}: saiu do negócio.`, "ok"),
        ];
      } catch (error) {
        ui.messages = [alert(error.message, "error")];
      }
      await view.refresh();
    },
  };
  await view.refresh();
  return view;
}

function partyTable(list, action, emptyText) {
  return dataTable(
    [
      {
        title: "Nome",
        render: (p) => [p.name, h("div", { class: "fine" }, `${p.count} Pix · último em ${dateBr(p.last_day)}`)],
      },
      { title: "Total", num: true, strong: true, render: (p) => money(p.total) },
      { title: "", render: action },
    ],
    list,
    { emptyText },
  );
}

function pickPanel(title, aside, candidates, ui, onPick, label) {
  const search = h("input", { class: "search", type: "search", placeholder: "Buscar nome...", value: ui.filter });
  const holder = h("div");
  const render = () => {
    ui.filter = search.value;
    const term = search.value.trim().toLowerCase();
    const list = candidates.filter((p) => !term || p.name.toLowerCase().includes(term));
    holder.replaceChildren(
      partyTable(list, (p) => button(label, () => onPick(p), { small: true }), "Ninguém para marcar."),
    );
  };
  search.addEventListener("input", render);
  render();
  return disclosure({ title, aside }, h("div", { class: "stack", style: "gap:8px" }, search, holder));
}

function business(b, data, ui, act) {
  const active = b.months.filter((m) => m.income || m.cost);
  return page(
    tiles(
      tile({
        label: `Recebido dos compradores em ${data.year}`,
        value: h("span", { class: "pos" }, money(b.income)),
        foot: `${b.buyers.length} comprador(es)`,
      }),
      tile({
        label: `Pago aos fornecedores em ${data.year}`,
        value: h("span", { class: "loss" }, money(b.cost)),
        foot: `${b.suppliers.length} fornecedor(es)`,
      }),
      tile({
        label: b.result >= 0 ? "Sobrou" : "Faltou",
        value: money(b.result),
        variant: "hero",
        foot: "recebido − pago",
      }),
      tile({
        label: "Quanto volta",
        value: b.cost ? percent((b.income / b.cost) * 100) : "-",
        foot: "do que você pagou aos fornecedores, quanto os compradores devolveram",
      }),
    ),
    !b.buyers.length
      ? alert(
          `Nenhum comprador marcado ainda. Abra "Marcar compradores" abaixo e marque quem te paga; o recebido aparece aqui na hora.`,
          "warn",
        )
      : null,
    active.length
      ? panel(
          {
            title: "Mês a mês",
            aside: "verde = recebido dos compradores · vermelho = pago aos fornecedores · número = sobrou no mês",
          },
          columnsChart({
            columns: active.map((m) => ({
              label: monthShort(m.month),
              bars: [
                { segments: [{ color: "var(--ok)", value: m.income }] },
                { segments: [{ color: "var(--danger)", value: m.cost }] },
              ],
              valueLabel: `${m.result >= 0 ? "+" : "−"}${compact(Math.abs(m.result))}`,
              valueColor: m.result >= 0 ? "var(--ok)" : "var(--danger)",
              title: `${competence(m.month)}\nRecebido: ${money(m.income)}\nPago: ${money(m.cost)}\nSobrou: ${money(m.result)}`,
            })),
            format: compact,
          }),
          chips(
            chip(null, "Recebido (compradores)", { color: "var(--ok)" }),
            chip(null, "Pago (fornecedores)", { color: "var(--danger)" }),
          ),
          dataTable(
            [
              { title: "Mês", render: (m) => (m.total ? h("b", {}, "Total") : competence(m.month)) },
              { title: "Recebido", num: true, render: (m) => h("span", { class: "pos" }, money(m.income)) },
              { title: "Pago", num: true, render: (m) => money(m.cost) },
              {
                title: "Sobrou",
                num: true,
                strong: true,
                render: (m) => h("span", { class: m.result < 0 ? "loss" : "pos" }, money(m.result)),
              },
            ],
            [...active].reverse(),
            { footer: { month: "", income: b.income, cost: b.cost, result: b.result, total: true } },
          ),
        )
      : null,
    h(
      "div",
      { class: "cols" },
      panel(
        { title: `Compradores (${b.buyers.length})`, aside: `categoria "${b.income_category}"` },
        partyTable(
          b.buyers,
          (p) => button("Tirar", () => act.assign(p, "entrada", null), { small: true }),
          "Nenhum comprador marcado.",
        ),
      ),
      panel(
        { title: `Fornecedores (${b.suppliers.length})`, aside: `categoria "${b.cost_category}"` },
        partyTable(
          b.suppliers,
          (p) => button("Tirar", () => act.assign(p, "saida", null), { small: true }),
          "Nenhum fornecedor marcado.",
        ),
      ),
    ),
    pickPanel(
      "Marcar compradores",
      "quem te mandou Pix e ainda não está em nenhum negócio",
      b.buyer_candidates,
      ui,
      (p) => act.assign(p, "entrada", b.income_category),
      "É comprador",
    ),
    pickPanel(
      "Marcar fornecedores",
      "Pix que você mandou para pessoas",
      b.supplier_candidates,
      ui,
      (p) => act.assign(p, "saida", b.cost_category),
      "É fornecedor",
    ),
    fine(
      "Marcar alguém aqui muda a categoria dele na Conta corrente e vale para todos os Pix dele, passados e futuros.",
    ),
  );
}

function draw(data, ui, act) {
  return page(
    pageHead({
      eyebrow: "Entradas",
      title: data.businesses.length === 1 ? `Negócios · ${data.businesses[0].name}` : "Negócios",
      sub: `Quanto entrou dos compradores x quanto saiu para os fornecedores, pela conta corrente · ${data.year}`,
      actions: [stamp(), button("Atualizar", act.refresh)],
    }),
    alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn"))),
    data.businesses.length ? null : empty("Sem extrato da conta ainda."),
    ...data.businesses.map((b) => business(b, data, ui, act)),
  );
}
