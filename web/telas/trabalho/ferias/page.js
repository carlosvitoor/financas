/** Tela Férias: /api/ferias/resumo. Quando dá para tirar e quanto cai na conta (líquido) em cada opção. */

import { h } from "/assets/js/core/dom.js";
import { competence, dateBr, money } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  disclosure,
  field,
  page,
  pageHead,
  panel,
  rows,
  screen,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const WEEKDAYS = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];
const weekday = (iso) => WEEKDAYS[new Date(`${iso}T12:00:00`).getDay()];
const daysBetween = (from, to) => Math.round((new Date(`${to}T12:00:00`) - new Date(`${from}T12:00:00`)) / 86_400_000);

export async function mount(root, { get }) {
  let start = null;
  const load = () => get(`/api/ferias/resumo${start ? `?inicio=${start}` : ""}`);
  const view = screen(root, {
    load,
    draw: (data) =>
      draw(data, {
        refresh: () => view.refresh(),
        choose: async (day) => {
          start = day;
          view.refresh(await load());
        },
      }),
    auto: false, // a tela tem campo de data
  });
  await view.refresh();
  return view;
}

function draw(data, ctx) {
  return page(
    pageHead({
      eyebrow: "Trabalho",
      title: "Férias",
      sub: "Quando você pode tirar e quanto cai na conta",
      actions: [],
    }),
    alerts(...data.warnings.map((w) => alert(w, "warn"))),
    when(data),
    h(
      "div",
      { style: "display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:var(--s4)" },
      ...data.scenarios.map((s) => option(data, s)),
    ),
    startPicker(data, ctx),
    howItWorks(data),
  );
}

function when(data) {
  const wait = daysBetween(data.today, data.earliest);
  const full = data.scenarios.find((s) => s.days_off === 30);
  return tiles(
    tile({
      label: "Pode tirar a partir de",
      value: dateBr(data.earliest),
      variant: "hero",
      foot: wait > 0 ? `daqui a ${wait} dias` : "já pode tirar",
    }),
    tile({
      label: "Para vender 10 dias, peça até",
      value: dateBr(data.sell_request_until),
      foot: "depois disso a empresa pode recusar",
    }),
    tile({
      label: "Prazo para tirar",
      value: dateBr(full.latest_start),
      foot: `último dia para começar 30 dias (terminam até ${dateBr(data.deadline)})`,
    }),
  );
}

function option(_data, s) {
  const earnings = s.lines.filter((l) => l.earning);
  const deductions = s.lines.filter((l) => l.deduction);
  return panel(
    { title: s.sold_days ? `Vendendo ${s.sold_days} dias (descansa ${s.days_off})` : `Tirando os ${s.days_off} dias` },
    tile({
      label: "Líquido: o que cai na conta",
      value: money(s.net),
      variant: "hero",
      foot: `em ${dateBr(s.pay_day)}, antes de começar`,
    }),
    h("h3", { class: "gap-top" }, `Bruto: ${money(s.gross)}`),
    rows(earnings.map((l) => [l.label, money(l.earning)])),
    h("h3", { class: "gap-top" }, `Descontos: − ${money(s.deductions)}`),
    rows(deductions.map((l) => [l.label, `− ${money(l.deduction)}`])),
    h(
      "p",
      { class: "fine gap-top" },
      `Descanso de ${dateBr(s.leave_start)} a ${dateBr(s.leave_end)}, volta ${weekday(s.return_day)} ${dateBr(s.return_day)}.`,
      s.sold_days
        ? ` Os ${s.sold_days} dias vendidos você trabalha e recebe o salário deles normalmente. O abono não tem desconto.`
        : "",
    ),
  );
}

function startPicker(data, ctx) {
  const allowed = new Set(data.allowed_starts);
  const input = h("input", {
    type: "date",
    value: data.start,
    min: data.allowed_starts[0] ?? data.earliest,
    max: data.allowed_starts.at(-1) ?? data.deadline,
  });
  const status = h("span", { class: "field-hint" });
  const check = () => {
    status.textContent = !input.value
      ? ""
      : allowed.has(input.value)
        ? `${weekday(input.value)}: pode começar`
        : `${weekday(input.value)}: não pode começar`;
  };
  check();
  input.addEventListener("input", check);
  input.addEventListener("change", () => input.value && ctx.choose(input.value));
  return panel(
    { title: "Mudar o dia de início", aside: "muda as datas, não o valor" },
    h("div", { style: "max-width:260px" }, field("Início das férias", input), status),
    h("p", { class: "fine gap-top" }, "Não pode começar na quinta, na sexta nem nos 2 dias antes de um feriado."),
  );
}

function howItWorks(data) {
  const l = data.last;
  return disclosure(
    { title: "Como é calculado" },
    h(
      "div",
      {},
      h(
        "ul",
        { class: "fine" },
        h(
          "li",
          {},
          "É o mesmo cálculo do seu último recibo de férias. Refazendo aquele recibo, a diferença foi de centavos.",
        ),
        h("li", {}, `Férias: salário de ${money(data.salary)} ÷ 30 × dias de descanso, mais 1/3.`),
        h(
          "li",
          {},
          `Médias de horas extras: ${money(data.averages)} por mês, a média das horas extras de ${dateBr(data.accrual_start)} a ${dateBr(data.accrual_end)}. Se você fizer mais horas até lá, esse valor sobe.`,
        ),
        h("li", {}, "Abono (dias vendidos): (salário + média) ÷ 30 × 10, mais 1/3. Não tem INSS nem IR."),
        h("li", {}, "INSS e IR só sobre férias + médias + 1/3. Valores com salário e tabela de IR de hoje."),
      ),
      h("h3", { class: "gap-top" }, "Horas extras que entram na média"),
      rows([
        ...data.average_items.map((i) => [
          `${competence(i.competence)}${i.projected ? " (já no banco de horas, ainda não pago)" : ""}`,
          money(i.value),
        ]),
        ["Soma ÷ 12 meses", money(data.averages)],
      ]),
      l
        ? h(
            "p",
            { class: "fine gap-top" },
            `Últimas férias: ${dateBr(l.leave_start)} a ${dateBr(l.leave_end)}, ${l.days_off} dias${l.sold_days ? ` + ${l.sold_days} vendidos` : ""}. Caiu ${money(l.net)} líquido em ${dateBr(l.paid_on)}.`,
          )
        : null,
    ),
  );
}
