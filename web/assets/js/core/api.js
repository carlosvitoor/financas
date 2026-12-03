/** Cliente HTTP único. Erros da API viram exceções com mensagem legível. */
export class ApiError extends Error {
  constructor(message, code) {
    super(message);
    this.code = code;
  }
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, { cache: "no-store", ...options });
  } catch {
    throw new ApiError("O servidor local não respondeu. Confira se o Finanças está rodando.", "offline");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const error = body?.error;
    throw new ApiError(error?.message ?? `Erro ${response.status}`, error?.code ?? "http_error");
  }
  return body;
}

export const get = (path) => request(path);

/** Envia um objeto como JSON. */
export const post = (path, data) =>
  request(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
export const put = (path, data) =>
  request(path, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });

/** Envia um arquivo como corpo da requisição; o nome original vai no cabeçalho X-Filename. */
export const send = (path, file) =>
  request(path, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream", "X-Filename": encodeURIComponent(file.name) },
    body: file,
  });

/** Apaga um recurso. */
export const del = (path) => request(path, { method: "DELETE" });
