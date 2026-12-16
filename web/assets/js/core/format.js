const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });

export const money = (value) => brl.format(value);

/** 3171 -> "52:51" (aceita negativos). */
export function hm(minutes) {
  const abs = Math.abs(Math.round(minutes));
  return `${minutes < 0 ? "-" : ""}${Math.floor(abs / 60)}:${String(abs % 60).padStart(2, "0")}`;
}

/** "2026-11-30" -> "30/11/2026" */
export const dateBr = (iso) => iso.split("-").reverse().join("/");

export const dayMonth = (iso) => dateBr(iso).slice(0, 5);

const MONTHS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];

/** "2026-11" -> "Nov/2026" */
export const competence = (value) => `${MONTHS[Number(value.slice(5)) - 1]}/${value.slice(0, 4)}`;

/** "2026-11" -> "Nov" */
export const monthShort = (value) => MONTHS[Number(value.slice(5, 7)) - 1];

/** 6806.3 -> "6,8 mil"; 980 -> "980" (rótulos de gráfico). */
export function compact(value) {
  if (Math.abs(value) < 1000) return String(Math.round(value));
  const k = value / 1000;
  return `${k.toLocaleString("pt-BR", { maximumFractionDigits: k >= 100 ? 0 : 1 })} mil`;
}

/** "2026-12-15" -> { day: "15", month: "Dez" } */
export const dayParts = (iso) => ({ day: iso.slice(8, 10), month: MONTHS[Number(iso.slice(5, 7)) - 1] });

export const percent = (value, digits = 0) => `${value.toLocaleString("pt-BR", { maximumFractionDigits: digits })}%`;

const NAME_PREFIX = /^(?:EBN|MP|PG|PAG|IFD|DL|HTM|PAYPAL|SHOTGUN|KALUNGA ?SHOP)\s*\*\s*/i;
const NAME_TAIL = /\s*(?:SAO ?PAULO|SAOPAULO|CURITIBA|CAMPINAS|OSASCO|SANTO ?ANDRE)?\s*(?:BRA?|B)?$/i;

/**
 * Nome de estabelecimento como uma pessoa escreveria: sem o prefixo da maquininha (EBN*, MP *, PG *...),
 * sem cidade/país grudados no fim e sem tudo em maiúsculas. Ex.: "EBN*SPOTIFYCURITIBABRA" -> "Spotify".
 */
export function cleanName(raw) {
  if (!raw) return raw;
  let s = String(raw).trim().replace(NAME_PREFIX, "");
  s = s
    .replace(/(SAOPAULO|SAO ?PA(?:ULO)?|CURITIBA|CAMPINAS|OSASCO|SANTOANDRE)[A-Z ]*$/i, "")
    .replace(NAME_TAIL, "")
    .trim();
  if (!s) return String(raw).trim();
  if (s === s.toUpperCase()) s = s.toLowerCase().replace(/(^|[\s(/-])(\p{L})/gu, (_, a, b) => a + b.toUpperCase());
  return s;
}
