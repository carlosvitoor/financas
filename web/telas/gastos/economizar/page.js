/** Tela Onde economizar: /api/economizar/resumo. Um mês por vez: quanto foi em cada lugar, lado a lado. */

import { h } from "/assets/js/core/dom.js";
import { competence, dateBr, money } from "/assets/js/core/format.js";
import { empty, page, pageHead, panel, screen, segmented, tile, tiles } from "/assets/js/core/ui.js";

export async function mount(root, { get }) {
  let month = null;
  let last = null; // dados já carregados: trocar de mês não busca de novo
  const view = screen(root, {
    load: () => get("/api/economizar/resumo"),
    draw: (data) => {
      last = data;
      const months = data.places[0]?.months ?? [];
      return draw(data, month ?? months.at(-1)?.competence, {
        refresh: () => view.refresh(),
        pick: (m) => {
          month = m;
          view.refresh(last);
        },
      });
    },
  });
  await view.refresh();
  return view;
}

function draw(data, month, ctx) {
  const months = data.places[0]?.months ?? [];
  return page(
    pageHead({
      eyebrow: "Saídas",
      title: "Onde economizar",
      sub: "Quanto foi em cada lugar no mês",
      actions: [
        months.length > 1
          ? segmented(
              months.map((m) => ({ value: m.competence, label: competence(m.competence) })),
              month,
              ctx.pick,
            )
          : null,
      ].filter(Boolean),
    }),
    data.configured && months.length
      ? body(data, month)
      : panel({ title: "Nada acompanhado" }, empty("Informe os lugares em config/settings.json (economizar).")),
  );
}

function body(data, month) {
  const k = data.places[0].months.findIndex((m) => m.competence === month);
  const rows = data.places
    .map((p) => ({ name: p.name, now: p.months[k], before: k > 0 ? p.months[k - 1] : null }))
    .sort((a, b) => b.now.total - a.now.total);
  const total = rows.reduce((s, r) => s + r.now.total, 0);
  const period = rows[0].now;
  const max = Math.max(...rows.map((r) => r.now.total), 1);
  return page(
    tiles(
      tile({
        label: `Em ${competence(month).toLowerCase()}`,
        value: money(total),
        variant: "hero",
        foot: period.partial
          ? `de ${dateBr(period.first)} a ${dateBr(period.last)} (mês ainda não lido inteiro)`
          : "mês inteiro",
      }),
    ),
    panel({ title: "Lado a lado" }, h("div", { class: "stack" }, ...rows.map((r) => bar(r, max)))),
    h(
      "p",
      { class: "fine gap-top" },
      `Cartões e conta lidos até ${dateBr(data.until)}. O que você paga com o cartão de benefícios não aparece aqui.`,
    ),
  );
}

/** Uma barra: o lugar, o valor do mês, as compras e a diferença para o mês anterior. */
function bar(r, max) {
  const { now, before } = r;
  const diff = before ? now.total - before.total : null;
  const change =
    diff == null || before.partial || now.partial
      ? ""
      : diff === 0
        ? " · igual ao mês anterior"
        : ` · ${diff > 0 ? "+" : "−"}${money(Math.abs(diff))} que o mês anterior`;
  return h(
    "div",
    {},
    h(
      "div",
      { style: "display:flex;justify-content:space-between;align-items:baseline;gap:var(--s3)" },
      h("b", {}, r.name),
      h("b", {}, money(now.total)),
    ),
    h(
      "div",
      { style: "height:12px;background:var(--border);border-radius:6px;margin:6px 0" },
      h("div", {
        style: `height:100%;width:${(now.total / max) * 100}%;background:var(--primary);border-radius:6px`,
      }),
    ),
    h(
      "div",
      { class: "fine" },
      now.count ? `${now.count} compra(s) · ${money(now.total / now.count)} cada${change}` : `nenhuma compra${change}`,
    ),
  );
}
