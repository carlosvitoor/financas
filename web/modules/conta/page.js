/**
 * Saídas · Conta corrente: o mês (como a fatura do cartão), o mês a mês de entrou x saiu, categorização e extratos.
 * Links diretos: #/conta/historico, #/conta/categorizar, #/conta/extratos
 */

import { columnsChart } from "/assets/js/core/charts.js";
import { h } from "/assets/js/core/dom.js";
import { compact, competence, dateBr, dayMonth, money, monthShort } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  breakdown,
  button,
  dataTable,
  disclosure,
  dot,
  empty,
  fine,
  insights,
  page,
  pageHead,
  panel,
  pill,
  progress,
  rows,
  screen,
  segmented,
  stamp,
  tabs,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/conta";
const SECTIONS = ["mes", "historico", "categorizar", "extratos"];
const ALIASES = { resumo: "historico", lancamentos: "mes" };
const UNCATEGORIZED = "Sem categoria";
const PEOPLE = "Pix para pessoas";
// mesma ordem da aba Cartões: a mesma categoria tem a mesma cor nas duas telas
const PALETTE = [
  "Alimentação",
  "Transporte",
  "Lazer",
  "Compras",
  "Serviços",
  "Assinaturas",
  "Saúde",
  "Educação",
  "Viagem",
  "Casa",
  "Pets",
  "IOF e taxas",
];

const EXTRA = ["var(--danger)", "var(--info)", "var(--warn)", "var(--cat-plr)"];
let assigned = new Map();

/** Categorias da aba Cartões mantêm a cor de lá; as outras pegam cores livres, sem repetir. */
function assignColors(categories) {
  assigned = new Map();
  const free = PALETTE.map((_, i) => i).filter((i) => !categories.includes(PALETTE[i]));
  let n = 0;
  for (const c of categories) {
    if (c === UNCATEGORIZED || PALETTE.includes(c)) continue;
    const i = n++;
    assigned.set(c, i < free.length ? `var(--exp-${free[i] + 1})` : EXTRA[(i - free.length) % EXTRA.length]);
  }
}

function color(category) {
  if (category === UNCATEGORIZED) return "var(--cat-outros)";
  if (PALETTE.includes(category)) return `var(--exp-${PALETTE.indexOf(category) + 1})`;
  return assigned.get(category) ?? "var(--cat-outros)";
}

export async function mount(root, { get, post, send, path = [] }) {
  const asked = ALIASES[path[0]] ?? path[0];
  const ui = {
    section: SECTIONS.includes(asked) ? asked : "mes",
    year: null,
    month: null,
    messages: [],
    filter: "",
    side: "saida",
  };
  const picker = h("input", { type: "file", accept: ".pdf,application/pdf", hidden: true });
  root.append(picker);

  const view = screen(root, {
    load: () => {
      const q = new URLSearchParams();
      if (ui.year) q.set("ano", ui.year);
      if (ui.month) q.set("mes", ui.month);
      return get(`${API}/resumo${q.size ? `?${q}` : ""}`);
    },
    draw: (data) => {
      ui.year = data.year;
      ui.month = data.month;
      return draw(data, ui, act);
    },
    auto: false, // tem campos de classificação
  });

  const act = {
    refresh: () => view.refresh(),
    set(patch) {
      Object.assign(ui, patch);
      view.refresh();
    },
    async classify(row, category) {
      try {
        const r = await post(`${API}/categorias`, { key: row.key, direction: row.direction, category });
        ui.messages = [alert(`${row.name}: ${r.message}`, "ok")];
      } catch (error) {
        ui.messages = [alert(error.message, "error")];
      }
      await view.refresh();
    },
    upload: () => picker.click(),
  };

  picker.addEventListener("change", async () => {
    const file = picker.files[0];
    picker.value = "";
    if (!file) return;
    try {
      const r = await send(`${API}/extrato`, file);
      ui.messages = [alert(r.message, "ok")];
    } catch (error) {
      ui.messages = [alert(error.message, "error")];
    }
    await view.refresh();
  });

  await view.refresh();
  return view;
}

