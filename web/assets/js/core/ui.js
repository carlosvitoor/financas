/**
 * Componentes do design system. As telas montam a interface só com estas funções,
 * para todas seguirem a mesma estrutura:
 *   pageHead -> alerts -> tiles -> panels -> disclosures
 */
import { clear, h } from "./dom.js";

// ---- estrutura da página -------------------------------------------------------------

/** Cabeçalho padrão: sobretítulo, título, subtítulo e ações à direita. */
export const pageHead = ({ eyebrow, title, sub, actions = [] }) =>
  h(
    "header",
    { class: "page-head" },
    h(
      "div",
      {},
      eyebrow && h("div", { class: "eyebrow" }, eyebrow),
      title && h("h1", {}, title),
      sub && h("p", { class: "page-sub" }, sub),
    ),
    actions.length ? h("div", { class: "actions" }, ...actions) : null,
  );

/** Conteúdo da página com espaçamento vertical padrão entre blocos. */
export const page = (...children) => h("div", { class: "page" }, ...children);

/** Texto "Atualizado às 07:41". */
export const stamp = () => h("span", { class: "stamp" }, `Atualizado às ${new Date().toTimeString().slice(0, 5)}`);

/** Placeholder enquanto a primeira resposta não chega. */
export const loading = () =>
  h(
    "div",
    { class: "skeleton", "aria-busy": "true" },
    h("div", { style: "height:64px" }),
    h("div", { style: "height:96px" }),
    h("div", { style: "height:280px" }),
  );

/**
 * Ciclo padrão de tela: carrega, desenha, atualiza a cada minuto e ao voltar para a aba.
 * load() -> dados; draw(dados) -> Node. Devolve { refresh, dispose }.
 * Telas com formulário usam auto: false, para não apagar o que está sendo digitado.
 */
export function screen(root, { load, draw, everyMs = 60_000, auto = true }) {
  const view = h("div");
  root.append(view);
  view.append(loading());
  let busy = false;
  async function refresh(data) {
    if (busy && !data) return;
    busy = true;
    try {
      clear(view).append(draw(data ?? (await load())));
    } catch (error) {
      clear(view).append(page(alert(error.message, "error")));
    } finally {
      busy = false;
    }
  }
  const onVisible = () => !document.hidden && refresh();
  if (auto) document.addEventListener("visibilitychange", onVisible);
  const timer = auto && everyMs ? setInterval(refresh, everyMs) : null;
  return {
    refresh,
    dispose() {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    },
  };
}

// ---- ações ---------------------------------------------------------------------------

/** Botão: variant "primary" para a ação principal da tela. */
export const button = (label, onClick, { variant, type = "button", small = false } = {}) =>
  h(
    "button",
    { type, class: [variant && `btn--${variant}`, small && "btn--small"].filter(Boolean).join(" "), onclick: onClick },
    label,
  );

/** Controle segmentado: options [{ value, label }]. */
export const segmented = (options, current, onChange) =>
  h(
    "div",
    { class: "seg", role: "group" },
    ...options.map((o) =>
      h(
        "button",
        {
          type: "button",
          "aria-pressed": String(o.value === current),
          onclick: () => o.value !== current && onChange(o.value),
        },
        o.label,
      ),
    ),
  );

/** Abas da página (seções da mesma tela): options [{ value, label, count? }]. */
export const tabs = (options, current, onChange) =>
  h(
    "div",
    { class: "tabs", role: "tablist" },
    ...options.map((o) =>
      h(
        "button",
        {
          type: "button",
          role: "tab",
          "aria-selected": String(o.value === current),
          onclick: () => o.value !== current && onChange(o.value),
        },
        o.label,
        o.count != null ? h("span", { class: "tab-count" }, String(o.count)) : null,
      ),
    ),
  );

// ---- formulários ---------------------------------------------------------------------

/** Campo com rótulo. `input` é o elemento (input/select); hint aparece embaixo. */
export const field = (label, input, { hint, wide = false } = {}) =>
  h(
    "label",
    { class: `field${wide ? " field--wide" : ""}` },
    label,
    input,
    hint ? h("span", { class: "field-hint" }, hint) : null,
  );

