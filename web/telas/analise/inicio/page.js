/** Tela Início: /api/inicio/resumo. Um número que manda (quanto dá para gastar) e o mínimo em volta dele. */

import { h } from "/assets/js/core/dom.js";
import { competence, dateBr, money } from "/assets/js/core/format.js";
import { button, page, panel, screen } from "/assets/js/core/ui.js";

const WEEKDAYS = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];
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

export async function mount(root, { get, post }) {
  const view = screen(root, {
    load: () => get("/api/inicio/resumo"),
    draw: (data) =>
      draw(data, {
        saveBill: async (card, value) => {
          await post("/api/patrimonio/fatura-aberta", { card, value });
          await view.refresh();
        },
        setMonthly: async (name, value) => {
          await post("/api/fixas/valor", { name, value });
          await view.refresh();
        },
        notFixed: async (id) => {
          await post("/api/fixas/ocultar", { id, hidden: true });
          await view.refresh();
        },
      }),
  });
  await view.refresh();
  return view;
}

const day = (iso) => new Date(`${iso}T12:00:00`);
const longDate = (iso) => {
  const d = day(iso);
  const text = `${WEEKDAYS[d.getDay()]}, ${d.getDate()} de ${MONTHS[d.getMonth()]}`;
  return text[0].toUpperCase() + text.slice(1);
};
const short = (iso) => dateBr(iso).slice(0, 5);
const lower = (c) => competence(c).toLowerCase();

function draw(data, acts) {
  return page(
    h("p", { class: "fine", style: "margin:0" }, longDate(data.today)),
    data.spend ? spendHero(data.spend, acts.saveBill) : null,
    data.home ? homeCard(data.home) : null,
    data.cash.steps.length ? cashTotals(data.cash, data.spend, data.save, data.today) : null,
    data.cash.steps.length ? cashPanel(data.cash, acts) : null,
    data.pending.length
      ? panel(
          { title: "Falta fazer" },
          ...data.pending.map((p) =>
            h("p", { style: "margin:6px 0" }, h("a", { href: `#/${p.link}`, class: "plain-link" }, `${p.text} →`)),
          ),
        )
      : null,
  );
}

/** O número que manda: quanto ainda dá para gastar no dia a dia até a véspera do próximo salário. */
function spendHero(s, saveBill) {
  const used = s.budget ? Math.min(s.spent / s.budget, 1) : 0;
  const over = s.left < 0;
  return h(
    "section",
    { class: "panel", style: "padding:var(--s5,28px)" },
    h(
      "p",
      { style: "margin:0;color:var(--muted)" },
      s.upcoming
        ? `A partir de ${short(s.start)}, até ${short(s.end)}, você pode gastar`
        : `Até ${short(s.end)} você ainda pode gastar`,
    ),
    h(
      "div",
      {
        style: `font-size:3rem;font-weight:700;line-height:1.1;margin:8px 0;color:${over ? "var(--danger)" : "var(--text)"}`,
      },
      money(s.left),
    ),
    h(
      "div",
      { style: "height:10px;background:var(--border);border-radius:6px;overflow:hidden" },
      h("div", {
        style: `height:100%;width:${used * 100}%;background:${over ? "var(--danger)" : "var(--primary)"}`,
      }),
    ),
    h(
      "p",
      { class: "fine", style: "margin:8px 0 0" },
      s.upcoming
        ? `${money(s.budget)} do salário para o dia a dia${s.card ? `, tudo no ${s.card}` : ""}. Use o benefício primeiro: ele não entra nessa conta.`
        : `Gastou ${money(s.spent)} de ${money(s.budget)}${s.card ? ` no ${s.card}` : ""}${s.live_day ? ` (fatura aberta em ${short(s.live_day)})` : s.read_until ? ` (lido até ${short(s.read_until)})` : ""}.`,
    ),
    s.card ? billForm(s.card, saveBill) : null,
  );
}