function draw(data, ui, act) {
  assignColors(data.categories.filter((c) => c.direction === "saida").map((c) => c.category));
  const head = pageHead({
    eyebrow: "Saídas",
    title: "Conta corrente",
    sub: data.statements.length
      ? `Itaú · ${data.statements.length} extrato(s), até ${dateBr(data.balance_day)} · saldos conferidos dia a dia`
      : "Extratos em PDF na pasta data/conta/itau/",
    actions: [
      data.years.length > 1
        ? segmented(
            data.years.map((y) => ({ value: y, label: String(y) })),
            data.year,
            (year) => act.set({ year, month: null }),
          )
        : null,
      stamp(),
      button("Atualizar", act.refresh),
      button("Enviar extrato", act.upload, { variant: "primary" }),
    ].filter(Boolean),
  });
  const messages = alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn")));
  if (!data.statements.length) {
    return page(
      head,
      messages,
      panel(
        { title: "Nenhum extrato ainda" },
        empty("Envie o PDF do extrato (botão Enviar extrato) ou coloque em data/conta/itau/."),
        howToDownload(),
      ),
    );
  }
  const review = toReview(data).length;
  return page(
    head,
    tabs(
      [
        { value: "mes", label: "Mês" },
        { value: "historico", label: `Ano ${data.year}` },
        { value: "categorizar", label: "Categorizar", count: review || null },
        { value: "extratos", label: "Extratos", count: data.statements.length },
      ],
      ui.section,
      (section) => act.set({ section, messages: [] }),
    ),
    messages,
    ui.section === "mes" ? monthSection(data, act) : null,
    ui.section === "historico" ? historySection(data, act) : null,
    ui.section === "categorizar" ? categorizeSection(data, ui, act) : null,
    ui.section === "extratos" ? statementsSection(data) : null,
  );
}

// ---- visões no formato de extrato explicado -------------------------------------------------
// Entrou = soma de "De onde veio"; Saiu = soma de "Para onde foi". Bate com o extrato do banco.

const GROUP_COLORS = {
  Salário: "var(--ok)",
  "Mercado Livre (Pix seu)": "var(--cat-mercado_livre)",
  "Resgate dos cofrinhos": "var(--info)",
  "Guardado nos cofrinhos": "var(--info)",
  "Cartões (faturas pagas)": "var(--primary)",
};

function groupColor(label) {
  return (
    GROUP_COLORS[label] ??
    (label.startsWith("Transferência") ||
    label.startsWith("Marcado") ||
    label.startsWith("Crédito") ||
    label.startsWith("Empréstimo") ||
    label.startsWith("Pix devolvido")
      ? "var(--cat-outros)"
      : color(label))
  );
}

const NOT_SPENDING = [
  "Guardado nos cofrinhos",
  "Transferência entre contas suas",
  'Marcado como "não contar"',
  "Pix devolvido",
];

function groupsPanel(title, aside, groups, total, { average = true, previous = 0 } = {}) {
  const shown = groups.filter((g) => g.value > 0);
  return panel(
    { title, aside },
    !shown.length
      ? empty("Nada neste período.")
      : average && previous
        ? progress(
            shown.map((g) => ({ value: g.value, color: groupColor(g.label) })),
            total,
            { split: true },
          )
        : breakdown(
            shown.map((g) => ({ label: g.label, value: g.value, color: groupColor(g.label) })),
            money,
          ),
    shown.length && average && previous
      ? dataTable(
          [
            { title: "", render: (g) => [h("i", { class: "dot", style: `--c:${groupColor(g.label)}` }), " ", g.label] },
            { title: "Este mês", num: true, strong: true, render: (g) => (g.value ? money(g.value) : "-") },
            {
              title: `Média (${previous} meses)`,
              num: true,
              render: (g) => (g.average != null ? money(g.average) : "-"),
              muted: () => true,
            },
          ],
          groups.filter((g) => g.value || (g.average ?? 0) >= 50),
        )
      : null,
    fine(`Total: ${money(total)}`),
  );
}

