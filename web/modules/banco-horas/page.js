/** Tela Banco de horas: /api/banco-horas, no padrão do design system. */

import { columnsChart } from "/assets/js/core/charts.js";
import { h } from "/assets/js/core/dom.js";
import { competence, dateBr, dayMonth, hm, money } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  chip,
  chips,
  dataTable,
  disclosure,
  fine,
  page,
  pageHead,
  panel,
  pill,
  projectedPill,
  rows,
  screen,
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const LIMIT_HOURS = 50;
const COLORS = { applied: "var(--primary)", excess: "var(--cat-banco_horas)" };

export async function mount(root, { get, send }) {
  const picker = h("input", { type: "file", accept: ".xlsx", multiple: true, hidden: true });
  root.append(picker);
  let uploadAlerts = [];
  let uploading = false;

  const view = screen(root, {
    load: () => get("/api/banco-horas/resumo"),
    draw: (data) =>
      draw(data, { get, refresh: () => view.refresh(), pick: () => picker.click(), uploading, uploadAlerts }),
  });

  async function upload(files) {
    const list = [...files].filter((f) => f.name.toLowerCase().endsWith(".xlsx"));
    uploadAlerts = list.length ? [] : [alert("Envie arquivos .xlsx (Espelho de Ponto ou PES).", "error")];
    uploading = list.length > 0;
    for (const file of list) {
      try {
        const r = await send("/api/banco-horas/ponto", file);
        uploadAlerts.push(
          r.duplicate
            ? alert(`${file.name}: idêntico a ${r.name}, que já estava na pasta. Nada mudou.`, "info")
            : alert(
                `${file.name} salvo como ${r.name} (${dateBr(r.first_day)} a ${dateBr(r.last_day)}, ${r.days} dias).`,
                "ok",
              ),
        );
      } catch (error) {
        uploadAlerts.push(alert(`${file.name}: ${error.message}`, "error"));
      }
    }
    uploading = false;
    picker.value = "";
    await view.refresh();
  }

  picker.addEventListener("change", () => upload(picker.files));
  await view.refresh();

  return {
    dispose: () => view.dispose(),
    drop: { label: "espelho de ponto (.xlsx)", files: upload }, // arrastar e soltar: tratado pela casca (shell.js)
  };
}

function draw(data, ctx) {
  const uploadButton = button(ctx.uploading ? "Enviando..." : "Adicionar espelho de ponto", ctx.pick, {
    variant: "primary",
  });
  uploadButton.disabled = ctx.uploading;
  return page(
    pageHead({
      eyebrow: "Entradas",
      title: "Banco de horas",
      sub: `Ciclo de ${dateBr(data.cycle_start)} a ${dateBr(data.cycle_end)} · ponto lido até ${dateBr(data.as_of)} · arraste o .xlsx do ponto para esta tela`,
      actions: [stamp(), button("Atualizar", ctx.refresh), uploadButton],
    }),
    alerts(
      ...ctx.uploadAlerts,
      ...data.warnings.map((w) => alert(w, "warn")),
      alert(
        `Todos os valores já incluem o DSR, que soma em média ${data.profile.dsr_pct.toLocaleString("pt-BR")}% ao banco.`,
      ),
    ),
    kpis(data),
    panel(
      {
        title: "O que cai em cada pagamento",
        aside: "líquido e bruto, com DSR",
        foot: "O que passa de 50h em um mês é pago no holerite desse mês. O restante do banco é pago no holerite do mês do fechamento.",
      },
      paymentsTable(data),
    ),
    hoursPanel(data),
    panel(
      {
        title: "Quanto vale cada hora trabalhada a mais",
        foot: "Dia útil e sábado: 1h vale 1h no banco. Domingo e feriado: 1h vale 1h24 (+40%).",
      },
      dataTable(
        [
          { title: "Hora trabalhada em", render: (r) => r.label },
          { title: "Vira no banco", num: true, render: (r) => hm(r.into_bank * 60) },
          { title: "Sobre a hora normal", num: true, render: (r) => `+${r.over_normal_pct}%` },
          { title: "Bruto", num: true, render: (r) => money(r.gross) },
          { title: "Bruto com DSR", num: true, render: (r) => money(r.gross_with_dsr) },
          { title: "Líquido", num: true, strong: true, render: (r) => money(r.net) },
        ],
        data.hour_values,
      ),
    ),
    panel(
      {
        title: "Já pago pelo banco de horas",
        aside: "lido dos holerites",
        foot: "O líquido é estimado com a faixa de IR de cada holerite.",
      },
      dataTable(
        [
          { title: "Competência", render: (r) => competence(r.competence) },
          { title: "Pago em", render: (r) => (r.paid_on ? dateBr(r.paid_on) : "-") },
          { title: "Horas", num: true, render: (r) => hm(r.minutes) },
          { title: "Banco", num: true, render: (r) => money(r.bank_gross) },
          { title: "DSR", num: true, render: (r) => money(r.dsr_gross) },
          { title: "Bruto", num: true, render: (r) => money(r.total_gross) },
          { title: "Líquido", num: true, strong: true, render: (r) => money(r.net_estimate) },
        ],
        data.history,
        { emptyText: "Nenhum holerite com banco de horas na pasta." },
      ),
    ),
    disclosure({ title: "Dias apurados no ciclo atual" }, () => daysTable(ctx.get)),
    disclosure({ title: "Dados processados", aside: "arquivos, ciclos e alterações", reload: true }, () =>
      processed(ctx.get),
    ),
    disclosure({ title: "Parâmetros usados" }, profileRows(data.profile)),
    fine(
      "Estimativa a partir do seu ponto, com margem de 1 a 2h frente ao extrato oficial. Confirme com o extrato do banco e o holerite.",
    ),
  );
}

