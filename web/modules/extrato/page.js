/**
 * Visão geral · Extrato explicado: todo o dinheiro da conta dividido por assunto, cada um com a tela que
 * o detalha e a conferência com a própria fonte. Fecha com o saldo do banco.
 */
import { h } from "/assets/js/core/dom.js";
import { compact, competence, dateBr, money, percent } from "/assets/js/core/format.js";
import {
  alert,
  alerts,
  button,
  dataTable,
  empty,
  fine,
  page,
  pageHead,
  panel,
  pill,
  progress,
  screen,
  stamp,
  tile,
  tiles,
} from "/assets/js/core/ui.js";
import { groupedSelect } from "/modules/categorias/page.js";

const API = "/api/extrato";

export async function mount(root, { get, post }) {
  const ui = { year: null, month: null, messages: [] };
  const view = screen(root, {
    load: () => {
      const q = new URLSearchParams();
      if (ui.year) q.set("ano", ui.year);
      if (ui.month) q.set("mes", ui.month);
      return get(`${API}/resumo${q.size ? `?${q}` : ""}`);
    },
    draw: (data) => {
      ui.year = data.year;
      return draw(data, ui, act);
    },
    auto: false,
  });
  const act = {
    refresh: () => view.refresh(),
    set(patch) {
      Object.assign(ui, patch);
      view.refresh();
    },
    async classify(p, category) {
      try {
        await post("/api/categorias/classificar", { source: "conta", key: p.key, direction: p.direction, category });
        ui.messages = [alert(`${p.name}: agora em "${category}".`, "ok")];
      } catch (error) {
        ui.messages = [alert(error.message, "error")];
      }
      await view.refresh();
    },
  };
  await view.refresh();
  return view;
}

const UNEXPLAINED = "Sem explicação";

function checkPill(r) {
  if (r.check === "bate") return pill("bate", "ok");
  if (r.check === "perto") return pill("perto", "info");
  if (r.label === UNEXPLAINED) return pill("classificar", "warn");
  return null;
}

function subjectsPanel(title, rows, total, color) {
  return panel(
    { title, aside: money(total) },
    progress(
      rows.map((r) => ({ value: r.total, color: r.label === UNEXPLAINED ? "var(--warn)" : color })),
      total,
      { split: true },
    ),
    dataTable(
      [
        {
          title: "Assunto",
          render: (r) => [
            h("a", { href: r.href, class: "plain-link" }, h("b", {}, r.label)),
            " ",
            checkPill(r),
            h(
              "div",
              { class: "fine", title: r.check_detail },
              r.details.map(([n, v]) => `${n} ${compact(v)}`).join(" · "),
            ),
          ],
        },
        { title: "Valor", num: true, strong: true, render: (r) => money(r.total) },
        { title: "%", num: true, render: (r) => percent(r.share), muted: () => true },
      ],
      rows,
      { emptyText: "Nada no período." },
    ),
  );
}