function sum(list, field) {
  return list.reduce((s, x) => s + (x[field] ?? 0), 0);
}

function classification(m) {
  if (m.category === "Não contar") return h("span", { class: "fine", title: m.reason }, "não conta · ", m.reason);
  return [
    dot(null, color(m.category)),
    " ",
    m.category,
    m.source === "você" ? h("span", { class: "fine" }, " (sua)") : null,
  ];
}

// ---- mês --------------------------------------------------------------------------------

function monthSection(data, act) {
  const d = data.detail;
  const select = h(
    "select",
    { class: "search", "aria-label": "Mês" },
    ...data.month_options.map((m) => h("option", { value: m, selected: m === data.month }, competence(m))),
  );
  select.addEventListener("change", () => act.set({ month: select.value }));
  if (!d) return page(empty("Nenhum lançamento neste ano."));
  const result = d.entrou - d.saiu;
  const until = d.partial ? ` (até ${dateBr(d.last_day)})` : "";
  const previous = data.months.filter((m) => m.month < d.month && m.saiu).length
    ? Math.min(6, data.months.filter((m) => m.month < d.month && m.saiu).length)
    : 0;
  return page(
    h(
      "div",
      { style: "display:flex;gap:8px;align-items:center;flex-wrap:wrap" },
      h("b", {}, "Mês:"),
      select,
      d.partial ? pill("mês em andamento", "info") : null,
    ),
    tiles(
      tile({
        label: `Entrou em ${competence(d.month)}${until}`,
        value: h("span", { class: "pos" }, money(d.entrou)),
        foot: `${money(d.salary)} de salário`,
      }),
      tile({
        label: `Saiu em ${competence(d.month)}${until}`,
        value: h("span", { class: "loss" }, money(d.saiu)),
        foot: "tudo o que saiu da conta",
      }),
      tile({
        label: result >= 0 ? "Sobrou no mês" : "Faltou no mês",
        value: h("span", { class: result >= 0 ? "pos" : "loss" }, money(result)),
        variant: "hero",
        foot: "entrou − saiu",
      }),
      tile({
        label: `Saldo em ${dateBr(d.last_day)}`,
        value: d.balance_end != null ? money(d.balance_end) : "-",
        foot: "o mesmo do extrato do banco",
      }),
    ),
    h(
      "div",
      { class: "cols" },
      groupsPanel("Para onde foi o dinheiro", "saídas do mês por destino", d.out_groups, d.saiu, { previous }),
      groupsPanel("De onde veio o dinheiro", "entradas do mês por origem", d.in_groups, d.entrou, { previous }),
    ),
    panel(
      {
        title: `Lançamentos de ${competence(d.month)} (${data.movements.length})`,
        aside: "do mais recente para o mais antigo",
      },
      dataTable(
        [
          { title: "Data", render: (m) => dayMonth(m.day) },
          {
            title: "Destino / origem",
            render: (m) => [
              m.name,
              " ",
              m.by_amount ? pill("pelo valor", "info") : null,
              h("div", { class: "fine" }, m.kind.toLowerCase()),
            ],
          },
          {
            title: "Classificação",
            render: classification,
            muted: (m) => m.category === "Não contar" || m.category === UNCATEGORIZED,
          },
          {
            title: "Valor",
            num: true,
            strong: true,
            render: (m) => h("span", { class: m.amount > 0 ? "pos" : "" }, money(m.amount)),
          },
          { title: "Mudar", render: (m) => ruleSelect(m, data, act) },
        ],
        data.movements,
        { emptyText: "Nenhum lançamento neste mês." },
      ),
      fine("A mudança vale para todos os lançamentos do mesmo destino (ou origem), em todos os meses."),
    ),
  );
}

// ---- ano ----------------------------------------------------------------------------------

