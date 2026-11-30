/**
 * Saídas · Despesas fixas: o que sai todo mês, por despesa (Aluguel, Condomínio, Terapia...), juntando
 * conta corrente e cartões. Você ajusta: junta pagadores, renomeia, inclui ou tira.
 */
import { h } from "/assets/js/core/dom.js";
import { compact, competence, dateBr, money, monthShort, percent } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  breakdown,
  button,
  dataTable,
  disclosure,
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
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/fixas";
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
const EXTRA = ["var(--danger)", "var(--info)", "var(--warn)", "var(--cat-plr)", "var(--cat-13)"];

export async function mount(root, { get, post }) {
  const ui = { messages: [], editing: null, filter: "" };
  const view = screen(root, {
    load: () => get(`${API}/resumo`),
    draw: (data) => draw(data, ui, act),
    auto: false,
  });
  const run = async (label, call) => {
    try {
      const r = await call();
      ui.messages = [alert(`${label}: ${r.message}`, "ok")];
    } catch (error) {
      ui.messages = [alert(error.message, "error")];
    }
    await view.refresh();
  };
  const act = {
    refresh: () => view.refresh(),
    edit(id) {
      ui.editing = ui.editing === id ? null : id;
      view.refresh();
    },
    hide: (item, hidden) => run(item.name, () => post(`${API}/ocultar`, { id: item.id, hidden })),
    group: (payer, name) => run(payer.name, () => post(`${API}/grupo`, { payer_id: payer.id, name })),
    rename: (item, name) => run(item.name, () => post(`${API}/renomear`, { old: item.name, new: name })),
  };
  await view.refresh();
  return view;
}

function colors(categories) {
  const map = new Map();
  let n = 0;
  for (const c of categories) {
    if (c === "Sem categoria") map.set(c, "var(--cat-outros)");
    else if (PALETTE.includes(c)) map.set(c, `var(--exp-${PALETTE.indexOf(c) + 1})`);
    else map.set(c, EXTRA[n++ % EXTRA.length]);
  }
  return (c) => map.get(c) ?? "var(--cat-outros)";
}

/** "valor fixo" quando é sempre o mesmo; senão, a faixa paga. */
function variation(i) {
  if (i.low == null) return "-";
  const spread = i.high - i.low;
  if (spread <= Math.max(1, i.high * 0.05)) return pill("valor fixo", "ok");
  return pill(`varia ${compact(i.low)}–${compact(i.high)}`, "info");
}

/** Campo de nome com sugestões (despesas que já existem e as comuns). */
function nameInput(names, value = "", placeholder = "Nome da despesa (ex.: Aluguel)") {
  const id = `fixas-nomes-${Math.random().toString(36).slice(2, 8)}`;
  const input = h("input", { class: "cell-input", type: "text", list: id, value, placeholder });
  return [input, h("datalist", { id }, ...names.map((n) => h("option", { value: n })))];
}

function editor(item, data, act) {
  const [input, list] = nameInput(data.names, item.name);
  const save = button(
    "Renomear",
    () => input.value.trim() && input.value.trim() !== item.name && act.rename(item, input.value.trim()),
    { small: true },
  );
  input.addEventListener("keydown", (e) => e.key === "Enter" && save.click());
  return h(
    "div",
    { class: "stack", style: "gap:8px;padding:8px 0" },
    h("div", { style: "display:flex;gap:8px;flex-wrap:wrap;align-items:center" }, input, list, save),
    dataTable(
      [
        { title: "Pagador", render: (p) => [p.name, h("div", { class: "fine" }, p.origin)] },
        { title: "", render: (p) => button("Tirar desta despesa", () => act.hide(p, true), { small: true }) },
      ],
      item.payers,
    ),
    fine(
      'Para juntar outro pagador a esta despesa (ex.: o antigo e o novo), use "Incluir despesa fixa" abaixo com o mesmo nome.',
    ),
  );
}

