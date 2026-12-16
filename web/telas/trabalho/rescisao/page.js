/** Tela Rescisão: /api/rescisao/resumo. Saindo hoje: quanto cai na conta (líquido) e quanto do FGTS dá para sacar. */

import { h } from "/assets/js/core/dom.js";
import { dateBr, money } from "/assets/js/core/format.js";
import { alert, alerts, disclosure, page, pageHead, panel, rows, screen, tile, tiles } from "/assets/js/core/ui.js";

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

export async function mount(root, { get }) {
  const view = screen(root, {
    load: () => get("/api/rescisao/resumo"),
    draw: (data) => draw(data, { refresh: () => view.refresh() }),
  });
  await view.refresh();
  return view;
}

function draw(data, _ctx) {
  return page(
    pageHead({
      eyebrow: "Trabalho",
      title: "Rescisão",
      sub: `Quanto você recebe se sair hoje, ${dateBr(data.today)}`,
      actions: [],
    }),
    alerts(...data.warnings.map((w) => alert(w, "warn"))),
    facts(data),
    h(
      "div",
      { style: "display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:var(--s4)" },
      ...data.options.map((o) => option(o)),
    ),
    howItWorks(data),
  );
}

function facts(data) {
  const months = data.service_months ? ` e ${plural(data.service_months, "mês", "meses")}` : "";
  return tiles(
    tile({
      label: "Tempo de casa",
      value: `${plural(data.service_years, "ano", "anos")}${months}`,
      foot: `desde ${dateBr(data.admission)}`,
    }),
    tile({ label: "A empresa paga até", value: dateBr(data.pay_until), foot: "10 dias depois da saída" }),
    tile({
      label: "FGTS hoje",
      value: money(data.fgts_balance),
      foot: "estimado na tela de FGTS",
    }),
  );
}

function option(o) {
  const earnings = o.lines.filter((l) => l.earning);
  const deductions = o.lines.filter((l) => l.deduction);
  const fired = o.fgts_withdraw > 0;
  return panel(
    { title: o.title },
    tiles(
      tile({
        label: "Líquido: o que cai na conta",
        value: money(o.net),
        variant: "hero",
        foot: "já com INSS e IR descontados",
      }),
      tile({
        label: "FGTS que você pode sacar",
        value: money(o.fgts_withdraw),
        foot: fired
          ? `saldo de ${money(o.fgts_total)} + multa de 40% (${money(o.fgts_fine)})`
          : `não saca: ${money(o.fgts_total)} ficam na conta do FGTS`,
      }),
    ),
    o.net_if_waived != null
      ? h(
          "p",
          { class: "fine gap-top" },
          `Se a empresa dispensar o aviso prévio, o líquido sobe para ${money(o.net_if_waived)}.`,
        )
      : null,
    h("h3", { class: "gap-top" }, `Bruto: ${money(o.gross)}`),
    rows(earnings.map((l) => [l.taxed ? l.label : `${l.label} · sem desconto`, money(l.earning)])),
    h("h3", { class: "gap-top" }, `Descontos: − ${money(o.deductions)}`),
    rows(deductions.map((l) => [l.label, `− ${money(l.deduction)}`])),
    o.notice_days
      ? h(
          "p",
          { class: "fine gap-top" },
          `O aviso de ${o.notice_days} dias conta como tempo de casa: o 13º e as férias vão até ${dateBr(o.contract_end)}.`,
        )
      : null,
  );
}

function howItWorks(data) {
  return disclosure(
    { title: "Como é calculado" },
    h(
      "ul",
      { class: "fine" },
      h("li", {}, `Saldo de salário: salário de ${money(data.salary)} ÷ 30 × dias do mês até hoje.`),
      h(
        "li",
        {},
        `Banco de horas: as horas já batidas que ainda não saíram em holerite (${money(data.bank_hours)} bruto) são pagas na rescisão, com INSS e IR.`,
      ),
      h(
        "li",
        {},
        `13º: 1/12 por mês do ano com 15 dias ou mais, sobre o salário + média de horas extras de ${money(data.thirteenth_averages)}, menos a 1ª parcela que você já recebeu. INSS e IR à parte.`,
      ),
      h(
        "li",
        {},
        `Férias: 1/12 por mês desde ${dateBr(data.vacation_period_start)} (começo do período de férias atual), sobre o salário + média de horas extras de ${money(data.vacation_averages)}, mais 1/3. Não têm INSS nem IR.`,
      ),
      h(
        "li",
        {},
        "Pedindo as contas e saindo hoje, sem cumprir o aviso, a empresa pode descontar 30 dias de salário. Não saca o FGTS nem recebe a multa.",
      ),
      h(
        "li",
        {},
        "Demitido sem justa causa: aviso prévio de 30 dias + 3 por ano completo de casa, pago sem desconto. Saca todo o FGTS e recebe 40% de multa sobre ele.",
      ),
      h(
        "li",
        {},
        `FGTS: saldo de hoje + ${money(data.fgts_pending)} de depósitos que ainda vão cair + 8% do que a rescisão paga (menos férias). Se você aderiu ao saque-aniversário, na demissão saca só a multa.`,
      ),
      h("li", {}, "Valores com o salário e as tabelas de INSS e IR de hoje. O seguro-desemprego não está na conta."),
    ),
  );
}