function historySection(data, act) {
  const active = data.months.filter((m) => m.entrou || m.saiu);
  const entrou = sum(active, "entrou");
  const saiu = sum(active, "saiu");
  const saved = data.year_out_groups.find((g) => g.label === "Guardado nos cofrinhos")?.value ?? 0;
  const rescued = data.year_in_groups.find((g) => g.label === "Resgate dos cofrinhos")?.value ?? 0;
  const current = data.today.slice(0, 7);
  const spending = data.year_out_groups.filter((g) => !NOT_SPENDING.includes(g.label));
  return page(
    tiles(
      tile({
        label: `Entrou em ${data.year}`,
        value: h("span", { class: "pos" }, money(entrou)),
        foot: `${active.length} meses · média ${money(entrou / Math.max(active.length, 1))}/mês`,
      }),
      tile({
        label: `Saiu em ${data.year}`,
        value: h("span", { class: "loss" }, money(saiu)),
        foot: `média ${money(saiu / Math.max(active.length, 1))}/mês`,
      }),
      tile({
        label: "Guardado nos cofrinhos (líquido)",
        value: money(saved - rescued),
        foot: `guardou ${money(saved)} · resgatou ${money(rescued)}`,
      }),
      tile({
        label: `Saldo em ${dateBr(data.balance_day)}`,
        value: data.balance != null ? money(data.balance) : "-",
        variant: "hero",
        foot: "o mesmo do extrato do banco",
      }),
    ),
    panel(
      {
        title: "Entrou x saiu, mês a mês",
        aside: "verde = entrou, vermelho = saiu · número = sobrou (ou faltou) no mês",
      },
      columnsChart({
        columns: active.map((m) => {
          const result = m.entrou - m.saiu;
          return {
            label: monthShort(m.month),
            current: m.month === current,
            bars: [
              { segments: [{ color: "var(--ok)", value: m.entrou }] },
              { segments: [{ color: "var(--danger)", value: m.saiu }] },
            ],
            valueLabel: `${result >= 0 ? "+" : "−"}${compact(Math.abs(result))}`,
            valueColor: result >= 0 ? "var(--ok)" : "var(--danger)",
            title: `${competence(m.month)}\nEntrou: ${money(m.entrou)}\nSaiu: ${money(m.saiu)}\nSaldo no fim: ${money(m.balance_end ?? 0)}`,
          };
        }),
        format: compact,
      }),
      dataTable(
        [
          {
            title: "Mês",
            render: (m) =>
              h(
                "a",
                {
                  href: "#",
                  onclick: (e) => {
                    e.preventDefault();
                    act.set({ section: "mes", month: m.month });
                  },
                },
                competence(m.month),
              ),
          },
          { title: "Entrou", num: true, render: (m) => h("span", { class: "pos" }, money(m.entrou)) },
          { title: "Saiu", num: true, render: (m) => money(m.saiu) },
          {
            title: "Sobrou",
            num: true,
            strong: true,
            render: (m) => h("span", { class: m.entrou - m.saiu < 0 ? "loss" : "pos" }, money(m.entrou - m.saiu)),
          },
          {
            title: "Saldo no fim",
            num: true,
            render: (m) => (m.balance_end != null ? money(m.balance_end) : "-"),
            muted: () => true,
          },
        ],
        [...active].reverse(),
      ),
      fine("Clique no mês para ver de onde veio e para onde foi."),
    ),
    h(
      "div",
      { class: "cols" },
      panel(
        { title: `Para onde foi o dinheiro em ${data.year}`, aside: "por destino · média por mês" },
        breakdown(
          data.year_out_groups.map((g) => ({
            label: `${g.label} · ${money(g.average)}/mês`,
            value: g.value,
            color: groupColor(g.label),
          })),
          money,
        ),
        fine(
          `Gastos de verdade (sem cofrinhos e transferências suas): ${money(sum(spending, "value"))}. A fatura dos cartões aparece aqui inteira; o detalhe das compras está em Cartões.`,
        ),
      ),
      panel(
        { title: `De onde veio o dinheiro em ${data.year}`, aside: "por origem · média por mês" },
        breakdown(
          data.year_in_groups.map((g) => ({
            label: `${g.label} · ${money(g.average)}/mês`,
            value: g.value,
            color: groupColor(g.label),
          })),
          money,
        ),
      ),
    ),
    panel({ title: "O que o ano diz" }, insights(data.insights)),
  );
}