function draw(data, ui, act) {
  const active = data.items.filter((i) => !i.hidden);
  const hidden = data.items.filter((i) => i.hidden);
  const color = colors(data.by_category.map((g) => g.label));
  const committed = data.fixed_month + data.parcels_month;
  return page(
    pageHead({
      eyebrow: "Saídas",
      title: "Despesas fixas",
      sub: "O que sai todo mês, na conta corrente e nos cartões · parcelas à parte, porque acabam",
      actions: [stamp(), button("Atualizar", act.refresh)],
    }),
    alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn"))),
    tiles(
      tile({
        label: "Fixas por mês",
        value: money(data.fixed_month),
        variant: "hero",
        foot: `${active.length} despesa(s) · ${money(data.fixed_month * 12)} por ano`,
      }),
      tile({
        label: "Parcelas por mês",
        value: money(data.parcels_month),
        foot: `${data.parcels.length} compra(s) parcelada(s) em andamento`,
      }),
      tile({
        label: "Do salário",
        value: data.share != null ? h("span", { class: data.share > 60 ? "delta-up" : "" }, percent(data.share)) : "-",
        extra: data.salary_month
          ? progress(
              [
                { value: data.fixed_month, color: "var(--primary)" },
                { value: data.parcels_month, color: "var(--warn)" },
              ],
              Math.max(data.salary_month, committed),
            )
          : null,
        foot: data.salary_month ? `fixas + parcelas de um salário típico de ${money(data.salary_month)}` : "",
      }),
      tile({
        label: "Sobra do salário",
        value: data.salary_month ? money(data.salary_month - committed) : "-",
        foot: "para mercado, transporte, lazer, imprevistos...",
      }),
    ),
    panel({ title: "O que as fixas dizem" }, insights(data.insights)),
    panel(
      {
        title: `Despesas fixas (${active.length})`,
        aside: 'quanto foi pago em cada mês · "por mês" = média dos últimos 3 meses com cobrança',
      },
      dataTable(
        [
          {
            title: "Despesa",
            render: (i) =>
              i.footer
                ? h("b", {}, "Total")
                : [
                    h("b", {}, i.name),
                    " ",
                    i.source === "você" ? pill("sua", "info") : null,
                    h(
                      "div",
                      { class: "fine" },
                      `${i.category} · ${i.payers.map((p) => p.name).join(" + ")} · ${i.origins.join(" / ")}`,
                    ),
                    ui.editing === i.id ? editor(i, data, act) : null,
                  ],
          },
          ...data.months.map((m, k) => ({
            title: monthShort(m),
            num: true,
            render: (i) => (i.history[k] ? compact(i.history[k]) : "–"),
            muted: (i) => !i.history[k],
          })),
          { title: "Por mês", num: true, strong: true, render: (i) => money(i.monthly) },
          { title: "Valor", render: (i) => (i.footer ? null : variation(i)) },
          {
            title: "",
            render: (i) =>
              i.footer
                ? null
                : h(
                    "span",
                    { style: "display:flex;gap:6px" },
                    button(ui.editing === i.id ? "Fechar" : "Ajustar", () => act.edit(i.id), { small: true }),
                    button("Não é fixa", () => act.hide(i, true), { small: true }),
                  ),
          },
        ],
        active,
        {
          emptyText: "Nenhuma despesa fixa encontrada ainda.",
          footer: {
            footer: true,
            monthly: data.fixed_month,
            history: data.months.map((_, k) => active.reduce((s, i) => s + (i.history[k] ?? 0), 0)),
          },
        },
      ),
      fine(
        'Cada coluna é o que foi pago naquele mês (no cartão, o mês da fatura). "–" = não teve cobrança. Entram pela categoria (Aluguel, Condomínio, Luz, Celular, Terapia, Academia, Streaming... da tela Categorias) ou porque se repetem todo mês.',
      ),
    ),
    h(
      "div",
      { class: "cols" },
      panel(
        { title: "Por categoria", aside: "por mês" },
        breakdown(
          data.by_category.map((g) => ({ label: `${g.label} (${g.count})`, value: g.value, color: color(g.label) })),
          money,
        ),
      ),
      panel(
        { title: "De onde sai", aside: "por mês" },
        rows(data.by_origin.map((g) => [`${g.label} · ${g.count} despesa(s)`, money(g.value)])),
      ),
    ),
    addPanel(data, ui, act),
    panel(
      { title: `Parcelas em andamento (${data.parcels.length})`, aside: "fixas até acabar" },
      dataTable(
        [
          { title: "Compra", render: (p) => [p.name, h("div", { class: "fine" }, p.origin)] },
          { title: "Parcela", num: true, render: (p) => `${p.current}/${p.total}` },
          { title: "Por mês", num: true, strong: true, render: (p) => money(p.amount) },
          { title: "Falta", num: true, render: (p) => money(p.remaining_total) },
          { title: "Última em", render: (p) => competence(p.ends), muted: () => true },
        ],
        data.parcels,
        { emptyText: "Nenhuma compra parcelada em andamento." },
      ),
    ),
    hidden.length
      ? disclosure(
          { title: `Marcadas como "não é fixa" (${hidden.length})` },
          dataTable(
            [
              { title: "Despesa", render: (i) => i.name },
              { title: "Por mês", num: true, render: (i) => money(i.monthly) },
              { title: "", render: (i) => button("Voltar a contar", () => act.hide(i, false), { small: true }) },
            ],
            hidden,
          ),
        )
      : null,
  );
}

/** Incluir: escolhe um pagador recente (Pix, débito, cobrança no cartão) e dá o nome da despesa. */
function addPanel(data, ui, act) {
  const search = h("input", {
    class: "search",
    type: "search",
    placeholder: "Buscar pagador (ex.: Netflix, aluguel)...",
    value: ui.filter,
  });
  const holder = h("div");
  const render = () => {
    ui.filter = search.value;
    const term = search.value.trim().toLowerCase();
    const list = data.candidates.filter(
      (c) => !term || c.name.toLowerCase().includes(term) || c.origin.toLowerCase().includes(term),
    );
    holder.replaceChildren(
      list.length
        ? dataTable(
            [
              {
                title: "Pagador",
                render: (c) => [
                  c.name,
                  h("div", { class: "fine" }, `${c.origin} · ${c.category} · última em ${dateBr(c.last_day)}`),
                ],
              },
              { title: "Meses", render: (c) => pill(`${c.months} de 3`, c.months >= 3 ? "ok" : "info") },
              { title: "Últimos 3 meses", num: true, render: (c) => money(c.total) },
              {
                title: "Incluir como",
                render: (c) => {
                  const [input, list2] = nameInput(data.names);
                  const add = button("Incluir", () => input.value.trim() && act.group(c, input.value.trim()), {
                    small: true,
                  });
                  input.addEventListener("keydown", (e) => e.key === "Enter" && add.click());
                  return h("span", { style: "display:flex;gap:6px;align-items:center" }, input, list2, add);
                },
              },
            ],
            list.slice(0, 30),
          )
        : empty("Nada encontrado."),
      list.length > 30 ? fine(`Mostrando 30 de ${list.length}. Use a busca.`) : null,
    );
  };
  search.addEventListener("input", render);
  render();
  return disclosure(
    {
      title: "Incluir despesa fixa",
      aside: "faltou alguma? escolha o pagador e dê o nome (use um nome que já existe para juntar)",
    },
    h("div", { class: "stack", style: "gap:8px" }, search, holder),
  );
}
