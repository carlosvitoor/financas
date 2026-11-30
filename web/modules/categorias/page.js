/**
 * Visão geral · Categorias: a lista única (grupo → categoria) usada pelo extrato e pelos cartões.
 * Aqui você classifica o que falta, cria categorias e ensina palavras-chave (ex.: "TOP" → Metrô).
 * Links diretos: #/categorias/lista
 */
import { h } from "/assets/js/core/dom.js";
import { compact, money, percent } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  dataTable,
  disclosure,
  empty,
  fine,
  page,
  pageHead,
  panel,
  pill,
  rows,
  screen,
  stamp,
  tabs,
  tile,
  tiles,
} from "/assets/js/core/ui.js";

const API = "/api/categorias";

export async function mount(root, { get, post, path = [] }) {
  const ui = { section: path[0] === "lista" ? "lista" : "classificar", side: "saida", messages: [], filter: "" };
  const view = screen(root, { load: () => get(`${API}/resumo`), draw: (data) => draw(data, ui, act), auto: false });
  const run = async (call) => {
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
    set(patch) {
      Object.assign(ui, patch);
      view.refresh();
    },
    classify: (p, category) =>
      run(() => post(`${API}/classificar`, { source: p.source, key: p.key, direction: p.direction, category })),
    save: (body) => run(() => post(`${API}/categoria`, body)),
    words: (name, words) => run(() => post(`${API}/palavras`, { name, words })),
  };
  await view.refresh();
  return view;
}

/** Lista de categorias agrupada (optgroup), com "+ Nova categoria..." no fim. */
export function groupedSelect(
  groups,
  current,
  onChange,
  { placeholder = "Escolher...", allowNew = true, extra = [] } = {},
) {
  const select = h(
    "select",
    {},
    h("option", { value: "" }, placeholder),
    ...extra.map(([value, label]) => h("option", { value, selected: value === current }, label)),
    ...groups.map((g) =>
      h(
        "optgroup",
        { label: g.group },
        ...g.categories.map((c) => h("option", { value: c, selected: c === current }, c)),
      ),
    ),
    allowNew ? h("option", { value: "__nova__" }, "+ Nova categoria...") : null,
  );
  select.addEventListener("change", () => onChange(select.value));
  return select;
}

function newCategoryForm(data, act, direction, preset = {}) {
  const groups = (direction === "entrada" ? data.entrada_groups : data.saida_groups).map((g) => g.group);
  const listId = `grupos-${direction}`;
  const name = h("input", {
    class: "cell-input",
    type: "text",
    placeholder: "Nome (ex.: Barbearia)",
    value: preset.name ?? "",
  });
  const group = h("input", {
    class: "cell-input",
    type: "text",
    list: listId,
    placeholder: "Grupo (ex.: Cuidados pessoais)",
    value: preset.group ?? "",
  });
  const words = h("input", {
    class: "cell-input",
    type: "text",
    placeholder: "Palavras-chave, separadas por vírgula (opcional)",
    value: preset.words ?? "",
  });
  const save = button(
    "Criar categoria",
    () => {
      if (!name.value.trim() || !group.value.trim()) return;
      act.save({
        name: name.value.trim(),
        group: group.value.trim(),
        direction,
        words: words.value
          .split(",")
          .map((w) => w.trim())
          .filter(Boolean),
      });
    },
    { variant: "primary", small: true },
  );
  return h(
    "div",
    { style: "display:flex;gap:8px;flex-wrap:wrap;align-items:center" },
    name,
    group,
    h("datalist", { id: listId }, ...groups.map((g) => h("option", { value: g }))),
    words,
    save,
  );
}

function pendingTable(list, data, act) {
  return dataTable(
    [
      {
        title: "Nome",
        render: (p) => [
          p.name,
          h("div", { class: "fine" }, `${p.origin} · ${p.count} lançamento(s) · hoje: ${p.category}`),
        ],
      },
      { title: "No ano", num: true, strong: true, render: (p) => money(p.total) },
      {
        title: "Categoria",
        render: (p) => {
          const holder = h("span");
          const groups = p.direction === "entrada" ? data.entrada_groups : data.saida_groups;
          holder.append(
            groupedSelect(groups, "", (value) => {
              if (value === "__nova__") {
                holder.replaceChildren(newCategoryForm(data, act, p.direction));
                return;
              }
              if (value) act.classify(p, value);
            }),
          );
          return holder;
        },
      },
    ],
    list,
    { emptyText: "Nada pendente aqui." },
  );
}

function classifySection(data, ui, act) {
  const out = data.pending.filter((p) => p.direction === "saida");
  const ins = data.pending.filter((p) => p.direction === "entrada");
  const search = h("input", { class: "search", type: "search", placeholder: "Buscar nome...", value: ui.filter });
  const holder = h("div");
  const render = () => {
    ui.filter = search.value;
    const term = search.value.trim().toLowerCase();
    const list = (ui.side === "saida" ? out : ins).filter((p) => !term || p.name.toLowerCase().includes(term));
    holder.replaceChildren(
      pendingTable(list.slice(0, 60), data, act),
      list.length > 60 ? fine(`Mostrando 60 de ${list.length}. Use a busca.`) : null,
    );
  };
  search.addEventListener("input", render);
  render();
  return page(
    panel(
      {
        title: "A classificar",
        aside: h(
          "span",
          { style: "display:flex;gap:8px;flex-wrap:wrap;align-items:center" },
          button(`Saídas (${out.length})`, () => act.set({ side: "saida" }), {
            small: true,
            variant: ui.side === "saida" ? "primary" : undefined,
          }),
          button(`Entradas (${ins.length})`, () => act.set({ side: "entrada" }), {
            small: true,
            variant: ui.side === "entrada" ? "primary" : undefined,
          }),
          search,
        ),
      },
      holder,
      fine(
        'Saídas: "Sem categoria" e "Pix para pessoas" que você ainda não olhou. Entradas: Pix recebidos sem categoria. A escolha vale para todos os lançamentos daquele nome, no extrato ou no cartão.',
      ),
    ),
  );
}

