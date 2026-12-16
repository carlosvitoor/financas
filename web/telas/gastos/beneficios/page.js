/** Tela Cartão de benefícios: /api/beneficios/resumo. Quanto sobra em cada categoria do cartão, mês a mês. */

import { h } from "/assets/js/core/dom.js";
import { competence, dateBr, money } from "/assets/js/core/format.js";
import { empty, page, pageHead, panel, screen, segmented, tile, tiles } from "/assets/js/core/ui.js";

export async function mount(root, { get }) {
  let month = null;
  let last = null; // dados já carregados: trocar de mês não busca de novo
  const view = screen(root, {
    load: () => get("/api/beneficios/resumo"),
    draw: (data) => {
      last = data;
      return draw(data, month ?? data.months[0]?.competence, {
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
  const current = data.months.find((m) => m.competence === month) ?? data.months[0];
  return page(
    pageHead({
      eyebrow: "Saídas",
      title: data.name,
      sub: "Quanto sobra em cada categoria, depois das contas fixas",
      actions: [
        data.months.length
          ? segmented(
              data.months.map((m) => ({ value: m.competence, label: competence(m.competence) })),
              current.competence,
              ctx.pick,
            )
          : null,
      ].filter(Boolean),
    }),
    data.configured
      ? body(data, current)
      : panel(
          { title: "Sem crédito" },
          empty("Informe o crédito por categoria em config/settings.json (beneficio.monthly)."),
        ),
  );
}

function body(data, m) {
  return page(
    tiles(
      tile({
        label: `Sobra em ${competence(m.competence).toLowerCase()}`,
        value: money(m.left),
        variant: "hero",
        foot: `de ${money(data.total)} que caíram em ${dateBr(m.credit_day)}`,
      }),
    ),
    tiles(...m.slots.map((s) => category(s, m.slots))),
    h(
      "p",
      { class: "fine gap-top" },
      "Refeição e Alimentação só trocam entre si. Home office, Mobilidade, Farmácia, Cultura e Educação trocam livremente. O Livre manda para qualquer uma, mas nenhuma manda para o Livre. O crédito cai no último dia útil do mês (se for segunda, na sexta antes) e é usado no mês seguinte.",
    ),
  );
}

/** Uma categoria: o que sobra nela, o que caiu e as contas fixas do mês. */
function category(s, slots) {
  const withMoney = new Set(slots.filter((o) => o.left > 0).map((o) => o.label));
  const bills = s.charges.map((c) => `${c.name.toLowerCase()} − ${money(c.amount)}`).join(", ");
  if (s.left < 0) {
    return tile({
      label: s.label,
      value: h("span", { class: "neg" }, `faltam ${money(-s.left)}`),
      foot: `${bills} · mova de ${s.sources.filter((o) => withMoney.has(o)).join(" ou ")}`,
    });
  }
  return tile({
    label: s.label,
    value: money(s.left),
    foot: [s.credit ? `cai ${money(s.credit)}` : "não cai crédito", bills].filter(Boolean).join(" · "),
  });
}
