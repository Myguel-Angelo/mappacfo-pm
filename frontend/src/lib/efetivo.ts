import type { EstadoDia, Me } from "@/api/tipos";
import { formatarData } from "@/lib/formato";

/** Quem vê o efetivo: o servidor decide (cadete do 3º ano em diante com a permissão, ou
 * quem acompanha o controle: administrador e perfil Efetivo); ter só a permissão não basta. */
export function veEfetivo(usuario: Me) {
  return usuario.ve_efetivo;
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
