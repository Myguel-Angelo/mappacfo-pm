import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { Route } from "react-router";
import { beforeEach, expect, test } from "vitest";

import { EsqueciSenha } from "@/pages/recuperar-senha/EsqueciSenha";
import { RedefinirSenha } from "@/pages/recuperar-senha/RedefinirSenha";
import { servidor } from "@/test/servidor";
import { renderizar } from "@/test/utils";

let corpos: unknown[];

beforeEach(() => {
  document.cookie = "csrftoken=abc";
  corpos = [];
});

function abrirEsqueci() {
  renderizar(<Route path="/esqueci-senha" element={<EsqueciSenha />} />, { em: "/esqueci-senha" });
}

async function preencherEsqueci(login = "CAD FULANO", email = "fulano@exemplo.com") {
  await userEvent.type(screen.getByLabelText("Nome de guerra"), login);
  await userEvent.type(screen.getByLabelText("E-mail cadastrado"), email);
  await userEvent.click(screen.getByRole("button", { name: "Enviar link" }));
}

test("pede o link e mostra o aviso de e-mail enviado", async () => {
  servidor.use(
    http.post("/api/auth/esqueci-senha", async ({ request }) => {
      corpos.push(await request.json());
      return HttpResponse.json({
        detail: "Se houver um cadastro com esses dados, enviamos um link para o e-mail.",
      });
    }),
  );
  abrirEsqueci();

  await preencherEsqueci();

  expect(
    await screen.findByText(
      "Se houver um cadastro com esses dados, enviamos um link para o e-mail.",
    ),
  ).toBeInTheDocument();
  expect(corpos).toEqual([{ login: "CAD FULANO", email: "fulano@exemplo.com" }]);
});

test("sem cadastro a tela é a mesma: não revela se o nome e o e-mail existem", async () => {
  servidor.use(
    http.post("/api/auth/esqueci-senha", () =>
      HttpResponse.json({
        detail: "Se houver um cadastro com esses dados, enviamos um link para o e-mail.",
      }),
    ),
  );
  abrirEsqueci();

  await preencherEsqueci("CAD NINGUEM", "ninguem@exemplo.com");

  expect(await screen.findByText(/Se houver um cadastro com esses dados/)).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Confira seu e-mail" })).toBeInTheDocument();
});

test("limite de pedidos aparece como erro", async () => {
  servidor.use(
    http.post("/api/auth/esqueci-senha", () =>
      HttpResponse.json({ detail: "Muitos pedidos em pouco tempo." }, { status: 429 }),
    ),
  );
  abrirEsqueci();

  await preencherEsqueci();

  expect(await screen.findByText("Muitos pedidos em pouco tempo.")).toBeInTheDocument();
});

test("não chama a API com e-mail inválido", async () => {
  let chamou = false;
  servidor.use(
    http.post("/api/auth/esqueci-senha", () => {
      chamou = true;
      return HttpResponse.json({ detail: "x" });
    }),
  );
  abrirEsqueci();

  await preencherEsqueci("CAD FULANO", "isso-nao-e-email");

  expect(await screen.findByText("Informe um e-mail válido.")).toBeInTheDocument();
  expect(chamou).toBe(false);
});

function abrirRedefinir(consulta = "?uid=MQ&token=abc-123") {
  renderizar(<Route path="/redefinir-senha" element={<RedefinirSenha />} />, {
    em: `/redefinir-senha${consulta}`,
  });
}

async function preencherSenhas(nova: string, confirmacao = nova) {
  await userEvent.type(screen.getByLabelText("Nova senha"), nova);
  await userEvent.type(screen.getByLabelText("Confirme a nova senha"), confirmacao);
  await userEvent.click(screen.getByRole("button", { name: "Salvar nova senha" }));
}

test("redefine a senha com o uid e o token do link", async () => {
  servidor.use(
    http.post("/api/auth/redefinir-senha", async ({ request }) => {
      corpos.push(await request.json());
      return HttpResponse.json({ detail: "Senha alterada. Entre com a senha nova." });
    }),
  );
  abrirRedefinir();

  await preencherSenhas("Senha-nova-9x!Forte");

  expect(await screen.findByText("Senha alterada. Entre com a senha nova.")).toBeInTheDocument();
  expect(corpos).toEqual([
    {
      uid: "MQ",
      token: "abc-123",
      nova_senha: "Senha-nova-9x!Forte",
      confirmacao: "Senha-nova-9x!Forte",
    },
  ]);
  expect(screen.getByRole("link", { name: "Ir para o login" })).toBeInTheDocument();
});

test("link sem uid ou token pede um novo", () => {
  abrirRedefinir("");

  expect(screen.getByRole("heading", { name: "Link inválido" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Pedir novo link" })).toBeInTheDocument();
});

test("confirmação diferente não chega na API", async () => {
  let chamou = false;
  servidor.use(
    http.post("/api/auth/redefinir-senha", () => {
      chamou = true;
      return HttpResponse.json({ detail: "x" });
    }),
  );
  abrirRedefinir();

  await preencherSenhas("Senha-nova-9x!Forte", "outra-coisa");

  expect(
    await screen.findByText("A confirmação não confere com a nova senha."),
  ).toBeInTheDocument();
  expect(chamou).toBe(false);
});

test("link expirado mostra o erro da API e deixa pedir outro", async () => {
  servidor.use(
    http.post("/api/auth/redefinir-senha", () =>
      HttpResponse.json({ detail: "Este link é inválido ou expirou." }, { status: 400 }),
    ),
  );
  abrirRedefinir();

  await preencherSenhas("Senha-nova-9x!Forte");

  expect(await screen.findByText("Este link é inválido ou expirou.")).toBeInTheDocument();
  await waitFor(() =>
    expect(screen.getByRole("link", { name: "Pedir um novo link" })).toBeInTheDocument(),
  );
});
