/**
 * Patrimônio · Visão: conta, cofrinho e FGTS, e a projeção pelo calendário do salário: cada período vai do
 * adiantamento (dia 15) até a véspera do próximo; adiantamento + folha pagam as contas que vencem nele.
 * Só entra o que é certo. O que não fecha sai do cofrinho; o que sobra é o teto do dia a dia.
 */
import { h } from "/assets/js/core/dom.js";
import { dateBr, dayMonth, money } from "/assets/js/core/format.js";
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
  screen,
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/patrimonio";

export async function mount(root, { get, post }) {
  const ui = { messages: [] };
  const view = screen(root, { load: () => get(`${API}/resumo`), draw: (data) => draw(data, ui, act), auto: false });
  const say = async (call) => {
    try {
      const r = await call();
      ui.messages = [alert(r.message, "ok")];
    } catch (error) {
      ui.messages = [alert(error.message, "error")];
    }
    await view.refresh();
  };
  const act = {
    refresh: () => view.refresh(),
    savings: (value) => say(() => post(`${API}/cofrinho`, { value })),
    openBill: (card, value) => say(() => post(`${API}/fatura-aberta`, { card, value })),
  };
  await view.refresh();
  return view;
}

function numberInput(value, placeholder, onSave) {
  const input = h("input", {
    class: "cell-input",
    type: "number",
    step: "0.01",
    value: value ?? "",
    style: "width:120px",
    placeholder,
  });
  const save = button("Salvar", () => onSave(input.value === "" ? null : Number(input.value)), { small: true });
  input.addEventListener("keydown", (e) => e.key === "Enter" && save.click());
  return h("span", { style: "display:inline-flex;gap:6px;align-items:center" }, input, save);
}

const period = (c) => `${dayMonth(c.start)} a ${dayMonth(c.end)}`;

function cyclesTable(d) {
  return dataTable(
    [
      {
        title: "Período",
        render: (c) => [h("b", {}, period(c)), c.current ? h("div", { class: "fine" }, "agora") : null],
      },
      {
        title: "Entra",
        num: true,
        render: (c) => [
          h("span", { class: "pos" }, money(c.income + c.opening)),
          h(
            "div",
            { class: "fine" },
            c.opening
              ? `saldo ${money(c.opening)} + salário ${money(c.income)}`
              : c.salary.map((s) => s.label).join(" + "),
          ),
        ],
      },
      { title: "Faturas", num: true, render: (c) => money(c.cards) },
      { title: "Contas fixas", num: true, render: (c) => money(c.fixed) },
      {
        title: "Tirar do cofrinho",
        num: true,
        strong: true,
        render: (c) => (c.withdraw ? h("span", { class: "loss" }, money(c.withdraw)) : "-"),
      },
      {
        title: "Teto p/ dia a dia",
        num: true,
        strong: true,
        render: (c) => [
          money(c.room),
          c.room ? h("div", { class: "fine" }, `${money(c.room / c.days)} por dia`) : null,
        ],
      },
      {
        title: "Extra (vai pro cofrinho)",
        num: true,
        render: (c) => (c.extras_total ? h("span", { class: "pos" }, money(c.extras_total)) : "-"),
      },
      { title: "Cofrinho no fim", num: true, render: (c) => money(c.savings_end) },
    ],
    d.cycles,
  );
}

function withdrawRows(d) {
  const byDay = new Map();
  for (const c of d.cycles) {
    for (const w of c.withdrawals) {
      if (!byDay.has(w.day)) byDay.set(w.day, { day: w.day, total: 0, bills: [] });
      const b = byDay.get(w.day);
      b.total += w.amount;
      b.bills.push(w.detail.replace("para pagar ", ""));
    }
  }
  return [...byDay.values()];
}

function cyclePanel(c) {
  const rows = [...c.salary, ...c.extras, ...c.withdrawals, ...c.bill_list].sort((a, b) =>
    a.day < b.day ? -1 : a.day > b.day ? 1 : (b.amount > 0) - (a.amount > 0),
  );
  const notes = [];
  if (c.current && c.opening) notes.push(`Começa com o saldo de hoje (${money(c.opening)}).`);
  if (c.keep > 0)
    notes.push(`Segure ${money(c.keep)} do adiantamento: as contas que vencem depois da folha passam dela.`);
  if (c.withdraw > 0)
    notes.push(
      `O que entra não cobre as contas do período: ${money(c.withdraw)} saem do cofrinho. O dia a dia até ${dateBr(c.end)} também vai precisar sair dele.`,
    );
  if (c.extras_total > 0)
    notes.push(
      `${c.extras.map((e) => e.label).join(", ")} (${money(c.extras_total)}) não entra no teto: devolva ao cofrinho.`,
    );
  return panel(
    { title: `${period(c)}${c.current ? " · agora" : ""}`, aside: `${c.days} dias` },
    tiles(
      tile({
        label: c.opening ? "Saldo + salário" : "Adiantamento + folha",
        value: h("span", { class: "pos" }, money(c.income + c.opening)),
        foot: c.salary.map((s) => `${dayMonth(s.day)} ${money(s.amount)}`).join(" · "),
      }),
      tile({
        label: "Contas certas",
        value: h("span", { class: "loss" }, money(c.bills)),
        foot: `faturas ${money(c.cards)} · fixas ${money(c.fixed)}`,
      }),
      tile({
        label: "Tirar do cofrinho",
        value: money(c.withdraw),
        foot: c.withdraw ? "antes dos vencimentos" : "não precisa",
      }),
      tile({
        label: "Teto p/ dia a dia",
        value: money(c.room),
        variant: "hero",
        foot: c.room ? `${money(c.room / c.days)} por dia` : "nada sobra",
      }),
    ),
    notes.length ? fine(notes.join(" ")) : null,
    disclosure(
      { title: `Dia a dia (${rows.length})`, aside: "na ordem das datas" },
      dataTable(
        [
          { title: "Dia", render: (e) => dayMonth(e.day) },
          {
            title: "O quê",
            render: (e) => [
              h("b", {}, e.label),
              " ",
              e.kind === "cofrinho"
                ? pill("cofrinho", "warn")
                : e.kind === "salário"
                  ? pill(c.extras.includes(e) ? "extra" : "entra", "ok")
                  : null,
              e.detail ? h("div", { class: "fine" }, e.detail) : null,
            ],
          },
          {
            title: "Valor",
            num: true,
            strong: true,
            render: (e) => h("span", { class: e.amount >= 0 ? "pos" : "loss" }, money(e.amount)),
          },
        ],
        rows,
      ),
    ),
  );
}

