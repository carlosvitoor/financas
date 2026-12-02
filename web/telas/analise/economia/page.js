/**
 * Visão geral · Onde economizar: fazer o mês caber no salário, sem mudar de casa.
 * Tudo por mês. Necessidades (aluguel, condomínio, luz, terapia...) ficam; o que sobra do salário vira
 * um teto por categoria para o resto. Gastos = média dos últimos 3 meses (fixas pelo valor do mês).
 */
import { h } from "/assets/js/core/dom.js";
import { money, percent } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  dataTable,
  disclosure,
  fine,
  page,
  pageHead,
  panel,
  pill,
  progress,
  rows,
  screen,
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/economia";
const KIND_COLOR = {
  necessidades: "var(--primary)",
  desejos: "var(--warn)",
  "não identificado": "var(--cat-outros)",
  sobra: "var(--ok)",
};

export async function mount(root, { get, post }) {
  const ui = { messages: [] };
  const view = screen(root, { load: () => get(`${API}/resumo`), draw: (data) => draw(data, ui, act), auto: false });
  const act = {
    refresh: () => view.refresh(),
    async config(body) {
      try {
        await post(`${API}/config`, body);
        ui.messages = [];
      } catch (error) {
        ui.messages = [alert(error.message, "error")];
      }
      await view.refresh();
    },
  };
  await view.refresh();
  return view;
}

const perMonth = (v) => `${money(v)}/mês`;
const sum = (list, f) => list.reduce((s, x) => s + f(x), 0);

function numberInput(value, onSave, { suffix = "", step = "1", width = "90px" } = {}) {
  const input = h("input", { class: "cell-input", type: "number", step, value, style: `width:${width}` });
  const save = () => input.value !== "" && Number(input.value) !== Number(value) && onSave(Number(input.value));
  input.addEventListener("change", save);
  input.addEventListener("keydown", (e) => e.key === "Enter" && save());
  return h("span", { style: "display:inline-flex;gap:4px;align-items:center" }, input, suffix);
}

// ---- 1. o mês x o salário -------------------------------------------------------------------

function monthVsSalary(d) {
  const salary = d.income_total;
  const needs = d.categories.filter((c) => c.kind === "necessidade");
  const wants = d.categories.filter((c) => c.kind === "desejo");
  const unknown = d.categories.filter((c) => c.kind === "não identificado");
  const over = d.spending - salary;
  return panel(
    { title: "Seu mês x seu salário", aside: `gastos: média de ${d.spend_period} (contas fixas pelo valor do mês)` },
    tiles(
      tile({
        label: "Salário de um mês normal",
        value: money(salary),
        variant: "hero",
        foot: d.income[0]?.detail ?? "",
      }),
      tile({
        label: "Você gasta por mês",
        value: h("span", { class: over > 0 ? "loss" : "" }, money(d.spending)),
        foot: `${percent((d.spending / salary) * 100)} do salário`,
      }),
      tile({
        label: over > 0 ? "Passa do salário em" : "Sobra do salário",
        value: h("span", { class: over > 0 ? "loss" : "pos" }, money(Math.abs(over))),
        foot: over > 0 ? "por mês, coberto por renda que não é certa" : "por mês",
      }),
    ),
    rows([
      ["Necessidades (moradia, terapia e saúde, transporte público, pets)", money(sum(needs, (c) => c.monthly))],
      [
        "Desejos (bares, Uber/99, mercado e conveniência, farmácia, lazer, compras, educação, assinaturas, IOF...)",
        money(sum(wants, (c) => c.monthly)),
      ],
      ["Não identificado (sem categoria e Pix para pessoas)", money(sum(unknown, (c) => c.monthly))],
      [h("b", {}, "Total"), h("b", {}, money(d.spending))],
    ]),
  );
}

// ---- 2. o orçamento para caber ------------------------------------------------------------

