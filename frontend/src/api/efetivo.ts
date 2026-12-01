import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/client";
import type {
  CadeteEfetivo,
  Controle,
  EscalaItem,
  MotivoAusencia,
  MotivoGestao,
  Situacao,
  StatusControle,
  Turno,
} from "@/api/tipos";

// Toda escrita do efetivo pode mudar a situação, a lista de controles e a escala.
const chaves = {
  tudo: ["efetivo"] as const,
  situacao: ["efetivo", "situacao"] as const,
  cadetes: ["efetivo", "cadetes"] as const,
  motivos: ["efetivo", "motivos"] as const,
  controles: ["efetivo", "controles"] as const,
  gestaoMotivos: ["efetivo", "gestao", "motivos"] as const,
  gestaoEscala: ["efetivo", "gestao", "escala"] as const,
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

export function useSituacao() {
  return useQuery({
    queryKey: chaves.situacao,
    queryFn: ({ signal }) => api<Situacao>("/efetivo/situacao", { signal }),
    // Outro cadete pode ter feito um controle: a tela se atualiza sozinha.
    refetchInterval: 30_000,
  });
}

export function useCadetesEfetivo() {
  return useQuery({
    queryKey: chaves.cadetes,
    queryFn: ({ signal }) => api<CadeteEfetivo[]>("/efetivo/cadetes", { signal }),
    staleTime: 5 * 60_000,
  });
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
  return useEscrita((dados: { tipo: "direto" | "indireto"; ausencias: AusenciaEnvio[] }) =>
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