/** Grade de campos + linha de ações. */
export const formGrid = (fields, actions, preview) =>
  h(
    "div",
    {},
    h("div", { class: "form-grid" }, ...fields),
    preview ?? null,
    h("div", { class: "form-actions" }, ...actions),
  );

/** Caixa de resumo do que vai ser salvo (ex.: custo e lucro calculados). */
export const preview = () => h("div", { class: "form-preview", "aria-live": "polite" });

// ---- mensagens -----------------------------------------------------------------------

/** Alerta: variant "info" (padrão), "warn", "error" ou "ok". */
export const alert = (message, variant = "info") =>
  h(
    "div",
    { class: `alert${variant === "info" ? "" : ` alert--${variant}`}`, role: variant === "error" ? "alert" : "status" },
    h("div", {}, message),
  );

/** Grupo de alertas (some quando vazio). */
export const alerts = (...items) => h("div", { class: "alerts" }, ...items.flat());

/** Compatibilidade: aviso simples. */
export const notice = (message) => alert(message, "warn");

export const empty = (text) => h("p", { class: "empty" }, text);

export const fine = (text) => h("p", { class: "fine" }, text);

// ---- blocos --------------------------------------------------------------------------

/** KPI: rótulo, valor e rodapé. variant "hero" para o número principal da tela. */
export const tile = ({ label, value, foot, variant, extra }) =>
  h(
    "div",
    { class: `tile${variant ? ` tile--${variant}` : ""}` },
    h("div", { class: "tile-label" }, label),
    h("div", { class: "tile-value" }, value),
    extra,
    foot && h("div", { class: "tile-foot" }, foot),
  );

export const tiles = (...items) => h("div", { class: "tiles" }, ...items);

/** Painel com título, texto/controle à direita e nota de rodapé opcional. */
export const panel = ({ title, aside, foot, variant }, ...content) =>
  h(
    "section",
    { class: `panel${variant ? ` panel--${variant}` : ""}` },
    h("div", { class: "panel-head" }, h("h2", {}, title), aside && h("div", { class: "panel-aside" }, aside)),
    ...content,
    foot && h("p", { class: "panel-foot" }, foot),
  );

/**
 * Painel recolhível. `content` pode ser Node(s) ou uma função async que devolve Node:
 * nesse caso carrega só ao abrir (e recarrega a cada abertura se reload=true).
 */
export function disclosure({ title, aside, reload = false }, content) {
  const body = h("div");
  const details = h(
    "details",
    { class: "panel" },
    h("summary", {}, title, aside && h("span", { class: "panel-aside" }, aside)),
    body,
  );
  if (typeof content !== "function") {
    body.append(...[content].flat());
    return details;
  }
  let loaded = false;
  details.addEventListener("toggle", async () => {
    if (!details.open || (loaded && !reload)) return;
    clear(body).append(empty("Carregando..."));
    try {
      clear(body).append(await content());
      loaded = true;
    } catch (error) {
      clear(body).append(alert(error.message, "error"));
    }
  });
  return details;
}

/**
 * Tabela de dados.
 * columns: [{ title, render(row), num?: bool (alinha à direita), strong?, muted?(row) }]
 * footer: linha de total opcional (um objeto como as linhas, renderizado com as mesmas colunas).
 */
export function dataTable(columns, rows, { emptyText = "Nada a mostrar.", footer } = {}) {
  if (!rows.length) return empty(emptyText);
  const cls = (c, row) => [c.num && "num", c.strong && "strong", c.muted?.(row) && "muted"].filter(Boolean).join(" ");
  return h(
    "div",
    { class: "table-wrap" },
    h(
      "table",
      { class: "dt" },
      h("thead", {}, h("tr", {}, ...columns.map((c) => h("th", { class: c.num ? "num" : "" }, c.title)))),
      h(
        "tbody",
        {},
        ...rows.map((row) => h("tr", {}, ...columns.map((c) => h("td", { class: cls(c, row) }, c.render(row))))),
      ),
      footer
        ? h("tfoot", {}, h("tr", {}, ...columns.map((c) => h("td", { class: c.num ? "num" : "" }, c.render(footer)))))
        : null,
    ),
  );
}

