/**
 * Patrimônio · Visão: conta, cofrinho e FGTS, e a projeção pelo calendário do salário: cada período vai do
 * adiantamento (dia 15) até a véspera do próximo; adiantamento + folha pagam as contas que vencem nele.
 * Só entra o que é certo. O que não fecha sai do cofrinho; o que sobra é o teto do dia a dia.
 */
import { h } from "/assets/js/core/dom.js";
import { dateBr, dayMonth, money } from "/assets/js/core/format.js";
import { alert, alerts, button, fine, list, page, pageHead, panel, screen, tile, tiles } from "/assets/js/core/ui.js";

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
    class: "input--md",
    type: "number",
    step: "0.01",
    value: value ?? "",
    placeholder,
  });
  const save = button("Salvar", () => onSave(input.value === "" ? null : Number(input.value)), { small: true });
  input.addEventListener("keydown", (e) => e.key === "Enter" && save.click());
  return h("span", { class: "inline" }, input, save);
}

const _period = (c) => `${dayMonth(c.start)} a ${dayMonth(c.end)}`;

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

function draw(d, ui, act) {
  const withdraws = withdrawRows(d);
  return page(
    pageHead({
      title: "Cofrinho e caixa",
      sub: "O que você tem hoje e quando o cofrinho precisa cobrir uma conta",
      actions: [],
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
      { title: "Quanto tirar do cofrinho e quando", aside: "para pagar o que vence antes de o dinheiro entrar" },
      withdraws.length
        ? list(
            withdraws.map((b) => ({
              title: `Até ${dateBr(b.day)}`,
              sub: `para pagar ${b.bills.join(", ")}`,
              value: h("span", { class: "loss" }, money(b.total)),
            })),
          )
        : alert("O saldo e os salários cobrem todas as contas certas. Não precisa tirar do cofrinho.", "ok"),
    ),
    d.open_bills.length
      ? panel(
          { title: "Faturas que ainda não fecharam", aside: "informe quanto já está nelas e a projeção fica exata" },
          list(
            d.open_bills.map((b) => ({
              title: `${b.bank} · vence ${dateBr(b.due)}`,
              sub: `fecha por volta de ${b.closing ? dateBr(b.closing) : "-"} · já certo ${money(b.certain)}${b.informed_day ? ` · você informou em ${dateBr(b.informed_day)}` : ""}`,
              actions: [numberInput(b.informed, "valor no app", (v) => act.openBill(b.card, v))],
              value: money(Math.max(b.certain, b.informed ?? 0)),
            })),
          ),
          fine("Digite o valor que o app do banco mostra hoje; quando a fatura fechar, vale o PDF."),
        )
      : null,
  );
}