function draw(data, ui, act) {
  const monthSelect = h(
    "select",
    { class: "search", "aria-label": "Período" },
    h("option", { value: "" }, `Ano de ${data.year} inteiro`),
    ...data.months_available.map((m) => h("option", { value: m, selected: m === data.month }, competence(m))),
  );
  monthSelect.addEventListener("change", () => act.set({ month: monthSelect.value || null }));
  const period = data.month ? competence(data.month) : String(data.year);
  const checks = [...data.entradas, ...data.saidas].filter((r) => r.check);
  return page(
    pageHead({
      eyebrow: "Visão geral",
      title: "Extrato explicado",
      sub: "Todo o dinheiro que passou pela conta, por assunto · o extrato é a fonte principal",
      actions: [monthSelect, stamp(), button("Atualizar", act.refresh)],
    }),
    alerts(...ui.messages, ...data.problems.map((p) => alert(p, "warn"))),
    tiles(
      tile({
        label: `Explicado em ${period}`,
        value: data.explained_share != null ? percent(data.explained_share) : "-",
        variant: "hero",
        foot: `${money(data.unexplained)} ainda sem explicação`,
      }),
      tile({
        label: "Entrou",
        value: h("span", { class: "pos" }, money(data.entrou)),
        foot: `${data.entradas.length} assunto(s)`,
      }),
      tile({
        label: "Saiu",
        value: h("span", { class: "loss" }, money(data.saiu)),
        foot: `${data.saidas.length} assunto(s)`,
      }),
      tile({
        label: "Saldo",
        value: data.closing != null ? money(data.closing) : "-",
        foot:
          data.opening != null
            ? `${money(data.opening)} em ${dateBr(data.opening_day)} → ${dateBr(data.closing_day)}`
            : "",
        extra:
          data.balance_ok == null
            ? null
            : pill(
                data.balance_ok ? "fecha com o banco" : "não fecha: veja os avisos",
                data.balance_ok ? "ok" : "warn",
              ),
      }),
    ),
    h(
      "div",
      { class: "cols" },
      subjectsPanel("De onde veio", data.entradas, data.entrou, "var(--ok)"),
      subjectsPanel("Para onde foi", data.saidas, data.saiu, "var(--danger)"),
    ),
    checks.length
      ? panel(
          { title: "Conferido com a fonte", aside: "no ano" },
          dataTable(
            [
              {
                title: "Assunto",
                render: (r) => [h("a", { href: r.href, class: "plain-link" }, r.label), " ", checkPill(r)],
              },
              { title: "Como", render: (r) => h("span", { class: "fine" }, r.check_detail) },
            ],
            checks,
          ),
        )
      : null,
    pendingPanel(data, act),
    data.month
      ? null
      : panel(
          { title: "Mês a mês", aside: "clique no mês para abrir" },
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
                        act.set({ month: m.month });
                      },
                    },
                    competence(m.month),
                  ),
              },
              { title: "Entrou", num: true, render: (m) => h("span", { class: "pos" }, money(m.entrou)) },
              { title: "Saiu", num: true, render: (m) => money(m.saiu) },
              {
                title: "Sem explicação",
                num: true,
                render: (m) => (m.unexplained ? money(m.unexplained) : "-"),
                muted: (m) => !m.unexplained,
              },
              {
                title: "Explicado",
                num: true,
                strong: true,
                render: (m) => (m.explained_share != null ? percent(m.explained_share) : "-"),
              },
            ],
            [...data.months].reverse(),
          ),
        ),
    fine(
      'Cada assunto abre a tela que o detalha. "bate" = conferido com a fonte (holerites); "perto" = há diferença de mês (fatura paga antes ou depois). O saldo fecha quando saldo inicial + entrou − saiu = saldo do banco.',
    ),
  );
}

function pendingPanel(data, act) {
  return panel(
    {
      title: `Sem explicação (${data.pending.length})`,
      aside: data.pending.length ? `${money(data.unexplained)} · escolha o assunto de cada um` : "",
    },
    data.pending.length
      ? dataTable(
          [
            {
              title: "Nome",
              render: (p) => [
                p.name,
                h(
                  "div",
                  { class: "fine" },
                  `${p.direction === "saida" ? "saiu" : "entrou"} · ${p.count} vez(es) · último em ${dateBr(p.last_day)} · hoje: ${p.category}`,
                ),
              ],
            },
            { title: "Valor", num: true, strong: true, render: (p) => money(p.total) },
            {
              title: "É sobre",
              render: (p) =>
                groupedSelect(
                  p.direction === "saida" ? data.saida_groups : data.entrada_groups,
                  "",
                  (value) => {
                    if (value === "__nova__") {
                      location.hash = "#/categorias/lista";
                      return;
                    }
                    if (value) act.classify(p, value);
                  },
                  { placeholder: "Escolher..." },
                ),
            },
          ],
          data.pending.slice(0, 50),
        )
      : empty("Tudo explicado neste período."),
    data.pending.length > 50 ? fine(`Mostrando 50 de ${data.pending.length}, do maior para o menor.`) : null,
  );
}