// ---- categorizar ------------------------------------------------------------------------

function ruleSelect(row, data, act) {
  const options = row.direction === "saida" ? data.saida_options : data.entrada_options;
  const groups = row.direction === "saida" ? data.saida_groups : data.entrada_groups;
  const mine = row.source === "você";
  const select = h(
    "select",
    { "aria-label": `Classificação de ${row.name}` },
    h("option", { value: "" }, mine ? "(voltar para automática)" : "Escolher..."),
    ...(groups?.length ? groups : [{ group: null, categories: options }]).flatMap((g) => {
      const items = g.categories.map((o) => h("option", { value: o, selected: mine && o === row.category }, o));
      return g.group ? h("optgroup", { label: g.group }, ...items) : items;
    }),
    h(
      "option",
      { value: data.ignore_label, selected: mine && row.category === data.ignore_label },
      "Não contar (não é gasto nem renda)",
    ),
    h("option", { value: "__nova__" }, "+ Nova categoria..."),
  );
  if (!mine) select.value = "";
  const holder = h("span", {}, select);
  select.addEventListener("change", () => {
    if (select.value === "__nova__") {
      const input = h("input", { class: "cell-input", type: "text", placeholder: "Nome da categoria" });
      const save = button("Salvar", () => input.value.trim() && act.classify(row, input.value.trim()), { small: true });
      input.addEventListener("keydown", (e) => e.key === "Enter" && save.click());
      holder.replaceChildren(input, " ", save);
      input.focus();
      return;
    }
    act.classify(row, select.value || null);
  });
  return holder;
}

function counterpartTable(list, data, act, emptyText) {
  return dataTable(
    [
      {
        title: "Destino / origem",
        render: (c) => [
          c.name,
          h(
            "div",
            { class: "fine" },
            `${c.count} lançamento(s) · ${c.kind.toLowerCase()} · último em ${dateBr(c.last_day)}`,
          ),
        ],
      },
      {
        title: "Total",
        num: true,
        strong: true,
        render: (c) => h("span", { class: c.direction === "entrada" ? "pos" : "" }, money(c.total)),
      },
      {
        title: "Hoje",
        render: classification,
        muted: (c) => c.category === UNCATEGORIZED || c.category === "Não contar",
      },
      { title: "Mudar", render: (c) => ruleSelect(c, data, act) },
    ],
    list,
    { emptyText },
  );
}

/** Saídas que ainda pedem uma decisão sua: sem categoria ou Pix para pessoas que você não revisou. */
function toReview(data) {
  return data.counterparts.filter(
    (c) => c.direction === "saida" && c.source !== "você" && (c.category === UNCATEGORIZED || c.category === PEOPLE),
  );
}