// ---- elementos -----------------------------------------------------------------------

/** Cor da categoria como variável CSS. */
export const catColor = (id) => `--c: var(--cat-${id})`;

/** Ponto de cor: pela categoria (`id`) ou por uma cor explícita. */
export const dot = (id, color) => h("i", { class: "dot", style: color ? `--c:${color}` : catColor(id) });

/** Insight: leitura curta com tom ("warn" | "info" | "ok"), título e detalhe. */
export const insight = ({ tone = "info", title, detail }) =>
  h(
    "li",
    { class: `insight insight--${tone}` },
    h("div", { class: "insight-title" }, title),
    detail ? h("div", { class: "insight-detail" }, detail) : null,
  );

export const insights = (items) => h("ul", { class: "insights" }, ...items.map(insight));

export const chip = (id, label, { ghost = false, color } = {}) =>
  h(
    "span",
    { class: "chip" },
    h("i", { class: `dot${ghost ? " dot--ghost" : ""}`, style: color ? `--c:${color}` : catColor(id) }),
    label,
  );

export const chips = (...items) => h("div", { class: "chips" }, ...items.flat());

/** Etiqueta: variant "projected" (previsto), "ok", "info", "warn" ou nenhuma. */
export const pill = (text, variant) => h("span", { class: `pill${variant ? ` pill--${variant}` : ""}` }, text);

/** Etiquetas padrão de origem do valor. */
export const projectedPill = () => pill("previsto", "projected");
export const realPill = () => pill("holerite", "ok");

/** Barra de progresso: parts [{ value, id?, ghost? }] sobre `total`. */
export function progress(parts, total, { split = false } = {}) {
  const safe = total > 0 ? total : 1;
  return h(
    "div",
    { class: `progress${split ? " progress--split" : ""}`, role: "img" },
    ...parts
      .filter((p) => p.value > 0)
      .map((p) =>
        h("span", {
          class: p.ghost ? "ghost" : "",
          style: `width:${(p.value / safe) * 100}%;${p.color ? `--c:${p.color}` : p.id ? catColor(p.id) : ""}`,
        }),
      ),
  );
}

/**
 * Composição de um total por categoria: barra dividida + legenda com valor e %.
 * items: [{ id, label, value, href?, color? }]; format: valor -> texto.
 */
export function breakdown(items, format) {
  const shown = items.filter((i) => i.value > 0);
  const total = shown.reduce((s, i) => s + i.value, 0);
  return h(
    "div",
    {},
    progress(
      shown.map((i) => ({ value: i.value, id: i.id, color: i.color })),
      total,
      { split: true },
    ),
    h(
      "ul",
      { class: "legend-list" },
      ...shown.map((i) =>
        h(
          "li",
          {},
          dot(i.id, i.color),
          i.href ? h("a", { href: i.href, class: "plain-link" }, i.label) : i.label,
          h("b", { class: "num" }, format(i.value)),
          h("span", { class: "pct" }, `${Math.round((i.value / (total || 1)) * 100)}%`),
        ),
      ),
    ),
  );
}

/** Lista "rótulo ...... valor". items: [[label, value]] */
export const rows = (items) =>
  h("ul", { class: "rows" }, ...items.map(([label, value]) => h("li", {}, h("span", {}, label), h("b", {}, value))));

// ---- seleção ---------------------------------------------------------------------------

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

// ---- controles compartilhados ------------------------------------------------------------

/** Linha de controles lado a lado (campo + botão, filtros...), com espaço e alinhamento padrão. */
export const inline = (...children) => h("div", { class: "inline" }, ...children.flat());

/**
 * Campo de valor em reais (aceita "1.234,56"). Enter chama onEnter.
 * size: "md" (padrão, 9rem) | "sm" (5rem, para porcentagem e números curtos).
 */
