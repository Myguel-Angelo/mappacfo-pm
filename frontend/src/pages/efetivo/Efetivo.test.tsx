import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { Route } from "react-router";
import { beforeEach, expect, test } from "vitest";

import type { CadetePainel, Painel } from "@/api/tipos";
import { RotaProtegida } from "@/auth/RotaProtegida";
import { Efetivo } from "@/pages/efetivo/Efetivo";
import { FazerControle } from "@/pages/efetivo/FazerControle";
import { servidor } from "@/test/servidor";
import { renderizar, usuario } from "@/test/utils";

const DIAS = ["2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08"];

function cadete(dados: Partial<CadetePainel>): CadetePainel {
  return {
    id: 1,
    numerica: "01/24",
    nome_guerra: "Ana",
    nome: "Ana Lima",
    presente: true,
    motivo: null,
    local: "",
    retorno: null,
    historico: ["presente", "presente", "sem_registro", "presente", "sem_registro"],
    ...dados,
  };
}

const bruno = cadete({
  id: 10,
  numerica: "13/24",
  nome_guerra: "Bruno",
  nome: "Bruno Silva",
  presente: false,
  motivo: { id: 1, nome: "UPA" },
  local: "UPA da Cohab",
  historico: ["presente", "ausente", "ausente", "ausente", "sem_registro"],
});
const ana = cadete({ id: 11, numerica: "02/24" });

function painel(dados: Partial<Painel> = {}): Painel {
  return {
    dia: "2026-12-08",
    hoje: "2026-12-08",
    dias_historico: DIAS,
    registro: null,
    turmas: [
      { id: 3, nome: "CFO 3", efetivo: 2, presentes: 1, ausentes: 1, cadetes: [ana, bruno] },
    ],
    total: { efetivo: 2, presentes: 1, ausentes: 1 },
    pode_direto: false,
    pode_indireto: true,
    pode_ajustar: false,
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
      HttpResponse.json(usuario({ permissoes: ["efetivo.controlar_efetivo"], ve_efetivo: true })),
    ),
    http.get("/api/efetivo/controles", () => HttpResponse.json([])),
    http.get("/api/efetivo/motivos", () => HttpResponse.json([{ id: 1, nome: "UPA" }])),
    http.post("/api/efetivo/controles", async ({ request }) => {
      enviados.push(await request.json());
      return HttpResponse.json({}, { status: 201 });
    }),
  );
});

function abrir(dados: Partial<Painel>, em = "/efetivo") {
  servidor.use(http.get("/api/efetivo/painel", () => HttpResponse.json(painel(dados))));
  renderizar(
    <Route element={<RotaProtegida />}>
      <Route path="/efetivo" element={<Efetivo />} />
      <Route path="/efetivo/controle/:tipo" element={<FazerControle />} />
    </Route>,
    { em },
  );
}

test("quem não está escalado só propõe (indireto)", async () => {
  abrir({ pode_direto: false });
  expect(await screen.findByRole("link", { name: /Propor a chamada/ })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: /Fazer a chamada/ })).not.toBeInTheDocument();
  expect(
    screen.getByText("A chamada de hoje ainda não foi feita", { exact: false }),
  ).toBeInTheDocument();
});

test("o escalado faz a chamada; a grade mostra o cadete e os últimos dias", async () => {
  abrir({ pode_direto: true });
  expect(await screen.findByRole("link", { name: /Fazer a chamada de hoje/ })).toBeInTheDocument();
  expect(screen.getByText("Bruno")).toBeInTheDocument();
  expect(screen.getAllByText(/Últimos dias: 04\/12: presente, 05\/12: ausente/).length).toBe(1);
});

test("a chamada começa como estava e envia todos os ausentes", async () => {
  abrir({ pode_direto: true }, "/efetivo/controle/direto");

  expect(await screen.findByRole("button", { name: "Bruno: ausente" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Ana: presente" }));
  // Marcar ausente não escolhe motivo sozinho: Revisar fica bloqueado até escolher.
  expect(screen.getByText("Ana: escolha o motivo.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Revisar" })).toBeDisabled();
  await userEvent.selectOptions(screen.getAllByRole("combobox")[0], "1");
  await userEvent.type(screen.getAllByPlaceholderText("Hospital, UPA, casa…")[0], "Casa");

  await userEvent.click(screen.getByRole("button", { name: "Revisar" }));
  await userEvent.click(screen.getByRole("button", { name: "Gravar chamada" }));

  await waitFor(() => expect(enviados).toHaveLength(1));
  expect(enviados[0]).toEqual({
    tipo: "direto",
    dia: "2026-12-08", // o dia em que a chamada foi aberta
    ausencias: expect.arrayContaining([
      { cadete_id: 10, motivo_id: 1, local: "UPA da Cohab", retorno: null },
      { cadete_id: 11, motivo_id: 1, local: "Casa", retorno: null },
    ]),
  });
});

test("motivo desativado vem vazio e a busca acha numérica com letra", async () => {
  const comLetra = cadete({ id: 12, numerica: "10/23B", nome_guerra: "Ramalho" });
  abrir(
    {
      pode_direto: true,
      turmas: [
        {
          id: 3,
          nome: "CFO 3",
          efetivo: 3,
          presentes: 1,
          ausentes: 2,
          cadetes: [ana, comLetra, { ...bruno, motivo: { id: 99, nome: "Desativado" } }],
        },
      ],
    },
    "/efetivo/controle/direto",
  );
  expect(await screen.findByRole("button", { name: "Bruno: ausente" })).toBeInTheDocument();
  expect(screen.getByText("Bruno: escolha o motivo.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Revisar" })).toBeDisabled();

  await userEvent.type(screen.getByPlaceholderText(/Filtrar/), "10/23B");
  expect(screen.getByText("Ramalho")).toBeInTheDocument();
  expect(screen.queryByText("Ana")).not.toBeInTheDocument();
});
