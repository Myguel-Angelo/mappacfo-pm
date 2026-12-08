import { hojeIso, somarDias } from "@/lib/formato";

// Funções que aparecem na escala da academia (o campo aceita qualquer outra).
export const FUNCOES_ESCALA = [
  "AUX de Oficial",
  "CAD de Dia",
  "Cmt. da Guarda",
  "Cb da Guarda",
  "DAMS",
  "Sentinela",
  "Plantonista de Alojamento",
  "Permanência",
];

/** Hora em que o serviço passa para o dia seguinte (EFETIVO_HORA_PASSAGEM no backend). */
const HORA_PASSAGEM = 7;

/** O dia de serviço agora: antes das 07h ainda é o serviço de ontem. */
export function diaDeServicoHoje(agora = new Date()) {
  const hoje = hojeIso();
  return agora.getHours() < HORA_PASSAGEM ? somarDias(hoje, -1) : hoje;
}

/** A terça-feira da semana da escala (a P/1 publica de terça a segunda). */
export function tercaDaSemana(iso: string) {
  const diaDaSemana = new Date(`${iso.slice(0, 10)}T12:00:00`).getDay(); // domingo = 0
  return somarDias(iso, -((diaDaSemana - 2 + 7) % 7));
}

const semana = new Intl.DateTimeFormat("pt-BR", { weekday: "short" });

/** "2026-12-08" → "ter 08/12". */
export function rotuloCurtoDia(iso: string) {
  const nome = semana.format(new Date(`${iso.slice(0, 10)}T12:00:00`)).replace(".", "");
  return `${nome} ${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
}

export function diasDoPeriodo(inicio: string, quantidade: number) {
  return Array.from({ length: quantidade }, (_, i) => somarDias(inicio, i));
}
