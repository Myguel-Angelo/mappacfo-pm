import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { Route } from "react-router";
import { expect, test } from "vitest";

import type { TvEfetivo as Dados } from "@/api/tipos";
import { TvEfetivo } from "@/pages/tv/TvEfetivo";
import { servidor } from "@/test/servidor";
import { renderizar } from "@/test/utils";

const dados: Dados = {
  nome_tv: "TV do corpo da guarda",
  atualizado_em: "2026-11-30T09:42:00-03:00",
  dia_servico: "2026-11-30",
  turmas: [
    {
      nome: "CFO 1",
      efetivo: 35,
      presentes: 33,
      ausentes: [
        { numerica: "01/26", nome_guerra: "Eduardo Reis", motivo: "UPA" },
        { numerica: "02/26", nome_guerra: "Eberson", motivo: "Atestado médico" },
      ],
    },
  ],
  total: { efetivo: 35, presentes: 33, ausentes: 2 },
};

function abrir() {
  return renderizar(<Route path="/tv/:chave" element={<TvEfetivo />} />, { em: "/tv/abc" });
}

test("mostra a turma, os ausentes com motivo e o total, sem login", async () => {
  servidor.use(http.get("/api/tv/abc/efetivo", () => HttpResponse.json(dados)));
  abrir();
  expect(await screen.findByRole("heading", { name: "CFO 1" })).toBeInTheDocument();
  expect(screen.getByText("Eduardo Reis")).toBeInTheDocument();
  expect(screen.getByText("— Atestado médico")).toBeInTheDocument();
  expect(screen.getByText("TOTAL GERAL")).toBeInTheDocument();
});

test("chave revogada mostra o aviso", async () => {
  servidor.use(
    http.get("/api/tv/abc/efetivo", () =>
      HttpResponse.json({ detail: "TV não encontrada ou revogada." }, { status: 404 }),
    ),
  );
  abrir();
  expect(await screen.findByText(/TV não encontrada ou revogada/)).toBeInTheDocument();
});

test("se a consulta falha, mantém os últimos dados e avisa", async () => {
  let falhar = false;
  servidor.use(
    http.get("/api/tv/abc/efetivo", () =>
      falhar ? HttpResponse.error() : HttpResponse.json(dados),
    ),
  );
  const { queryClient } = abrir();
  expect(await screen.findByRole("heading", { name: "CFO 1" })).toBeInTheDocument();

  falhar = true;
  await queryClient.refetchQueries({ queryKey: ["tv", "abc"] }).catch(() => undefined);

  expect(await screen.findByText(/Sem conexão desde/)).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "CFO 1" })).toBeInTheDocument();
});
