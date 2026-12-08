import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowLeft, MailCheck, Send } from "lucide-react";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { z } from "zod";

import { useEsqueciSenha } from "@/api/recuperacao";
import { CartaoDeAcesso } from "@/components/CartaoDeAcesso";
import { Campo, ErroFormulario } from "@/components/formulario";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const schema = z.object({
  login: z.string().trim().min(1, "Informe o nome de guerra."),
  email: z
    .string()
    .trim()
    .min(1, "Informe o e-mail cadastrado.")
    .email("Informe um e-mail válido."),
});

type Dados = z.infer<typeof schema>;

export function EsqueciSenha() {
  const pedir = useEsqueciSenha();
  const form = useForm<Dados>({
    resolver: zodResolver(schema),
    defaultValues: { login: "", email: "" },
  });
  const { errors } = form.formState;

  const enviar = form.handleSubmit((dados) => pedir.mutate(dados));

  if (pedir.isSuccess) {
    return (
      <CartaoDeAcesso titulo="Confira seu e-mail">
        <div className="flex flex-col items-center gap-4 text-center">
          <MailCheck className="size-12 text-sucesso" aria-hidden />
          <output className="block">{pedir.data.detail}</output>
          <p className="text-sm text-muted-foreground">
            Não chegou? Veja a caixa de spam. Se mesmo assim não aparecer, procure a administração
            do curso.
          </p>
          <Button asChild variant="outline" size="lg" className="w-full">
            <Link to="/login">
              <ArrowLeft aria-hidden /> Voltar para o login
            </Link>
          </Button>
        </div>
      </CartaoDeAcesso>
    );
  }

  return (
    <CartaoDeAcesso titulo="Esqueci minha senha">
      <form onSubmit={enviar} noValidate className="flex flex-col gap-4">
        <p className="text-sm text-muted-foreground">
          Informe o nome de guerra e o e-mail do seu cadastro. Se os dois conferirem, enviamos um
          link para você escolher uma senha nova.
        </p>
        <Campo
          rotulo="Nome de guerra"
          erro={errors.login}
          descricao={
            <>
              Cadetes: digite <strong>CAD</strong> antes do nome (ex.: CAD SILVA).
            </>
          }
        >
          {(props) => (
            <Input
              {...props}
              {...form.register("login")}
              autoComplete="username"
              autoCapitalize="characters"
              spellCheck={false}
            />
          )}
        </Campo>
        <Campo rotulo="E-mail cadastrado" erro={errors.email}>
          {(props) => (
            <Input
              {...props}
              {...form.register("email")}
              type="email"
              autoComplete="email"
              spellCheck={false}
            />
          )}
        </Campo>

        <ErroFormulario erro={pedir.error} />

        <Button type="submit" size="lg" disabled={pedir.isPending}>
          <Send aria-hidden />
          {pedir.isPending ? "Enviando…" : "Enviar link"}
        </Button>
        <Button asChild variant="ghost">
          <Link to="/login">
            <ArrowLeft aria-hidden /> Voltar para o login
          </Link>
        </Button>
      </form>
    </CartaoDeAcesso>
  );
}
