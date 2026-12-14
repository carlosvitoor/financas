/**
 * Saídas · Despesas fixas: o que sai todo mês, por despesa (Aluguel, Condomínio, Terapia...), juntando
 * conta corrente e cartões. Você ajusta: junta pagadores, renomeia, inclui ou tira.
 */
import { h } from "/assets/js/core/dom.js";
import { cleanName, compact, competence, dateBr, money } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  dataTable,
  disclosure,
  empty,
  fine,
  list,
  page,
  pageHead,
  panel,
  pill,
  screen,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/fixas";
const _PALETTE = [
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
const _EXTRA = ["var(--danger)", "var(--info)", "var(--warn)", "var(--cat-plr)", "var(--cat-13)"];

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
    { class: "stack stack--tight gap-top" },
    h("div", { class: "inline" }, input, list, save),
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
  const active = data.items.filter((i) => !i.hidden).sort((a, b) => b.monthly - a.monthly);
  const hidden = data.items.filter((i) => i.hidden);
  return page(
    pageHead({ title: "Fixas e assinaturas", sub: "O que sai todo mês · parcelas à parte, porque acabam" }),
    alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn"))),
    tiles(
      tile({
        label: "Fixas por mês",
        value: money(data.fixed_month),
        variant: "hero",
        foot: `${active.length} despesas`,
      }),
      tile({ label: "Parcelas por mês", value: money(data.parcels_month), foot: `${data.parcels.length} compras` }),
    ),
    panel(
      { title: "Todo mês" },
      list(
        active.map((i) => ({
          title: i.name,
          tag:
            i.low != null && i.high != null && i.low !== i.high
              ? pill(`varia ${compact(i.low)}–${compact(i.high)}`, "info")
              : null,
          sub: `${i.category} · ${i.origins.join(" / ")}`,
          value: money(i.monthly),
          actions: [
            button(ui.editing === i.id ? "Fechar" : "Ajustar", () => act.edit(i.id), { small: true }),
            button("Não é fixa", () => act.hide(i, true), { small: true }),
          ],
          extra: ui.editing === i.id ? editor(i, data, act) : null,
        })),
        { emptyText: "Nenhuma despesa fixa encontrada ainda." },
      ),
    ),
    benefitPanel(data),
    panel(
      { title: "Parcelas", aside: `${money(data.parcels_month)} por mês` },
      list(
        data.parcels.map((p) => ({
          title: cleanName(p.name),
          sub: `${p.current} de ${p.total} · ${p.origin} · última em ${competence(p.ends).toLowerCase()}`,
          value: money(p.amount),
        })),
        { emptyText: "Nenhuma compra parcelada em andamento." },
      ),
    ),
    addPanel(data, ui, act),
    hidden.length
      ? disclosure(
          { title: `Marcadas como "não é fixa" (${hidden.length})` },
          list(
            hidden.map((i) => ({
              title: i.name,
              value: money(i.monthly),
              actions: [button("Voltar a contar", () => act.hide(i, false), { small: true })],
            })),
          ),
        )
      : null,
  );
}

/** Pagas com o cartão de benefícios: não saem da conta, então ficam fora dos totais acima. */
function benefitPanel(data) {
  if (!data.benefit_items.length) return null;
  return panel(
    { title: "Pagas com o cartão de benefícios", aside: "fora dos totais: não saem da conta" },
    list(
      data.benefit_items.map((f) => ({
        title: f.name,
        sub: `${f.category} · ${f.every > 1 ? `a cada ${f.every} meses` : f.next_due ? `próximo ${dateBr(f.next_due)}` : "todo mês"}`,
        value: money(f.monthly),
      })),
    ),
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
                  return h("span", { class: "inline" }, input, list2, add);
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
    h("div", { class: "stack stack--tight" }, search, holder),
  );
}
