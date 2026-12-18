import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";

import { api } from "@/api/client";
import { NaoEncontrado } from "@/api/erros";
import type {
  CadeteEfetivo,
  Controle,
  Escalado,
  EscalaItem,
  ImportacaoEscala,
  MotivoAusencia,
  MotivoGestao,
  MeuServico,
  Painel,
  PainelTv,
  PainelTvCriado,
  ResultadoImportacaoEscala,
  StatusControle,
  Turno,
  TvEfetivo,
} from "@/api/tipos";

// Toda escrita do efetivo pode mudar a situação, a lista de controles e a escala.
const chaves = {
  tudo: ["efetivo"] as const,
  painel: ["efetivo", "painel"] as const,
  cadetes: ["efetivo", "cadetes"] as const,
  meuServico: ["efetivo", "meu-servico"] as const,
  motivos: ["efetivo", "motivos"] as const,
  controles: ["efetivo", "controles"] as const,
  gestaoMotivos: ["efetivo", "gestao", "motivos"] as const,
  gestaoEscala: ["efetivo", "gestao", "escala"] as const,
  gestaoTvs: ["efetivo", "gestao", "tvs"] as const,
};

function useEscrita<V, R>(chamada: (variaveis: V) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: chamada,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: chaves.tudo });
      void queryClient.invalidateQueries({ queryKey: ["admin", "auditoria"] });
    },
  });
}

// Cadete de serviço

/** A ficha de um dia (padrão: o dia de serviço atual), com os últimos dias de cada cadete. */
export function usePainel(dia?: string, { atualizar = true }: { atualizar?: boolean } = {}) {
  return useQuery({
    queryKey: [...chaves.painel, dia ?? "hoje"],
    queryFn: ({ signal }) => api<Painel>(`/efetivo/painel${dia ? `?dia=${dia}` : ""}`, { signal }),
    // Outro cadete pode ter feito a chamada: a tela se atualiza sozinha. Na chamada em
    // andamento, não (uma atualização com outro dia jogaria fora o que já foi marcado).
    refetchInterval: atualizar ? 30_000 : false,
    refetchOnWindowFocus: atualizar,
    refetchOnReconnect: atualizar,
  });
}

/** Para a tela inicial: a equipe de serviço de hoje, se quem está logado faz parte dela. */
export function useMeuServico() {
  return useQuery({
    queryKey: chaves.meuServico,
    queryFn: ({ signal }) => api<MeuServico>("/efetivo/meu-servico", { signal }),
    staleTime: 60_000,
  });
}

export function useCadetesEfetivo() {
  return useQuery({
    queryKey: chaves.cadetes,
    queryFn: ({ signal }) => api<CadeteEfetivo[]>("/efetivo/cadetes", { signal }),
    staleTime: 5 * 60_000,
  });
}

/** CAD de Dia ou AUX de Oficial troca quem está numa função de hoje. Devolve as linhas
 * alteradas (duas quando dois escalados trocam de função). */
/** Relê a equipe do dia: a permuta decide entre trocar e substituir com o dado atual, e o
 * diálogo precisa mostrar o mesmo (outra pessoa pode ter permutado há pouco). */
export function useAtualizarMeuServico() {
  const queryClient = useQueryClient();
  return useCallback(
    () => void queryClient.invalidateQueries({ queryKey: chaves.meuServico }),
    [queryClient],
  );
}

export function usePermutar() {
  return useEscrita(({ id, cadete_id }: { id: number; cadete_id: number }) =>
    api<Escalado[]>(`/efetivo/escala/${id}/permutar`, { method: "POST", body: { cadete_id } }),
  );
}

export function useMotivosAusencia() {
  return useQuery({
    queryKey: chaves.motivos,
    queryFn: ({ signal }) => api<MotivoAusencia[]>("/efetivo/motivos", { signal }),
    staleTime: 5 * 60_000,
  });
}

export function useControles(status?: StatusControle) {
  return useQuery({
    queryKey: [...chaves.controles, status ?? "todos"],
    queryFn: ({ signal }) =>
      api<Controle[]>(`/efetivo/controles${status ? `?status=${status}` : ""}`, { signal }),
  });
}

export type AusenciaEnvio = {
  cadete_id: number;
  motivo_id: number;
  local: string;
  retorno: string | null;
};

export function useRegistrarControle() {
  return useEscrita(
    (dados: { tipo: "direto" | "indireto" | "ajuste"; dia?: string; ausencias: AusenciaEnvio[] }) =>
      api<Controle>("/efetivo/controles", { method: "POST", body: dados }),
  );
}

export function useConfirmarControle() {
  return useEscrita((id: number) =>
    api<Controle>(`/efetivo/controles/${id}/confirmar`, { method: "POST" }),
  );
}