// ---- KPIs ----------------------------------------------------------------------------

function kpis(data) {
  const bal = data.balance_now;
  const next = data.next_payment;
  const nextTile = tile({
    label: next ? `Pagamento de ${dateBr(next.pay_date)}` : "Próximo pagamento",
    value: money(next?.net ?? 0),
    foot: next ? `excedente acima de 50h · ${money(next.gross)} bruto` : "nenhum pagamento restante neste banco",
  });
  if (!data.projection) {
    return tiles(
      tile({
        label: "Total real a receber neste banco",
        value: money(data.remaining.net),
        variant: "hero",
        foot: `líquido · ${money(data.remaining.gross)} bruto · só horas já trabalhadas`,
      }),
      tile({
        label: `Saldo do banco em ${dateBr(data.as_of)}`,
        value: hm(bal.minutes),
        foot: `horas · pago em ${dateBr(data.closing.pay_date)}`,
      }),
      nextTile,
      tile({
        label: "Fechamento do ciclo",
        value: dateBr(data.closing.date),
        foot: `pagamento no holerite de ${dateBr(data.closing.pay_date)}`,
      }),
    );
  }
  return tiles(
    tile({
      label: "Total ainda a receber neste banco",
      value: money(data.remaining.net),
      variant: "hero",
      foot: `líquido · ${money(data.remaining.gross)} bruto · com projeção`,
    }),
    tile({
      label: `Saldo do banco em ${dateBr(data.as_of)}`,
      value: hm(bal.minutes),
      foot: `se fosse pago hoje: ${money(bal.net)} líquido`,
    }),
    nextTile,
    tile({
      label: `Fechamento em ${dateBr(data.closing.date)}`,
      value: money(data.closing.net),
      foot: `banco de ${hm(data.closing.minutes)} · pago em ${dateBr(data.closing.pay_date)}`,
    }),
  );
}

// ---- pagamentos e gráfico ------------------------------------------------------------

function statusPill(status, projection) {
  if (status === "closed") return pill("fechado", "ok");
  if (status === "running") return pill("em andamento", "info");
  return projection ? projectedPill() : pill("ainda não trabalhado", "projected");
}

function paymentsTable(data) {
  return dataTable(
    [
      { title: "Holerite", render: (p) => [competence(p.competence), " ", statusPill(p.status, data.projection)] },
      {
        title: "Período apurado",
        render: (p) => `${dayMonth(p.period_start)} a ${dayMonth(p.period_end)}`,
        muted: () => true,
      },
      { title: "Cai em", render: (p) => dateBr(p.pay_date) },
      { title: "Acima de 50h", num: true, render: (p) => (p.excess_minutes ? hm(p.excess_minutes) : "-") },
      { title: "Banco pago", num: true, render: (p) => (p.bank_paid_minutes ? hm(p.bank_paid_minutes) : "-") },
      { title: "Líquido", num: true, strong: true, render: (p) => money(p.net), muted: (p) => !p.gross },
      { title: "Bruto", num: true, render: (p) => money(p.gross), muted: () => true },
    ],
    data.payments,
  );
}