function categorizeSection(data, ui, act) {
  const review = toReview(data);
  const reviewTotal = review.reduce((s, c) => s + c.total, 0);
  const groups = new Map();
  for (const c of data.counterparts) {
    if (c.direction !== "saida" || c.category === "Não contar" || c.category === UNCATEGORIZED) continue;
    if (!groups.has(c.category)) groups.set(c.category, []);
    groups.get(c.category).push(c);
  }
  const sorted = [...groups.entries()]
    .map(([category, list]) => ({ category, list, total: list.reduce((s, c) => s + c.total, 0) }))
    .sort((a, b) => b.total - a.total);

  const search = h("input", {
    class: "search",
    type: "search",
    placeholder: "Buscar destino ou origem...",
    value: ui.filter,
  });
  const holder = h("div");
  const SIDES = {
    saida: (c) => c.direction === "saida" && c.category !== "Não contar",
    entrada: (c) => c.direction === "entrada" && c.category !== "Não contar",
    fora: (c) => c.category === "Não contar",
  };
  const renderAll = () => {
    ui.filter = search.value;
    const term = search.value.trim().toLowerCase();
    const list = data.counterparts
      .filter(SIDES[ui.side])
      .filter((c) => !term || c.name.toLowerCase().includes(term) || c.category.toLowerCase().includes(term));
    holder.replaceChildren(
      counterpartTable(list.slice(0, 80), data, act, "Nada encontrado."),
      list.length > 80 ? fine(`Mostrando 80 de ${list.length}. Use a busca.`) : null,
    );
  };
  search.addEventListener("input", renderAll);
  renderAll();
  const side = segmented(
    [
      { value: "saida", label: "Saídas" },
      { value: "entrada", label: "Entradas" },
      { value: "fora", label: "Fora da conta" },
    ],
    ui.side,
    (s) => {
      ui.side = s;
      act.set({});
    },
  );

  return page(
    panel(
      { title: "Saídas por categoria", aside: "abra uma categoria para ver e corrigir o que está nela" },
      h(
        "div",
        { class: "stack", style: "gap:8px" },
        ...sorted.map((g) =>
          disclosure(
            {
              title: h("span", {}, dot(null, color(g.category)), " ", g.category),
              aside: `${money(g.total)} · ${g.list.length} destino(s)`,
            },
            () => counterpartTable(g.list, data, act),
          ),
        ),
      ),
    ),
    panel(
      {
        title: `A revisar (${review.length})`,
        aside: review.length ? `${money(reviewTotal)} · comece pelos maiores` : "",
      },
      review.length ? counterpartTable(review, data, act) : empty("Tudo revisado."),
      fine(
        'Sem categoria e Pix para pessoas que você ainda não olhou. Se um Pix foi para uma conta sua ou repassou um dinheiro que não era seu, escolha "Não contar".',
      ),
    ),
    panel(
      {
        title: "Todos",
        aside: h("span", { style: "display:flex;gap:8px;flex-wrap:wrap;align-items:center" }, side, search),
      },
      holder,
    ),
    disclosure(
      { title: "Como a classificação funciona" },
      rows([
        [
          "Não contam",
          "salário (vem dos holerites), fatura do cartão Itaú (compras já em Cartões), cofrinhos e investimentos, crédito de consórcio e empréstimo recebido, Pix entre contas suas, Pix devolvido",
        ],
        [
          "Fatura de outro cartão",
          'Nubank, Santander, Bradescard...: conta como saída até esse cartão ter a própria aba; aí marque "Não contar"',
        ],
        [
          "Automática",
          "pelo nome do destino (QuintoAndar = Moradia, Eletropaulo = Contas da casa, Autopass = Transporte...)",
        ],
        ["Sua escolha", "vale para o destino (ou a origem) inteiro, em todos os meses, e sempre vence a automática"],
      ]),
    ),
  );
}

// ---- extratos ---------------------------------------------------------------------------

function howToDownload() {
  return disclosure(
    { title: "Como baixar o extrato no Itaú" },
    rows([
      ["App", "Extrato > filtrar o mês > compartilhar/baixar em PDF"],
      ["Site", "Conta corrente > Extrato > período (um mês por vez) > Salvar em PDF"],
      ["Período", "pode ser o mês inteiro ou parte dele; dias repetidos entre extratos não duplicam"],
    ]),
  );
}

function statementsSection(data) {
  return page(
    panel(
      { title: "Extratos lidos", aside: "data/conta/itau/" },
      dataTable(
        [
          { title: "Período", render: (s) => `${dateBr(s.start)} a ${dateBr(s.end)}` },
          { title: "Arquivo", render: (s) => s.file, muted: () => true },
          { title: "Lançamentos", num: true, render: (s) => s.entries },
          {
            title: "Saldo inicial",
            num: true,
            render: (s) => (s.opening != null ? money(s.opening) : "-"),
            muted: () => true,
          },
          {
            title: "Saldo final",
            num: true,
            strong: true,
            render: (s) => (s.closing != null ? money(s.closing) : "-"),
          },
          { title: "Conferido", render: (s) => (s.checked ? pill("saldos batem", "ok") : pill("ver avisos", "warn")) },
        ],
        data.statements,
      ),
      fine(
        "Conferido = o saldo de cada dia impresso no extrato bate com o saldo anterior mais os lançamentos, centavo a centavo.",
      ),
    ),
    howToDownload(),
  );
}