/** O gasto de agora: quanto a fatura aberta mostra no app do banco. */
function billForm(card, saveBill) {
  const input = h("input", { type: "text", inputmode: "decimal", placeholder: "0,00", style: "width:120px" });
  const apply = button("Atualizar", () => {
    const v = Number(input.value.replace(/\./g, "").replace(",", "."));
    if (input.value.trim() && Number.isFinite(v) && v >= 0) saveBill(card, v);
  });
  return h(
    "div",
    { class: "form-row", style: "justify-content:flex-start;align-items:flex-end;gap:12px;margin-top:16px" },
    h(
      "label",
      { class: "field", style: "flex:0 0 auto" },
      `Fatura aberta do ${card} agora (como aparece no app)`,
      input,
    ),
    apply,
  );
}

/** Cada entrada: quanto vai para o cofrinho e quanto fica na conta (e para pagar o quê). */
/** O total do que ainda entra, do que ainda sai e do que vai para o cofrinho até o fim da lista. */
/** Quanto vai para o cofrinho em cada mês da lista. Mês inteiro = a meta do Plano; o último pode ser só um pedaço. */
function byMonth(steps, today) {
  const out = new Map();
  for (const st of steps) {
    const m = st.day.slice(0, 7);
    out.set(m, (out.get(m) || 0) + st.save - st.withdraw);
  }
  const last = steps.at(-1).day;
  return [...out]
    .filter(([, v]) => Math.abs(v) >= 0.01)
    .map(([m, v]) => {
      if (m === last.slice(0, 7)) return `${money(v)} de 01/${m.slice(5)} a ${short(last)}`;
      return m === today.slice(0, 7)
        ? `${money(v)} no resto de ${lower(m)} (a meta do mês)`
        : `${money(v)} em ${lower(m)}`;
    });
}

function cashTotals(c, spend, goal, today) {
  const sum = (f) => c.steps.reduce((t, st) => t + f(st), 0);
  const last = c.steps.at(-1).day;
  const inn = sum((st) => Math.max(st.amount, 0));
  const out = sum((st) => Math.max(-st.amount, 0));
  const saved = sum((st) => st.save) - sum((st) => st.withdraw);
  return h(
    "div",
    { style: "display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:var(--s4)" },
    panel(
      { title: `Ainda entra até ${short(last)}` },
      h("div", { class: "tile-value", style: "color:var(--ok)" }, money(inn)),
      h("p", { class: "fine", style: "margin:4px 0 0" }, "salário, 13º, banco de horas e vendas"),
    ),
    panel(
      { title: `Ainda sai até ${short(last)}` },
      h("div", { class: "tile-value" }, money(out)),
      h("p", { class: "fine", style: "margin:4px 0 0" }, "contas fixas e o que já está nas faturas"),
    ),
    panel(
      { title: `Vai para o cofrinho até ${short(last)}` },
      h("div", { class: "tile-value" }, money(saved)),
      h("p", { style: "margin:8px 0 0" }, joinPt(byMonth(c.steps, today))),
      goal?.saved
        ? h("p", { class: "fine", style: "margin:4px 0 0" }, `Já foram ${money(goal.saved)} neste mês.`)
        : null,
      h(
        "p",
        { class: "fine", style: "margin:4px 0 0" },
        spend
          ? `O dia a dia (${money(spend.budget)}) sai daqui: o que você gastar no ${spend.card || "cartão"} você tira do cofrinho no dia da fatura.`
          : "",
      ),
    ),
  );
}

function cashPanel(c, acts) {
  return panel(
    {
      title: "O que fazer com o dinheiro",
      aside: `conta ${money(c.account)}${c.savings == null ? "" : ` · cofrinho ${money(c.savings)}`}`,
    },
    h("p", { class: "fine", style: "margin:0 0 8px" }, "Toque em uma linha para ver de onde vem o valor."),
    ...c.steps.map((st) => stepRow(st, acts)),
    h(
      "p",
      { class: "fine gap-top" },
      "A conta fica perto de zero: de cada salário fica só o que as contas certas até a próxima folha pedem. Nada é guardado para gasto que ainda não aconteceu.",
    ),
  );
}

