/**
 * Casca da aplicação: monta o menu lateral (agrupado) a partir de /api/modules e carrega a tela.
 * Convenção: cada tela tem web/telas/<assunto>/<id>/page.js (o endereço vem em /api/modules, campo page) exportando mount(root, ctx) -> { dispose? }.
 */
import { get, post, send } from "./core/api.js";
import { h } from "./core/dom.js";
import { alert, page } from "./core/ui.js";

const notice = (message) => page(alert(message, "error"));

const nav = document.getElementById("nav");
const view = document.getElementById("view");
let modules = [];
let current = null;
let visit = 0; // só a última tela pedida aparece
const WAIT_MS = 250; // passou disso, mostra a tela nova ainda carregando

/** As áreas do menu, na ordem: cada uma com as telas dela (as abas). */
function areas() {
  const out = [];
  for (const m of modules.filter((x) => x.menu !== false)) {
    const area = out.at(-1)?.name === m.group ? out.at(-1) : out[out.push({ name: m.group, items: [] }) - 1];
    area.items.push(m);
  }
  return out;
}

function menu() {
  return [
    h(
      "div",
      { class: "nav-group" },
      ...areas().map((a) => h("a", { href: `#/${a.items[0].id}`, "data-area": a.name }, a.name)),
    ),
  ];
}

/** Abas da área (quando ela tem mais de uma tela). */
function areaTabs(module) {
  const area = areas().find((a) => a.name === module.group);
  if (!area || area.items.length < 2) return null;
  return h(
    "nav",
    { class: "area-tabs", "aria-label": area.name },
    ...area.items.map((m) =>
      h(
        "a",
        {
          href: `#/${m.id}`,
          class: m.id === module.id ? "active" : "",
          "aria-current": m.id === module.id ? "page" : null,
        },
        m.title,
      ),
    ),
  );
}

const SCREEN_FILE = /^\/telas\/[a-z_]+\/[a-z-]+\/page\.js$/; // só arquivos de tela do próprio sistema

async function route() {
  // #/<módulo>/<seção>/<ação>: o resto do caminho vai para a tela (links diretos).
  const [first, ...path] = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  const id = first || modules[0]?.id;
  const area = modules.find((m) => m.id === id)?.group;
  for (const link of nav.querySelectorAll("a")) {
    const active = link.dataset.area === area;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  current?.dispose?.();
  current = null;
  visit += 1;
  const mine = visit;
  const module = modules.find((m) => m.id === id);
  if (!module) {
    view.replaceChildren(notice("Tela não encontrada."));
    return;
  }
  document.title = `${module.title} · Finanças`;
  const tabs = areaTabs(module);
  const root = h("div", {});
  let shown = false;
  const show = () => {
    if (shown || mine !== visit) return;
    shown = true;
    view.replaceChildren(...[tabs, root].filter(Boolean));
    view.dataset.screen = id; // qual tela está à vista (usado pelo teste de fumaça)
    window.scrollTo(0, 0);
  };
  const timer = setTimeout(show, WAIT_MS);
  try {
    if (!SCREEN_FILE.test(module.page)) throw new Error("Endereço de tela inválido.");
    const screen = await import(module.page);
    const mounted = await screen.mount(root, { get, post, send, module, path });
    if (mine === visit) current = mounted;
    else mounted?.dispose?.(); // a pessoa já foi para outra tela
  } catch (error) {
    root.append(notice(error.message));
  }
  clearTimeout(timer);
  show();
}

// ---- arrastar e soltar arquivo ---------------------------------------------------------
// Um só tratamento para o sistema todo. A tela que aceita arquivo devolve, no mount,
// { drop: { label, files(list) } }. Regras:
// - o navegador nunca abre/baixa um arquivo solto (em qualquer ponto da janela, em qualquer tela);
// - "dentro/fora" é um contador de dragenter/dragleave na janela, não o relatedTarget (que o Chrome
//   manda vazio): o aviso aparece uma vez ao entrar e some uma vez ao sair, sem piscar;
// - o aviso é uma camada fixa por cima, sem eventos de mouse: nada da tela é recalculado enquanto arrasta.
const overlay = h("div", { class: "drop-overlay", hidden: true, "aria-live": "polite" });
document.body.append(overlay);
let dragDepth = 0;
const hasFiles = (event) => [...(event.dataTransfer?.types ?? [])].includes("Files");

function showOverlay(show) {
  if (overlay.hidden === !show) return;
  const target = current?.drop;
  overlay.textContent = target ? `Solte para enviar: ${target.label}` : "Esta tela não recebe arquivos";
  overlay.classList.toggle("drop-overlay--no", !target);
  overlay.hidden = !show;
}

window.addEventListener("dragenter", (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  dragDepth += 1;
  showOverlay(true);
});
window.addEventListener("dragleave", (event) => {
  if (!hasFiles(event)) return;
  dragDepth = Math.max(0, dragDepth - 1);
  if (dragDepth === 0) showOverlay(false);
});
window.addEventListener("dragover", (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault(); // sem isto, soltar abre o arquivo no navegador
  event.dataTransfer.dropEffect = current?.drop ? "copy" : "none";
});
window.addEventListener("drop", (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  dragDepth = 0;
  showOverlay(false);
  const files = [...(event.dataTransfer?.files ?? [])];
  if (files.length && current?.drop) current.drop.files(files);
});

async function boot() {
  try {
    modules = await get("/api/modules");
  } catch (error) {
    view.append(notice(error.message));
    return;
  }
  nav.append(...menu());
  window.addEventListener("hashchange", route);
  route();
}

boot();
