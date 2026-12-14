/** Tela Gastos · Mês: /api/gastos/resumo. Um mês por vez, cartões e conta juntos, um grupo por barra. */

import { h } from "/assets/js/core/dom.js";
import { competence, dateBr, money } from "/assets/js/core/format.js";
import { empty, page, pageHead, panel, screen, segmented, tile, tiles } from "/assets/js/core/ui.js";

export async function mount(root, { get }) {
  const ui = { month: null, open: new Set() };
  let last = null;
  const view = screen(root, {
    load: () => get("/api/gastos/resumo"),
    draw: (data) => {
      last = data;
      return draw(data, ui, () => view.refresh(last));
    },
  });
  await view.refresh();
  return view;
}

function draw(data, ui, redraw) {
  const months = data.months;
  if (!months.length) return page(pageHead({ title: "Gastos do mês" }), panel({}, empty("Nenhum gasto lido ainda.")));
  const m = months.find((x) => x.competence === ui.month) ?? months.at(-1);
  const pick = (c) => {
    ui.month = c;
    ui.open.clear();
    redraw();
  };
  return page(
    pageHead({
      title: "Gastos do mês",
      sub: "Cartões e conta juntos, pela data da compra",
      actions: [
        months.length > 1
          ? segmented(
              months.slice(-6).map((x) => ({ value: x.competence, label: competence(x.competence) })),
              m.competence,
              pick,
            )
          : null,
      ].filter(Boolean),
    }),
    tiles(
      tile({
        label: `Gastou em ${competence(m.competence).toLowerCase()}`,
        value: money(m.total),
        variant: "hero",
        foot: m.complete
          ? change(m.total, m.previous) || "mês inteiro"
          : `lido até ${dateBr(m.read_until)}: o resto ainda não chegou`,
      }),
    ),
    panel(
      { title: "Para onde foi", aside: "clique num grupo para ver as categorias" },
      ...m.groups.map((g) => groupRow(g, m, ui, redraw)),
    ),
    h(
      "p",
      { class: "fine gap-top" },
      "Não entram parcelas (estão em Contas e assinaturas), estoque do Mercado Livre, pagamento de fatura e cofrinho.",
    ),
  );
}

function change(now, before) {
  if (before == null) return "";
  const diff = now - before;
  if (Math.abs(diff) < 1) return "igual ao mês anterior";
  return `${diff > 0 ? "+" : "−"}${money(Math.abs(diff))} que o mês anterior`;
}

/** Uma barra por grupo; aberta, mostra as categorias dela. */
function groupRow(g, m, ui, redraw) {
  const max = m.groups[0]?.total || 1;
  const open = ui.open.has(g.name);
  const toggle = () => {
    if (open) ui.open.delete(g.name);
    else ui.open.add(g.name);
    redraw();
  };
  const delta = m.complete ? change(g.total, g.previous) : "";
  const row = h(
    "div",
    {
      role: "button",
      tabIndex: 0,
      style: "cursor:pointer;padding:8px 0;border-bottom:1px solid var(--border)",
    },
    h(
      "div",
      { style: "display:flex;justify-content:space-between;gap:var(--s3);align-items:baseline" },
      h(
        "span",
        {},
        `${open ? "▾" : "▸"} ${g.name} `,
        h("span", { class: "fine" }, `${g.count} compra(s)${delta ? ` · ${delta}` : ""}`),
      ),
      h("b", { class: "num" }, money(g.total)),
    ),
    h(
      "div",
      { style: "height:6px;background:var(--border);border-radius:3px;margin-top:6px" },
      h("div", {
        style: `height:100%;width:${(g.total / max) * 100}%;background:var(--primary);border-radius:4px`,
      }),
    ),
    open
      ? h(
          "div",
          { style: "margin:8px 0 0 18px" },
          ...g.categories.map((c) =>
            h(
              "div",
              { style: "display:flex;justify-content:space-between;padding:4px 0;color:var(--text-2)" },
              h("span", {}, `${c.name} · ${c.count}x`),
              h("span", { class: "num" }, money(c.total)),
            ),
          ),
        )
      : null,
  );
  row.addEventListener("click", toggle);
  row.addEventListener("keydown", (e) => e.key === "Enter" && toggle());
  return row;
}
