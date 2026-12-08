import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api } from "@/api/client";
import { CHAVE_SESSAO } from "@/api/queryClient";
import type { Me } from "@/api/tipos";

// Espelha contas/foto.py; a API confere de novo (o navegador só poupa a ida e volta).
export const LIMITE_FOTO_MB = 2;
const TIPOS = ["image/jpeg", "image/png", "image/webp"];

/** Mensagem de problema com o arquivo, ou null se pode enviar. */
export function validarFoto(arquivo: File): string | null {
  if (!TIPOS.includes(arquivo.type)) return "Use uma foto JPG, PNG ou WebP.";
  if (arquivo.size > LIMITE_FOTO_MB * 1024 * 1024) return `A foto passa de ${LIMITE_FOTO_MB} MB.`;
  return null;
}

export function useEnviarFoto() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (arquivo: File) => {
      const corpo = new FormData();
      corpo.append("arquivo", arquivo);
      return api<Me>("/auth/me/foto", { method: "POST", body: corpo });
    },
    onSuccess: (usuario) => queryClient.setQueryData(CHAVE_SESSAO, usuario),
  });
}

export function useRemoverFoto() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api<Me>("/auth/me/foto", { method: "DELETE" }),
    onSuccess: (usuario) => queryClient.setQueryData(CHAVE_SESSAO, usuario),
  });
}
