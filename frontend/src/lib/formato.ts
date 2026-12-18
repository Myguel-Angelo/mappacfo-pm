import type { StatusAnotacao, TipoAnotacao } from "@/api/tipos";

const dataHora = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

/** "2026-10-30" → "30/10/2026", sem passar por Date (evita o deslocamento de fuso). */
export function formatarData(iso: string) {
  const [ano, mes, dia] = iso.slice(0, 10).split("-");
  return `${dia}/${mes}/${ano}`;
}

export function formatarDataHora(iso: string) {
  return dataHora.format(new Date(iso));
}

/** Data de hoje no fuso do navegador, no formato do <input type="date">. */
export function hojeIso() {
  const hoje = new Date();
  const mes = String(hoje.getMonth() + 1).padStart(2, "0");
  const dia = String(hoje.getDate()).padStart(2, "0");
  return `${String(hoje.getFullYear()).padStart(4, "0")}-${mes}-${dia}`;
}

export const ROTULO_STATUS: Record<StatusAnotacao, string> = {
  notificada: "Notificada",
  despachada: "Despachada",
  compensada: "Compensada",
  cumprida: "Cumprida",
  arquivada: "Arquivada",
  anulada: "Anulada",
  excluida: "Excluída",
};

export const ROTULO_TIPO: Record<TipoAnotacao, string> = {
  positiva: "Positiva",
  negativa: "Negativa",
};

/** "Oficial Comandante Fulano", como o sistema antigo mostrava quem anotou. */
export function pessoaComPerfil(pessoa: { nome: string; perfil?: string }) {
  return pessoa.perfil ? `${pessoa.perfil} ${pessoa.nome}` : pessoa.nome;
}

/** Soma dias a uma data "AAAA-MM-DD" sem passar pelo fuso (meio-dia não vira outro dia). */
export function somarDias(iso: string, dias: number) {
  const data = new Date(`${iso.slice(0, 10)}T12:00:00`);
  data.setDate(data.getDate() + dias);
  const mes = String(data.getMonth() + 1).padStart(2, "0");
  const dia = String(data.getDate()).padStart(2, "0");
  return `${String(data.getFullYear()).padStart(4, "0")}-${mes}-${dia}`;
}

const diaDaSemana = new Intl.DateTimeFormat("pt-BR", { weekday: "long" });

/** "2026-08-25" → "terça-feira, 25/08/2026". */
export function formatarDiaDaSemana(iso: string) {
  return `${diaDaSemana.format(new Date(`${iso.slice(0, 10)}T12:00:00`))}, ${formatarData(iso)}`;
}

export const ROTULO_TURNO: Record<"24h" | "1qtu" | "2qtu" | "sobreaviso" | "outro", string> = {
  "24h": "24H",
  "1qtu": "1º QTU",
  "2qtu": "2º QTU",
  sobreaviso: "Sobreaviso",
  outro: "Outro",
};

/** "Cap João da Silva" vira "CS": primeira e última palavra. */
export function iniciais(nome: string) {
  const partes = nome.trim().split(/\s+/).filter(Boolean);
  if (partes.length === 0) return "?";
  const ultima = partes.length > 1 ? partes[partes.length - 1][0] : "";
  return (partes[0][0] + ultima).toUpperCase();
}
