// Abre cada tela num Chrome sem janela e reprova se houver erro de JavaScript ou tela vazia.
// Uso: node scripts/fumaca_telas.mjs <chrome> <url-base> <id-da-tela>...
// Fala com o Chrome pelo protocolo de depuração (CDP), sem dependências.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [chrome, base, ...screens] = process.argv.slice(2);
const PORT = 9400 + Math.floor(Math.random() * 400);
const RENDER_TIMEOUT_MS = 15_000;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const profile = mkdtempSync(join(tmpdir(), "fumaca-"));
const browser = spawn(
  chrome,
  [
    "--headless=new",
    "--disable-gpu",
    "--no-sandbox",
    `--user-data-dir=${profile}`,
    `--remote-debugging-port=${PORT}`,
    "about:blank",
  ],
  { stdio: "ignore" },
);

async function pageSocket() {
  for (let attempt = 0; attempt < 80; attempt++) {
    try {
      const targets = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
      const page = targets.find((t) => t.type === "page");
      if (page) return page.webSocketDebuggerUrl;
    } catch {
      // o Chrome ainda está subindo
    }
    await sleep(250);
  }
  throw new Error("o Chrome não abriu a porta de depuração");
}

function connect(url) {
  const socket = new WebSocket(url);
  const pending = new Map();
  const errors = [];
  let nextId = 0;
  socket.addEventListener("message", (message) => {
    const data = JSON.parse(message.data);
    if (data.method === "Runtime.exceptionThrown") {
      errors.push(data.params.exceptionDetails.exception?.description ?? data.params.exceptionDetails.text);
    }
    if (data.method === "Runtime.consoleAPICalled" && data.params.type === "error") {
      errors.push(data.params.args.map((a) => a.value ?? a.description).join(" "));
    }
    // só responde pedidos feitos por este script: id numérico que está na lista de espera
    const resolve = Number.isInteger(data.id) && pending.has(data.id) ? pending.get(data.id) : null;
    if (typeof resolve === "function") {
      pending.delete(data.id);
      resolve(data);
    }
  });
  const send = (method, params = {}) =>
    new Promise((resolve) => {
      const id = ++nextId;
      pending.set(id, resolve);
      socket.send(JSON.stringify({ id, method, params }));
    });
  const evaluate = async (expression) =>
    (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result?.result?.value;
  return new Promise((resolve) => socket.addEventListener("open", () => resolve({ send, evaluate, errors, socket })));
}

async function renderedState(cdp, id) {
  const deadline = Date.now() + RENDER_TIMEOUT_MS;
  while (Date.now() < deadline) {
    const state = await cdp.evaluate(`(() => {
      const view = document.getElementById("view");
      const loading = !!view?.querySelector(".skeleton, [aria-busy='true']");
      // a tela anterior fica à vista até a nova estar pronta: só vale quando a tela à vista é a pedida
      const here = view?.dataset.screen === ${JSON.stringify(id)};
      const heading = view?.querySelector("h1") ?? view?.querySelector(".page h2, .page p"); // o Início não tem h1
      return { loading: loading || !here, title: heading?.textContent ?? null, alert: view?.querySelector(".alert")?.textContent ?? null };
    })()`);
    if (state && !state.loading && (state.title || state.alert)) return state;
    await sleep(200);
  }
  return null;
}

async function main() {
  const cdp = await connect(await pageSocket());
  await cdp.send("Runtime.enable");
  await cdp.send("Page.enable");
  const failures = [];
  for (const id of screens) {
    cdp.errors.length = 0;
    await cdp.send("Page.navigate", { url: `${base}/#/${id}` });
    const state = await renderedState(cdp, id);
    if (!state) failures.push(`${id}: a tela não terminou de desenhar em ${RENDER_TIMEOUT_MS / 1000}s`);
    for (const error of cdp.errors) failures.push(`${id}: ${error}`);
    process.stdout.write(
      `${state && !cdp.errors.length ? "ok   " : "FALHA"} ${id} -> ${state?.title ?? state?.alert ?? "(vazia)"}\n`,
    );
  }
  cdp.socket.close();
  return failures;
}

let failures;
try {
  failures = await main();
} catch (error) {
  failures = [String(error)];
} finally {
  browser.kill();
  await sleep(300);
  rmSync(profile, { recursive: true, force: true });
}
if (failures.length) {
  process.stdout.write(`\n${failures.length} problema(s):\n${failures.map((f) => `  ${f}`).join("\n")}\n`);
  process.exit(1);
}
process.stdout.write(`\nTodas as ${screens.length} telas abriram sem erro.\n`);
