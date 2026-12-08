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

/** Dias corridos de `de` até `ate` (datas "AAAA-MM-DD"), sem passar pelo fuso. */
export function diasEntre(de: string, ate: string) {
  const utc = (iso: string) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10));
  return Math.round((utc(ate) - utc(de)) / 86_400_000);
}

/** O início da semana de 7 dias, contada a partir de `referencia`, que contém `dia`. */
export function semanaQueContem(referencia: string, dia: string) {
  return somarDias(referencia, Math.floor(diasEntre(referencia, dia) / 7) * 7);
}

const diaLongo = new Intl.DateTimeFormat("pt-BR", { weekday: "long" });

/** "2026-12-08" → "terça". */
export function nomeDoDia(iso: string) {
  return diaLongo.format(new Date(`${iso.slice(0, 10)}T12:00:00`)).replace("-feira", "");
}

/**
 * Data completa e plausível ("AAAA-MM-DD", de 2000 a 2100). Enquanto o ano é digitado, o campo
 * de data entrega valores como "0202-12-03": eles não podem virar a data da escala.
 */
export function dataValida(iso: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) return false;
  const ano = Number(iso.slice(0, 4));
  const data = new Date(`${iso}T12:00:00`);
  return (
    ano >= 2000 &&
    ano <= 2100 &&
    !Number.isNaN(data.getTime()) &&
    data.toISOString().startsWith(iso.slice(0, 7))
  );
}

// "Ver a partir de" da página Escala: guardado no navegador, por usuário, para valer depois de
// trocar de página, recarregar ou sair.
const chaveReferencia = (usuario: string) => `mappa:escala:ver-a-partir-de:${usuario}`;

export function lerReferenciaEscala(usuario: string): string | null {
  try {
    const valor = localStorage.getItem(chaveReferencia(usuario));
    return valor && dataValida(valor) ? valor : null;
  } catch {
    return null; // navegador sem armazenamento (modo restrito): fica no padrão
  }
}

export function gravarReferenciaEscala(usuario: string, valor: string | null) {
  try {
    if (valor) localStorage.setItem(chaveReferencia(usuario), valor);
    else localStorage.removeItem(chaveReferencia(usuario));
  } catch {
    // sem armazenamento: a escolha vale só enquanto a página estiver aberta
  }
}
