import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { Route } from "react-router";
import { beforeEach, expect, test } from "vitest";

import type { CadeteEfetivo, Situacao } from "@/api/tipos";
import { RotaProtegida } from "@/auth/RotaProtegida";
import { Efetivo } from "@/pages/efetivo/Efetivo";
import { FazerControle } from "@/pages/efetivo/FazerControle";
import { servidor } from "@/test/servidor";
import { renderizar, usuario } from "@/test/utils";

const bruno: CadeteEfetivo = {
  id: 10,
  numerica: "13/25",
  nome: "Bruno Silva",
  nome_guerra: "Bruno",
  turma: { id: 2, nome: "CFO 2" },
};
const ana: CadeteEfetivo = {
  ...bruno,
  id: 11,
  numerica: "14/25",
  nome: "Ana Lima",
  nome_guerra: "Ana",
};

function situacao(dados: Partial<Situacao> = {}): Situacao {
  return {
    atualizado_em: "2026-11-30T09:42:00-03:00",
    dia_servico: "2026-11-30",
    turmas: [
      {
        id: 2,
        nome: "CFO 2",
        efetivo: 2,
        presentes: 1,
        ausentes: [
          {
            cadete: bruno,
            motivo: { id: 1, nome: "UPA" },
            local: "UPA da Cohab",
            retorno: null,
          },
        ],
      },
    ],
    total: { efetivo: 2, presentes: 1, ausentes: 1 },
    pode_direto: false,
    pode_decidir: false,
    pendentes: 0,
    escalados: [],
    ...dados,
  };
}

let enviados: unknown[];

beforeEach(() => {
  document.cookie = "csrftoken=abc";
  enviados = [];
  servidor.use(
    http.get("/api/auth/me", () =>
      HttpResponse.json(usuario({ permissoes: ["efetivo.controlar_efetivo"] })),
    ),
    http.get("/api/efetivo/controles", () => HttpResponse.json([])),
    http.get("/api/efetivo/cadetes", () => HttpResponse.json([bruno, ana])),
    http.get("/api/efetivo/motivos", () => HttpResponse.json([{ id: 1, nome: "UPA" }])),
    http.post("/api/efetivo/controles", async ({ request }) => {
      enviados.push(await request.json());
      return HttpResponse.json({}, { status: 201 });
    }),
  );
});

function abrir(dados: Partial<Situacao>, em = "/efetivo") {
  servidor.use(http.get("/api/efetivo/situacao", () => HttpResponse.json(situacao(dados))));
  renderizar(
    <Route element={<RotaProtegida />}>
      <Route path="/efetivo" element={<Efetivo />} />
      <Route path="/efetivo/controle/:tipo" element={<FazerControle />} />
    </Route>,
    { em },
  );
}

test("quem não está escalado vê só o controle indireto", async () => {
  abrir({ pode_direto: false });
  expect(await screen.findByRole("link", { name: /Controle indireto/ })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /Controle direto/ })).not.toBeInTheDocument();
  expect(screen.getByText("13/25 · Bruno")).toBeInTheDocument();
});

test("o escalado vê o controle direto", async () => {
  abrir({ pode_direto: true });
  expect(await screen.findByRole("link", { name: /Controle direto/ })).toBeInTheDocument();
});

test("o controle começa com a situação atual e envia a lista completa", async () => {
  abrir({ pode_direto: true }, "/efetivo/controle/direto");

  expect(await screen.findByText("Fora da unidade (1)")).toBeInTheDocument();
  await userEvent.type(screen.getByPlaceholderText("Nome de guerra ou numérica"), "ana");
  await userEvent.click(screen.getByRole("button", { name: /14\/25 · Ana/ }));
  // O segundo "onde está" é o de Ana (o de Bruno já vem preenchido).
  await userEvent.type(screen.getAllByPlaceholderText("Hospital, UPA, casa…")[1], "Casa");

  await userEvent.click(screen.getByRole("button", { name: "Revisar" }));
  await userEvent.click(screen.getByRole("button", { name: "Enviar controle" }));

  await waitFor(() => expect(enviados).toHaveLength(1));
  expect(enviados).toEqual([
    {
      tipo: "direto",
      ausencias: [
        { cadete_id: 10, motivo_id: 1, local: "UPA da Cohab", retorno: null },
        { cadete_id: 11, motivo_id: 1, local: "Casa", retorno: null },
      ],
    },
  ]);
});