/** ["a", "b", "c"] -> "a, b e c". */
const joinPt = (xs) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs.at(-1)}`);

const MONTH_SHORT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const monthShort = (c) => `${MONTH_SHORT[Number(c.slice(5)) - 1]}/${c.slice(2, 4)}`;

/** De onde vem o valor: a regra usada, os pagamentos de verdade e, se for conta fixa, como dizer que não é. */
function why(st, acts) {
  const lines = [];
  if (st.detail) {
    lines.push(`${st.detail[0].toUpperCase()}${st.detail.slice(1)}.`);
  }
  if (st.payers.length) lines.push(`Pago para: ${st.payers.join(", ")}.`);
  if (st.fixed_id) {
    lines.push(
      st.paid.length
        ? `Pagamentos que achei nos últimos 6 meses: ${st.paid.map((p) => `${monthShort(p.competence)} ${money(p.value)}`).join(" · ")}.`
        : "Nenhum pagamento nos últimos 6 meses.",
    );
    if (st.paid.length < 2) lines.push("Só apareceu uma vez: pode não ser conta de todo mês.");
  }
  return h(
    "div",
    { style: "margin:6px 0 0 60px" },
    ...lines.map((t) => h("p", { class: "fine", style: "margin:2px 0" }, t)),
    st.fixed_id ? fixedActions(st, acts) : null,
  );
}

/** O que fazer naquele dia: mandar para o cofrinho, deixar na conta ou tirar do cofrinho. */
function todoOf(st) {
  const inflow = st.amount > 0;
  let todo = null;
  if (inflow) {
    const parts = [...st.covers];
    if (st.top_up > 0)
      parts.push(`${money(st.top_up)} para completar as contas depois da ${st.top_up_after.toLowerCase()}`);
    const what = parts.length ? ` para ${joinPt(parts)}` : "";
    todo =
      st.keep <= 0
        ? `Mande tudo para o cofrinho.`
        : st.save <= 0
          ? `Deixe tudo na conta${what}.`
          : `Mande ${money(st.save)} para o cofrinho e deixe ${money(st.keep)} na conta${what}.`;
  } else if (st.withdraw > 0) {
    todo = `Tire ${money(st.withdraw)} do cofrinho para pagar.`;
  }
  return todo;
}

/** Conta fixa errada: corrigir o valor de todo mês ou dizer que não é fixa. */
function fixedActions(st, acts) {
  const input = h("input", {
    type: "text",
    inputmode: "decimal",
    placeholder: money(Math.abs(st.amount)).replace("R$", "").trim(),
    style: "width:110px",
  });
  const save = button(
    "Salvar valor",
    () => {
      const v = Number(input.value.replace(/\./g, "").replace(",", "."));
      if (input.value.trim() && Number.isFinite(v) && v > 0) acts.setMonthly(st.label, v);
    },
    { small: true },
  );
  return h(
    "div",
    { class: "form-row", style: "justify-content:flex-start;align-items:flex-end;gap:8px;margin-top:8px" },
    h("label", { class: "field", style: "flex:0 0 auto" }, "Valor de todo mês (R$)", input),
    save,
    button("Não é conta fixa", () => acts.notFixed(st.fixed_id), { small: true }),
  );
}

function stepRow(st, acts) {
  const inflow = st.amount > 0;
  const todo = todoOf(st);
  return h(
    "details",
    { style: "padding:10px 0;border-bottom:1px solid var(--border)" },
    h(
      "summary",
      { style: "display:block;cursor:pointer;list-style:none" },
      h(
        "div",
        { style: "display:flex;gap:var(--s3);align-items:baseline" },
        h("span", { style: "min-width:48px;color:var(--muted)" }, short(st.day)),
        h("span", { style: "flex:1" }, st.label),
        h(
          "b",
          { class: "num", style: `color:${inflow ? "var(--ok)" : "var(--text)"}` },
          `${inflow ? "+" : "−"}${money(Math.abs(st.amount))}`,
        ),
      ),
      todo ? h("p", { style: "margin:4px 0 0 60px;font-weight:600" }, todo) : null,
    ),
    why(st, acts),
  );
}

function homeCard(g) {
  return panel(
    { title: "Para o imóvel" },
    h("div", { class: "tile-value" }, g.now == null ? "-" : money(g.now)),
    h(
      "p",
      { style: "margin:8px 0 0" },
      g.target == null ? "" : `Seguindo o plano: ${money(g.target)} em ${lower(g.target_month)}.`,
    ),
    h(
      "p",
      { class: "fine", style: "margin:4px 0 0" },
      g.savings == null ? "Cofrinho + FGTS, hoje." : `Hoje: cofrinho ${money(g.savings)} + FGTS ${money(g.fgts ?? 0)}.`,
    ),
  );
}