function budgetPanel(d, act) {
  const salary = d.income_total;
  const limit = salary * (1 - d.goal_pct / 100);
  const needs = d.categories.filter((c) => c.kind === "necessidade");
  const needsTotal = sum(needs, (c) => c.monthly);
  const available = Math.max(limit - needsTotal, 0);
  const cutTotal = sum(d.cuts, (c) => c.saving);
  const fits = cutTotal <= 0.01;
  return panel(
    {
      title: "Orçamento para caber no salário",
      aside: h(
        "span",
        {},
        "guardar ",
        numberInput(d.goal_pct, (v) => act.config({ goal_pct: v }), { suffix: "% do salário", width: "60px" }),
      ),
    },
    tiles(
      tile({
        label: d.goal_pct ? `Gastar até (salário − ${d.goal_pct}%)` : "Gastar até (o salário)",
        value: money(limit),
        variant: "hero",
        foot: d.goal_pct ? `guardando ${perMonth(salary - limit)}` : "primeiro caber; depois, guardar",
      }),
      tile({
        label: "Necessidades (ficam como estão)",
        value: money(needsTotal),
        foot: `${percent((needsTotal / salary) * 100)} do salário`,
      }),
      tile({ label: "Sobra para o resto", value: money(available), foot: "teto somado de desejos e não identificado" }),
      tile({
        label: fits ? "Já cabe" : "Corte necessário",
        value: h("span", { class: fits ? "pos" : "loss" }, money(cutTotal)),
        foot: fits ? "" : `${percent((cutTotal / (cutTotal + available || 1)) * 100)} do que vai para o resto hoje`,
      }),
    ),
    needsTotal > limit
      ? alert(
          `Só as necessidades (${money(needsTotal)}) já passam do limite de ${money(limit)}. Sem mudar de casa, o caminho é rever as necessidades menores (terapia, academia) ou reduzir a meta de guardar.`,
          "warn",
        )
      : null,
    dataTable(
      [
        {
          title: "Categoria",
          render: (c) =>
            c.footer
              ? h("b", {}, "Total")
              : [
                  h("b", {}, c.category),
                  " ",
                  c.trend != null && c.trend >= 25
                    ? pill(`subiu ${Math.round(c.trend)}% nos últimos 3 meses`, "warn")
                    : null,
                  h("div", { class: "fine" }, `${c.group} · ${c.places.map((p) => p.name).join(", ")}`),
                  h("div", { class: "fine" }, c.action),
                ],
        },
        { title: "Hoje", num: true, render: (c) => perMonth(c.monthly) },
        { title: "Teto", num: true, strong: true, render: (c) => perMonth(c.target) },
        {
          title: "Cortar",
          num: true,
          render: (c) => (c.saving > 0.01 ? h("span", { class: "loss" }, money(c.saving)) : pill("ok", "ok")),
        },
      ],
      d.cuts,
      {
        emptyText: "Nada além das necessidades.",
        footer: {
          footer: true,
          monthly: sum(d.cuts, (c) => c.monthly),
          target: sum(d.cuts, (c) => c.target),
          saving: cutTotal,
        },
      },
    ),
    disclosure(
      { title: `Necessidades (${money(needsTotal)}/mês)`, aside: "ficam como estão" },
      dataTable(
        [
          { title: "Categoria", render: (c) => [h("b", {}, c.category), h("div", { class: "fine" }, c.group)] },
          { title: "Por mês", num: true, strong: true, render: (c) => money(c.monthly) },
          { title: "Do salário", num: true, render: (c) => percent((c.monthly / salary) * 100), muted: () => true },
        ],
        needs,
      ),
    ),
    fine(
      "Como o teto é feito: cada categoria mantém uma parte do que gasta hoje (corta mais o que é mais fácil cortar: apostas, eletrônicos, delivery, Uber; menos o que dói mais: assinaturas, fumo) e, se ainda não couber, todos os tetos encolhem na mesma proporção até a soma caber no salário.",
    ),
  );
}

// ---- 3. 50/30/20 -----------------------------------------------------------------------------

function rulePanel(d) {
  const shown = d.rule.filter((r) => r.kind !== "sobra");
  return disclosure(
    { title: "Referência 50/30/20", aside: "até 50% necessidades, até 30% desejos, 20% guardado" },
    dataTable(
      [
        {
          title: "",
          render: (r) => [
            h("i", { class: "dot", style: `--c:${KIND_COLOR[r.kind]}` }),
            " ",
            r.kind[0].toUpperCase() + r.kind.slice(1),
          ],
        },
        { title: "Por mês", num: true, strong: true, render: (r) => money(r.monthly) },
        { title: "Do salário", num: true, render: (r) => percent(r.share) },
        { title: "Referência", num: true, render: (r) => (r.ideal == null ? "-" : `≤ ${r.ideal}%`), muted: () => true },
      ],
      shown,
    ),
    fine(
      "Com aluguel + condomínio + luz em mais de 30% do salário, guardar 20% fica difícil. Por isso a meta aqui começa em caber no salário.",
    ),
  );
}

// ---- 4. você já parou e reserva -----------------------------------------------------------------

function stoppedPanel(d) {
  return disclosure(
    { title: `Você já parou (${d.ended.length})`, aside: "não aparecem há mais de 45 dias; não entram no orçamento" },
    dataTable(
      [
        { title: "Gasto", render: (e) => [h("b", {}, e.label), h("div", { class: "fine" }, e.detail)] },
        { title: "Média no ano", num: true, render: (e) => perMonth(e.monthly), muted: () => true },
      ],
      d.ended,
    ),
  );
}

function reservePanel(d, act) {
  const r = d.reserve;
  const monthly = (d.income_total * d.goal_pct) / 100;
  return disclosure(
    { title: "Reserva de emergência", aside: `alvo: ${money(r.target)} (${r.months} meses de necessidades)` },
    tiles(
      tile({
        label: "Alvo",
        value: money(r.target),
        foot: h(
          "span",
          {},
          numberInput(r.months, (v) => act.config({ reserve_months: v }), { suffix: "meses", width: "55px" }),
        ),
      }),
      tile({
        label: "Já tenho guardado",
        value: numberInput(r.now, (v) => act.config({ reserve_now: v }), { step: "0.01", width: "120px" }),
        extra: progress([{ value: r.now, color: "var(--ok)" }], r.target || 1),
        foot: `${percent(r.target ? (r.now / r.target) * 100 : 0)} do alvo`,
      }),
      tile({
        label: "Pronta em",
        value: monthly > 0 && r.missing > 0 ? `${Math.ceil(r.missing / monthly)} meses` : r.missing ? "-" : "pronta",
        foot: monthly > 0 ? `guardando ${perMonth(monthly)}` : "defina quanto guardar no orçamento, depois de caber",
      }),
    ),
    r.saved_in_period > 0 && r.now === 0
      ? fine(
          `Pelo extrato, de ${d.period} foram ${money(r.saved_in_period)} líquidos para os cofrinhos. Se ainda estão lá, informe o saldo em "Já tenho guardado".`,
        )
      : null,
  );
}

function draw(d, ui, act) {
  return page(
    pageHead({
      eyebrow: "Visão geral",
      title: "Onde economizar",
      sub: "Meta: o mês caber no salário, sem mudar de casa · tudo por mês",
      actions: [stamp(), button("Atualizar", act.refresh)],
    }),
    alerts(...ui.messages, ...d.problems.map((p) => alert(p, "warn"))),
    monthVsSalary(d),
    budgetPanel(d, act),
    rulePanel(d),
    d.ended.length ? stoppedPanel(d) : null,
    reservePanel(d, act),
  );
}
