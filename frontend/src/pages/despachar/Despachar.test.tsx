import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { Route } from "react-router";
import { beforeEach, expect, test } from "vitest";

import type { Anotacao } from "@/api/tipos";
import { Despachar } from "@/pages/despachar/Despachar";
import { servidor } from "@/test/servidor";
import { renderizar } from "@/test/utils";

function anotacao(id: number, nome: string): Anotacao {
  return {
    id,
    tipo: "negativa",
    status: "notificada",
    motivo: `Motivo ${id}`,
    criada_em: "2026-12-17T10:00:00-03:00",
    cadete: { id: id + 100, numerica: String(id), nome, turma: null },
    autor: { id: 2, numerica: "oficial", nome: "Ten Oficial", perfil: "Oficial" },
    despacho: null,
    compensada_com_id: null,
    motivo_anulacao: "",
    anulada_em: null,
  };
}

let lista: Anotacao[];
let corpos: unknown[];

beforeEach(() => {
  document.cookie = "csrftoken=abc";
  lista = [anotacao(1, "Cadete Um"), anotacao(2, "Cadete Dois")];
  corpos = [];
  servidor.use(
    http.get("/api/turmas", () => HttpResponse.json([])),
    http.get("/api/anotacoes", () => HttpResponse.json({ items: lista, count: lista.length })),
    http.post("/api/anotacoes/excluir", async ({ request }) => {
      const corpo = (await request.json()) as { anotacao_ids: number[] };
      corpos.push(corpo);
      lista = lista.filter((a) => !corpo.anotacao_ids.includes(a.id));
      return HttpResponse.json({ quantidade: corpo.anotacao_ids.length });
    }),
  );
});

test("botão de apagar só aparece com anotação marcada e apaga sem justificativa", async () => {
  const usuario = userEvent.setup();
  renderizar(<Route path="/" element={<Despachar />} />);

  await screen.findByText("Motivo 1");
  expect(screen.queryByRole("button", { name: /apagar/i })).not.toBeInTheDocument();

  await usuario.click(screen.getByRole("checkbox", { name: "Selecionar anotação de Cadete Um" }));
  await usuario.click(screen.getByRole("button", { name: /apagar/i }));

  const dialogo = await screen.findByRole("dialog");
  expect(within(dialogo).queryByRole("textbox")).not.toBeInTheDocument();
  await usuario.click(within(dialogo).getByRole("button", { name: "Apagar (1)" }));

  await waitFor(() => expect(corpos).toEqual([{ anotacao_ids: [1] }]));
  await waitFor(() => expect(screen.queryByText("Motivo 1")).not.toBeInTheDocument());
  expect(screen.getByText("Motivo 2")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /apagar/i })).not.toBeInTheDocument();
});
