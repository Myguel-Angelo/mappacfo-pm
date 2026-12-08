import type { EstadoDia, Me } from "@/api/tipos";
import { temPermissao } from "@/auth/sessao";
import { formatarData } from "@/lib/formato";

export const PERMISSOES_EFETIVO = [
  "efetivo.controlar_efetivo",
  "efetivo.gerenciar_efetivo",
] as const;

/** Vê o efetivo quem controla (cadete antigo) ou quem gerencia (administrador). */
export function veEfetivo(usuario: Me) {
  return PERMISSOES_EFETIVO.some((p) => temPermissao(usuario, p));
}

const hora = new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit" });

export function formatarHora(iso: string) {
  return hora.format(new Date(iso));
}

/** "UPA · UPA da Cohab · volta 03/09/2026" */
export function detalheAusencia(a: {
  motivo: { nome: string } | null;
  local: string;
  retorno: string | null;
}) {
  const partes = [a.motivo?.nome ?? "Ausente", a.local || "Sem localização"];
  partes.push(a.retorno ? `volta ${formatarData(a.retorno)}` : "sem previsão de retorno");
  return partes.join(" · ");
}

export const ROTULO_ESTADO: Record<EstadoDia, string> = {
  presente: "presente",
  ausente: "ausente",
  sem_registro: "sem registro",
};