function wordsEditor(c, act) {
  const input = h("input", {
    class: "cell-input",
    type: "text",
    value: c.words.join(", "),
    placeholder: "ex.: TOP, BILHETE",
  });
  const save = button(
    "Salvar",
    () =>
      act.words(
        c.name,
        input.value
          .split(",")
          .map((w) => w.trim())
          .filter(Boolean),
      ),
    { small: true },
  );
  input.addEventListener("keydown", (e) => e.key === "Enter" && save.click());
  return h("span", { style: "display:flex;gap:6px;align-items:center" }, input, save);
}

function listSection(data, ui, act) {
  const groups = data.groups.filter((g) => g.direction === ui.side);
  return page(
    h(
      "div",
      { style: "display:flex;gap:8px" },
      button("Saídas", () => act.set({ side: "saida" }), {
        small: true,
        variant: ui.side === "saida" ? "primary" : undefined,
      }),
      button("Entradas", () => act.set({ side: "entrada" }), {
        small: true,
        variant: ui.side === "entrada" ? "primary" : undefined,
      }),
    ),
    panel(
      { title: "Nova categoria", aside: "use um grupo que já existe ou crie um novo" },
      newCategoryForm(data, act, ui.side),
    ),
    ...groups.map((g) =>
      disclosure(
        { title: h("span", {}, h("b", {}, g.group), ` · ${g.categories.length} categoria(s)`), aside: money(g.total) },
        dataTable(
          [
            {
              title: "Categoria",
              render: (c) => [
                c.name,
                " ",
                c.custom ? pill("sua", "info") : null,
                h("div", { class: "fine" }, c.examples.length ? `ex.: ${c.examples.join(", ")}` : "nada este ano"),
              ],
            },
            { title: "No ano", num: true, strong: true, render: (c) => (c.total ? money(c.total) : "-") },
            { title: "Vezes", num: true, render: (c) => c.count || "-", muted: () => true },
            {
              title: "Reconhece sozinha",
              render: (c) =>
                c.automatic
                  ? pill("sim", "ok")
                  : c.words.length
                    ? pill("pelas suas palavras", "info")
                    : pill("só manual", undefined),
            },
            { title: "Suas palavras-chave", render: (c) => wordsEditor(c, act) },
          ],
          g.categories,
        ),
      ),
    ),
    fine(
      'Palavra-chave: um nome que, aparecendo no lançamento (extrato ou cartão), já define a categoria. Vale como palavra inteira: "TOP" não pega "LAPTOP".',
    ),
  );
}

function draw(data, ui, act) {
  const out = data.groups.filter((g) => g.direction === "saida");
  const pendingOut = data.pending.filter((p) => p.direction === "saida");
  const pendingValue = pendingOut.reduce((s, p) => s + p.total, 0);
  return page(
    pageHead({
      eyebrow: "Visão geral",
      title: "Categorias",
      sub: `Uma lista só, para o extrato da conta e os cartões · ${data.year}`,
      actions: [stamp(), button("Atualizar", act.refresh)],
    }),
    alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn"))),
    tiles(
      tile({
        label: "Saídas classificadas",
        value: data.classified_share != null ? percent(data.classified_share) : "-",
        variant: "hero",
        foot: "do valor gasto no ano tem categoria de verdade",
      }),
      tile({ label: "Falta classificar", value: money(pendingValue), foot: `${pendingOut.length} nome(s) em saídas` }),
      tile({
        label: "Grupos",
        value: String(out.length),
        foot: `${out.reduce((s, g) => s + g.categories.length, 0)} categorias de saída`,
      }),
      tile({
        label: "Maior grupo",
        value: out.length ? [...out].sort((a, b) => b.total - a.total)[0].group : "-",
        foot: out.length ? compact([...out].sort((a, b) => b.total - a.total)[0].total) : "",
      }),
    ),
    tabs(
      [
        { value: "classificar", label: "A classificar", count: data.pending.length || null },
        { value: "lista", label: "Grupos e categorias" },
      ],
      ui.section,
      (section) => act.set({ section, messages: [] }),
    ),
    ui.section === "classificar" ? classifySection(data, ui, act) : listSection(data, ui, act),
    disclosure(
      { title: "Como funciona" },
      rows([
        ["Uma lista só", "as mesmas categorias valem para o extrato e para os dois cartões"],
        ["Dois níveis", "grupo (Locomoção) → categoria (Uber, 99, Metrô...); as telas somam por grupo"],
        ["Ordem", "sua escolha para um nome > suas palavras-chave > reconhecimento automático > categoria do banco"],
        ["Onde muda", "Entradas x Saídas, Conta corrente, Cartões e Onde economizar usam esta lista na hora"],
      ]),
    ),
    !data.groups.length ? empty("Sem dados.") : null,
  );
}