function draw(d, ui, act) {
  const withdraws = withdrawRows(d);
  return page(
    pageHead({
      eyebrow: "Patrimônio",
      title: "Visão do patrimônio",
      sub: "O que você tem e o caixa pelo calendário do salário, só com o que é certo",
      actions: [stamp(), button("Atualizar", act.refresh)],
    }),
    alerts(...ui.messages, ...d.problems.map((p) => alert(p, "warn"))),
    tiles(
      tile({
        label: "Disponível (conta + cofrinho)",
        value: money(d.liquid ?? 0),
        variant: "hero",
        foot: "dá para usar quando precisar",
      }),
      tile({
        label: `Conta corrente em ${d.account_day ? dateBr(d.account_day) : "-"}`,
        value: d.account != null ? money(d.account) : "-",
        foot: "último extrato",
      }),
      tile({
        label: "Cofrinho Itaú",
        value: d.savings != null ? money(d.savings) : "-",
        foot: h(
          "span",
          {},
          numberInput(d.savings_informed, "saldo de hoje", (v) => v != null && act.savings(v)),
          d.savings_informed_day
            ? h("span", { class: "fine" }, ` informado em ${dateBr(d.savings_informed_day)}`)
            : null,
        ),
      }),
      tile({
        label: "FGTS (estimado)",
        value: d.fgts != null ? money(d.fgts) : "-",
        foot: "não dá para sacar quando quiser",
      }),
    ),
    d.savings_moves.length
      ? fine(
          `Depois do saldo informado, o extrato mostrou: ${d.savings_moves.map((f) => `${dateBr(f.day)} ${f.label} ${money(Math.abs(f.amount))}`).join(" · ")}.`,
        )
      : null,
    !d.savings ? alert("Informe o saldo do cofrinho para saber quanto tirar dele.", "warn") : null,
    panel(
      {
        title: "Pelo calendário do salário",
        aside: "cada período vai do adiantamento (dia 15) até a véspera do próximo",
      },
      cyclesTable(d),
      fine(
        `O adiantamento e a folha de um período pagam as faturas e contas fixas que vencem até o próximo dia 15. Teto p/ dia a dia = o que entra - essas contas: é quanto dá para gastar no débito/Pix e em compras novas sem mexer no cofrinho (compra no cartão cai na fatura do período seguinte). 13º, férias e outros extras não entram no teto. Salário de um mês normal: ${money(d.normal_salary)}.`,
      ),
    ),
    panel(
      { title: "Quanto tirar do cofrinho e quando", aside: "para pagar o que vence antes de o dinheiro entrar" },
      withdraws.length
        ? dataTable(
            [
              { title: "Quando", render: (b) => h("b", {}, b.footer ? "Total" : `até ${dateBr(b.day)}`) },
              { title: "Para pagar", render: (b) => b.bills.join(", ") },
              { title: "Tirar", num: true, strong: true, render: (b) => h("span", { class: "loss" }, money(b.total)) },
            ],
            withdraws,
            { footer: { day: "", bills: [], total: d.withdraw_total, footer: true } },
          )
        : alert("O saldo e os salários cobrem todas as contas certas. Não precisa tirar do cofrinho.", "ok"),
    ),
    d.open_bills.length
      ? panel(
          { title: "Faturas que ainda não fecharam", aside: "informe quanto já está nelas e a projeção fica exata" },
          dataTable(
            [
              { title: "Cartão", render: (b) => h("b", {}, b.bank) },
              { title: "Fecha", render: (b) => (b.closing ? `por volta de ${dateBr(b.closing)}` : "-") },
              { title: "Vence", render: (b) => dateBr(b.due) },
              { title: "Já certo", num: true, render: (b) => money(b.certain), muted: () => true },
              {
                title: "Já está na fatura (app do banco)",
                render: (b) => [
                  numberInput(b.informed, "valor no app", (v) => act.openBill(b.card, v)),
                  b.informed_day ? h("div", { class: "fine" }, `informado em ${dateBr(b.informed_day)}`) : null,
                ],
              },
              {
                title: "Usado na projeção",
                num: true,
                strong: true,
                render: (b) => money(Math.max(b.certain, b.informed ?? 0)),
              },
            ],
            d.open_bills,
          ),
          fine(
            "Já certo = parcelas que caem nessa fatura + cobranças fixas (assinaturas, academia...). Veja o valor da fatura atual no app do banco e digite aqui: o que você comprar até o fechamento vai somando. Quando a fatura fechar e você colocar o PDF, vale o valor dela.",
          ),
        )
      : null,
    ...d.cycles.map(cyclePanel),
  );
}