function hoursPanel(data) {
  const limit = LIMIT_HOURS * 60;
  const periods = data.projection ? data.periods : data.periods.filter((p) => p.status !== "forecast");
  const columns = periods.map((p) => {
    const applied = Math.max(0, Math.min(p.applied_minutes, limit)) / 60;
    const within = Math.max(0, Math.min(p.total_minutes, limit)) / 60;
    return {
      label: `${dayMonth(p.start)} a ${dayMonth(p.end)}`,
      current: p.status === "running",
      valueLabel: hm(p.total_minutes),
      title: `${dateBr(p.start)} a ${dateBr(p.end)}: ${hm(p.total_minutes)} (apurado ${hm(p.applied_minutes)}${p.projected_minutes ? `, previsto ${hm(p.projected_minutes)}` : ""})`,
      segments: [
        { color: COLORS.applied, value: applied },
        { color: COLORS.applied, value: within - applied, projected: true },
        { color: COLORS.excess, value: p.excess_minutes / 60 },
      ],
    };
  });
  const foot = data.projection
    ? `Projeção no seu ritmo recente: ${hm(data.pace.minutes_per_workday)} por dia útil (últimos ${data.pace.sample_days} dias úteis com ponto).`
    : `Só horas já batidas no ponto, até ${dateBr(data.as_of)}. Nada é projetado: os valores sobem conforme você trabalha.`;
  return panel(
    { title: "Horas que entram no banco por mês", aside: "limite de 50h por mês", foot },
    columnsChart({ columns, format: (v) => `${Math.round(v)}h`, limit: { value: LIMIT_HOURS, label: "50h" } }),
    chips(
      chip(null, "Apurado", { color: COLORS.applied }),
      data.projection ? chip(null, "Projetado no seu ritmo", { ghost: true }) : null,
      chip(null, "Acima de 50h: pago no mês", { color: COLORS.excess }),
    ),
  );
}

// ---- detalhes ------------------------------------------------------------------------

const KINDS = { workday: "dia útil", saturday: "sábado", sunday: "domingo", holiday: "feriado" };
const when = (iso) => `${dateBr(iso.slice(0, 10))} ${iso.slice(11, 16)}`;

async function daysTable(get) {
  const days = await get("/api/banco-horas/dias");
  return dataTable(
    [
      { title: "Data", render: (d) => dateBr(d.day) },
      { title: "Tipo", render: (d) => KINDS[d.kind], muted: (d) => d.kind !== "workday" },
      { title: "Batidas", render: (d) => d.punches.join("  ") || "-", muted: (d) => !d.punches.length },
      { title: "Total", num: true, render: (d) => hm(d.worked_minutes) },
      { title: "Crédito no banco", num: true, strong: true, render: (d) => hm(d.credit_minutes) },
    ],
    [...days].reverse(),
  );
}

async function processed(get) {
  const data = await get("/api/banco-horas/ingestao");
  const changes = (rows) =>
    dataTable(
      [
        { title: "Dia", render: (c) => dateBr(c.day) },
        { title: "Antes", render: (c) => c.old.join("  ") || "-", muted: () => true },
        { title: "Depois", render: (c) => c.new.join("  ") || "-" },
        { title: "Arquivo", render: (c) => c.source },
        { title: "Quando", render: (c) => when(c.at), muted: () => true },
      ],
      rows,
      { emptyText: "Nenhuma." },
    );
  return h(
    "div",
    {},
    fine(
      "Cada arquivo de ponto é somado ao que já foi processado; dias repetidos não duplicam. Depois da data de corte o ciclo fecha e não muda mais; o ciclo atual aceita atualização (vale o arquivo mais recente).",
    ),
    h("h3", {}, "Ciclos do banco"),
    dataTable(
      [
        { title: "Ciclo", render: (c) => `${dateBr(c.start)} a ${dateBr(c.end)}` },
        { title: "Situação", render: (c) => (c.status === "closed" ? pill("fechado", "ok") : pill("aberto", "info")) },
        { title: "Dias com ponto", num: true, render: (c) => c.punched_days },
        { title: "Atualizado em", render: (c) => (c.updated_at ? when(c.updated_at) : "-"), muted: () => true },
      ],
      data.cycles,
    ),
    h("h3", {}, "Arquivos lidos"),
    dataTable(
      [
        { title: "Arquivo", render: (f) => f.name },
        { title: "Modificado", render: (f) => when(f.modified), muted: () => true },
        { title: "Dias", num: true, render: (f) => f.days_read },
        { title: "Em uso", num: true, strong: true, render: (f) => f.in_use },
        { title: "Ignorados", num: true, render: (f) => f.ignored, muted: (f) => !f.ignored },
      ],
      data.files,
    ),
    h("h3", {}, "Alterações no ciclo atual"),
    changes(data.changes),
    ...(data.conflicts.length ? [h("h3", {}, "Ignorados por ciclo fechado"), changes(data.conflicts)] : []),
  );
}

function profileRows(p) {
  const origin = Object.values(p.sources);
  return h(
    "div",
    {},
    rows([
      ["Salário-base", money(p.salary)],
      ["Hora normal", money(p.hourly_rate)],
      ["DSR médio sobre o banco", `${p.dsr_pct.toLocaleString("pt-BR")}%`],
      ["Líquido sobre o bruto", `${p.net_pct.toLocaleString("pt-BR")}%`],
    ]),
    h(
      "p",
      { class: "panel-foot" },
      `${origin.length ? `Lidos de: ${origin.join("; ")}. ` : ""}Para fixar outro valor, edite config/settings.json.`,
    ),
  );
}