export function useRejeitarControle() {
  return useEscrita(({ id, motivo }: { id: number; motivo: string }) =>
    api<Controle>(`/efetivo/controles/${id}/rejeitar`, { method: "POST", body: { motivo } }),
  );
}

// Gestão (painel)

export function useGestaoMotivos() {
  return useQuery({
    queryKey: chaves.gestaoMotivos,
    queryFn: ({ signal }) => api<MotivoGestao[]>("/efetivo/gestao/motivos", { signal }),
  });
}

export function useSalvarMotivo() {
  return useEscrita(({ id, ...dados }: { id?: number; nome?: string; ativo?: boolean }) =>
    id === undefined
      ? api<MotivoGestao>("/efetivo/gestao/motivos", { method: "POST", body: dados })
      : api<MotivoGestao>(`/efetivo/gestao/motivos/${id}`, { method: "PATCH", body: dados }),
  );
}

export function useGestaoEscala(inicio: string, dias = 7) {
  return useQuery({
    queryKey: [...chaves.gestaoEscala, inicio, dias],
    queryFn: ({ signal }) =>
      api<EscalaItem[]>(`/efetivo/gestao/escala?inicio=${inicio}&dias=${dias}`, { signal }),
  });
}

export type DadosEscala = { data: string; cadete_id: number; funcao: string; turno: Turno };

export function useEscalar() {
  return useEscrita((dados: DadosEscala) =>
    api<EscalaItem>("/efetivo/gestao/escala", { method: "POST", body: dados }),
  );
}

export function useEditarEscala() {
  return useEscrita(({ id, ...dados }: { id: number } & Partial<Omit<DadosEscala, "data">>) =>
    api<EscalaItem>(`/efetivo/gestao/escala/${id}`, { method: "PATCH", body: dados }),
  );
}

export function useTirarDaEscala() {
  return useEscrita((id: number) =>
    api<void>(`/efetivo/gestao/escala/${id}`, { method: "DELETE" }),
  );
}

export function useGestaoTvs() {
  return useQuery({
    queryKey: chaves.gestaoTvs,
    queryFn: ({ signal }) => api<PainelTv[]>("/efetivo/gestao/tvs", { signal }),
  });
}

export function useCriarTv() {
  return useEscrita((nome: string) =>
    api<PainelTvCriado>("/efetivo/gestao/tvs", { method: "POST", body: { nome } }),
  );
}

export function useRevogarTv() {
  return useEscrita((id: number) =>
    api<PainelTv>(`/efetivo/gestao/tvs/${id}/revogar`, { method: "POST" }),
  );
}

// Importação do PDF semanal

export function usePreviaEscala() {
  return useMutation({
    mutationFn: (arquivo: File) => {
      const formulario = new FormData();
      formulario.append("arquivo", arquivo);
      return api<ImportacaoEscala>("/efetivo/gestao/importacoes", {
        method: "POST",
        body: formulario,
      });
    },
  });
}

export type EdicaoLinha = {
  cadete_id?: number;
  funcao?: string;
  turno?: Turno;
  data?: string;
  removida?: boolean;
};

/** Correções na prévia: cada uma devolve a prévia inteira, já reanalisada. */
export function useEditarLinhaEscala() {
  return useMutation({
    mutationFn: ({ id, numero, ...dados }: { id: string; numero: number } & EdicaoLinha) =>
      api<ImportacaoEscala>(`/efetivo/gestao/importacoes/${id}/linhas/${numero}`, {
        method: "PATCH",
        body: dados,
      }),
  });
}

export function useIncluirLinhaEscala() {
  return useMutation({
    mutationFn: ({ id, ...dados }: { id: string } & DadosEscala) =>
      api<ImportacaoEscala>(`/efetivo/gestao/importacoes/${id}/linhas`, {
        method: "POST",
        body: dados,
      }),
  });
}

export function useConfirmarEscala() {
  return useEscrita((id: string) =>
    api<ResultadoImportacaoEscala>(`/efetivo/gestao/importacoes/${id}/confirmar`, {
      method: "POST",
    }),
  );
}

// TV (sem login, pela chave)

export const INTERVALO_TV = 15_000;

export function useTvEfetivo(chave: string) {
  return useQuery({
    queryKey: ["tv", chave],
    queryFn: ({ signal }) => api<TvEfetivo>(`/tv/${encodeURIComponent(chave)}/efetivo`, { signal }),
    refetchInterval: INTERVALO_TV,
    // A TV fica sempre na frente, mas o navegador pode achar que a aba está em segundo plano.
    refetchIntervalInBackground: true,
    // Falha de rede: uma nova tentativa, depois o próximo ciclo; os últimos dados continuam
    // na tela. Chave revogada (404) não adianta repetir.
    retry: (falhas, erro) => !(erro instanceof NaoEncontrado) && falhas < 1,
  });
}
