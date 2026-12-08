import { zodResolver } from "@hookform/resolvers/zod";
import { CircleCheck, KeyRound, TriangleAlert } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link, useSearchParams } from "react-router";
import { z } from "zod";

import { useRedefinirSenha } from "@/api/recuperacao";
import { CartaoDeAcesso } from "@/components/CartaoDeAcesso";
import { Campo, ErroFormulario, InputSenha } from "@/components/formulario";
import { Button } from "@/components/ui/button";
import { aplicarErrosNosCampos } from "@/lib/formulario";

// Espelha o básico dos validadores do Django; a API confere o resto e devolve a lista.
const schema = z
  .object({
    nova_senha: z
      .string()
      .min(8, "A nova senha precisa ter pelo menos 8 caracteres.")
      .refine((s) => !/^\d+$/.test(s), "A nova senha não pode ter só números."),
    confirmacao: z.string().min(1, "Repita a nova senha."),
  })
  .refine((d) => d.nova_senha === d.confirmacao, {
    path: ["confirmacao"],
    message: "A confirmação não confere com a nova senha.",
  });

type Dados = z.infer<typeof schema>;

export function RedefinirSenha() {
  const [params] = useSearchParams();
  const uid = params.get("uid") ?? "";
  const token = params.get("token") ?? "";
  const redefinir = useRedefinirSenha();
  const form = useForm<Dados>({
    resolver: zodResolver(schema),
    defaultValues: { nova_senha: "", confirmacao: "" },
  });
  const { errors } = form.formState;

  if (!uid || !token) {
    return (
      <CartaoDeAcesso titulo="Link inválido">
        <div className="flex flex-col items-center gap-4 text-center">
          <TriangleAlert className="size-12 text-destructive" aria-hidden />
          <p>Este link está incompleto. Peça um novo em “Esqueci minha senha”.</p>
          <Button asChild size="lg" className="w-full">
            <Link to="/esqueci-senha">Pedir novo link</Link>
          </Button>
        </div>
      </CartaoDeAcesso>
    );
  }

  if (redefinir.isSuccess) {
    return (
      <CartaoDeAcesso titulo="Senha alterada">
        <div className="flex flex-col items-center gap-4 text-center">
          <CircleCheck className="size-12 text-sucesso" aria-hidden />
          <output className="block">{redefinir.data.detail}</output>
          <Button asChild size="lg" className="w-full">
            <Link to="/login">Ir para o login</Link>
          </Button>
        </div>
      </CartaoDeAcesso>
    );
  }

  const enviar = form.handleSubmit((dados) =>
    redefinir.mutate(
      { uid, token, ...dados },
      {
        onError: (erro) =>
          aplicarErrosNosCampos(erro, form.setError, ["nova_senha", "confirmacao"]),
      },
    ),
  );

  return (
    <CartaoDeAcesso titulo="Escolha a senha nova">
      <form onSubmit={enviar} noValidate className="flex flex-col gap-4">
        <p className="text-sm text-muted-foreground">
          Mínimo de 8 caracteres, não só números, nada comum nem parecido com seus dados.
        </p>
        <Campo rotulo="Nova senha" erro={errors.nova_senha}>
          {(props) => (
            <InputSenha {...props} {...form.register("nova_senha")} autoComplete="new-password" />
          )}
        </Campo>
        <Campo rotulo="Confirme a nova senha" erro={errors.confirmacao}>
          {(props) => (
            <InputSenha {...props} {...form.register("confirmacao")} autoComplete="new-password" />
          )}
        </Campo>

        <ErroFormulario erro={redefinir.error} />

        <Button type="submit" size="lg" variant="sucesso" disabled={redefinir.isPending}>
          <KeyRound aria-hidden />
          {redefinir.isPending ? "Salvando…" : "Salvar nova senha"}
        </Button>
        <Button asChild variant="ghost">
          <Link to="/esqueci-senha">Pedir um novo link</Link>
        </Button>
      </form>
    </CartaoDeAcesso>
  );
}
