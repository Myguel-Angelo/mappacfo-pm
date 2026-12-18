import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { Route } from "react-router";
import { beforeEach, expect, test } from "vitest";

import type { Escalado, MeuServico } from "@/api/tipos";
import { RotaProtegida } from "@/auth/RotaProtegida";
import { Inicio } from "@/pages/inicio/Inicio";
import { servidor } from "@/test/servidor";
import { renderizar, usuario } from "@/test/utils";

const turma = { id: 1, nome: "CFO I" };

function escalado(id: number, funcao: string, numerica: string, nome: string): Escalado {
  return {
    id,
    funcao,
    turno: "24h",
    cadete: { id: id + 100, numerica, nome_guerra: nome },
    cadete_anterior: null,
    permutada_por: null,
    permutada_em: null,
  };
}

let servico: MeuServico;
let enviados: unknown[];

beforeEach(() => {
  document.cookie = "csrftoken=abc";
  enviados = [];
  servico = {
    dia: "2026-12-17",
    minhas_funcoes: ["CAD de Dia"],
    pode_permutar: true,
    escalados: [
      escalado(1, "CAD de Dia", "1001", "Teste"),
      escalado(2, "Sentinela", "1002", "Silva"),
      escalado(3, "Plantonista de Alojamento", "1003", "Souza"),
    ],
  };
  servidor.use(
    http.get("/api/auth/me", () => HttpResponse.json(usuario())),
    http.get("/api/efetivo/meu-servico", () => HttpResponse.json(servico)),
    http.get("/api/efetivo/cadetes", () =>
      HttpResponse.json([
        { id: 101, numerica: "1001", nome: "Cadete Teste", nome_guerra: "Teste", turma },
        { id: 102, numerica: "1002", nome: "Cadete Silva", nome_guerra: "Silva", turma },
        { id: 103, numerica: "1003", nome: "Cadete Souza", nome_guerra: "Souza", turma },
        { id: 104, numerica: "1004", nome: "Cadete Lima", nome_guerra: "Lima", turma },
      ]),
    ),
    http.post("/api/efetivo/escala/2/permutar", async ({ request }) => {
      enviados.push(await request.json());
      const [, sentinela] = servico.escalados;
      const nova: Escalado = {
        ...sentinela,
        cadete: { id: 104, numerica: "1004", nome_guerra: "Lima" },
        cadete_anterior: sentinela.cadete,
        permutada_por: { id: 101, numerica: "1001", nome_guerra: "Teste" },
        permutada_em: "2026-12-17T10:00:00-03:00",
      };
      servico = { ...servico, escalados: servico.escalados.map((e) => (e.id === 2 ? nova : e)) };
      return HttpResponse.json([nova]);
    }),
  );
});

function abrir() {
  renderizar(
    <Route element={<RotaProtegida />}>
      <Route path="/" element={<Inicio />} />
    </Route>,
  );
}

test("CAD de Dia permuta uma função e ela ganha o selo", async () => {
  const pessoa = userEvent.setup();
  abrir();

  await pessoa.click(await screen.findByRole("button", { name: "Permutar Sentinela" }));
  const dialogo = await screen.findByRole("dialog");
  const select = await within(dialogo).findByRole("combobox");
  // Quem já está na função não aparece; quem está de serviço vem indicado.
  expect(within(select).queryByRole("option", { name: /1002/ })).not.toBeInTheDocument();
  expect(
    within(select).getByRole("option", { name: /1003.*de serviço: Plantonista/ }),
  ).toBeVisible();

  await pessoa.selectOptions(select, "103");
  expect(within(dialogo).getByText(/os dois trocam/)).toBeInTheDocument();
  await pessoa.selectOptions(select, "104");
  await pessoa.click(within(dialogo).getByRole("button", { name: "Permutar" }));

  await waitFor(() => expect(enviados).toEqual([{ cadete_id: 104 }]));
  expect(await screen.findByText("Permutado")).toBeInTheDocument();
  expect(screen.getByText(/1004 · Lima/)).toBeInTheDocument();
});

test("quem não é CAD de Dia nem AUX vê a equipe sem o botão de permutar", async () => {
  servico = { ...servico, minhas_funcoes: ["Sentinela"], pode_permutar: false };
  abrir();

  expect(await screen.findByText("De serviço hoje")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Permutar/ })).not.toBeInTheDocument();
});
