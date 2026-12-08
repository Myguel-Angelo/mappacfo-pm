import { useMutation } from "@tanstack/react-query";

import { api } from "@/api/client";

type Mensagem = { detail: string };

/** "Esqueci minha senha": a API manda o link por e-mail se nome e e-mail baterem. */
export function useEsqueciSenha() {
  return useMutation({
    mutationFn: (dados: { login: string; email: string }) =>
      api<Mensagem>("/auth/esqueci-senha", { method: "POST", body: dados }),
  });
}

export function useRedefinirSenha() {
  return useMutation({
    mutationFn: (dados: { uid: string; token: string; nova_senha: string; confirmacao: string }) =>
      api<Mensagem>("/auth/redefinir-senha", { method: "POST", body: dados }),
  });
}