export function moneyInput({ value = null, placeholder = "0,00", label, size = "md", onEnter } = {}) {
  const input = h("input", {
    class: `input--${size}`,
    type: "text",
    inputmode: "decimal",
    placeholder,
    value: value == null ? "" : String(value).replace(".", ","),
    "aria-label": label ?? placeholder,
  });
  if (onEnter) input.addEventListener("keydown", (e) => e.key === "Enter" && onEnter(input.value.trim()));
  return input;
}

/**
 * Barra fixa ‹ mês › Hoje: fica sempre no mesmo lugar ao passar de um mês para o outro.
 * months: ["AAAA-MM", ...]; label(mês) -> texto; home: o mês de "Hoje".
 */
export function monthNav({ months, month, home, label, onGo }) {
  const i = months.indexOf(month);
  const prev = button("‹", () => onGo(months[i - 1]), { small: true });
  const next = button("›", () => onGo(months[i + 1]), { small: true });
  const today = button("Hoje", () => onGo(home), { small: true });
  prev.disabled = i <= 0;
  next.disabled = i < 0 || i >= months.length - 1;
  today.disabled = month === home || !months.includes(home);
  prev.setAttribute("aria-label", "Mês anterior");
  next.setAttribute("aria-label", "Próximo mês");
  return h("div", { class: "month-nav" }, prev, h("b", { class: "month-nav-label" }, label(month)), next, today);
}

/**
 * Botão que pede confirmação na própria tela (sem caixa do navegador):
 * o clique troca o botão por "pergunta? Sim / Não".
 */
export function confirmButton(label, question, onConfirm, { small = true } = {}) {
  const holder = h("span", { class: "confirm" });
  const ask = () => {
    const yes = button("Sim", () => onConfirm(), { small: true, variant: "danger" });
    const no = button("Não", () => holder.replaceChildren(start), { small: true });
    holder.replaceChildren(h("span", { class: "confirm-question" }, question), yes, no);
    no.focus();
  };
  const start = button(label, ask, { small });
  holder.append(start);
  return holder;
}

/**
 * Campo de texto que aparece no lugar, com Salvar (ex.: nome de uma categoria nova).
 * Substitui window.prompt; Esc cancela e volta ao elemento de antes.
 */
export function inlinePrompt(replacing, { placeholder, onSave, onCancel }) {
  const input = h("input", { type: "text", placeholder, "aria-label": placeholder });
  const save = button("Salvar", () => input.value.trim() && onSave(input.value.trim()), { small: true });
  const box = inline(input, save);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") save.click();
    if (e.key === "Escape") {
      box.replaceWith(replacing);
      onCancel?.();
    }
  });
  replacing.replaceWith(box);
  input.focus();
  return box;
}

/**
 * Respostas guardadas por chave (mês, filtro...): trocar de mês não espera o servidor nem pisca.
 * fetch(chave) -> Promise. Uma falha não fica guardada. clear() depois de salvar algo.
 */
export function cached(fetch) {
  const store = new Map();
  return {
    get(key) {
      if (!store.has(key)) {
        const request = fetch(key);
        request.catch(() => store.delete(key));
        store.set(key, request);
      }
      return store.get(key);
    },
    warm(key) {
      this.get(key).catch(() => {});
    },
    clear: () => store.clear(),
  };
}

/**
 * Lista simples (no lugar de tabela): uma linha por item, com nome, detalhe pequeno, valor e ações.
 * items: [{ title, sub?, value?, tag?, actions?: [nós], extra?: nó (abre embaixo da linha) }]
 */
function listRow(i) {
  const title = h("div", { class: "list-title" }, i.title, i.tag ? " " : null, i.tag);
  const main = h("div", { class: "list-main" }, title, i.sub ? h("div", { class: "list-sub" }, i.sub) : null);
  const actions = i.actions?.length ? h("div", { class: "list-actions" }, ...i.actions) : null;
  const value = i.value == null ? null : h("b", { class: "list-value num" }, i.value);
  const extra = i.extra ? h("div", { class: "list-extra" }, i.extra) : null;
  return h("div", { class: "list-row" }, main, actions, value, extra);
}

export const list = (items, { emptyText = "Nada a mostrar." } = {}) =>
  items.length ? h("div", { class: "list" }, ...items.map(listRow)) : empty(emptyText);
