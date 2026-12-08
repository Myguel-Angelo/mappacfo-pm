import { act, screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { Route } from "react-router";
import { afterEach, expect, test, vi } from "vitest";

import type { TvEfetivo as Dados } from "@/api/tipos";
import { SEGUNDOS_POR_TURMA, TvEfetivo } from "@/pages/tv/TvEfetivo";
import { servidor } from "@/test/servidor";
import { renderizar } from "@/test/utils";

const historico = ["presente", "presente", "ausente", "sem_registro", "ausente"] as const;

const dados: Dados = {
  nome_tv: "TV do corpo da guarda",
  dia: "2026-12-08",
  dias_historico: ["2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08"],
  atualizado_em: "2026-12-08T09:42:00-03:00",
  turmas: [
    {
      nome: "CFO 1",
      efetivo: 2,
      presentes: 1,
      ausentes: 1,
      cadetes: [
        {
          numerica: "01/26",
          nome_guerra: "Eduardo",
          presente: true,
          motivo: null,
          historico: [...historico],
        },
        {
          numerica: "02/26",
          nome_guerra: "Eberson",
          presente: false,
          motivo: "UPA",
          historico: [...historico],
        },
      ],
    },
    {
      nome: "CFO 2",
      efetivo: 1,
      presentes: 1,
      ausentes: 0,
      cadetes: [
        {
          numerica: "01/25",
          nome_guerra: "Ingrid",
          presente: true,
          motivo: null,
          historico: [...historico],
        },
      ],
    },
  ],
  total: { efetivo: 3, presentes: 2, ausentes: 1 },
};

afterEach(() => vi.useRealTimers());

function abrir() {
  return renderizar(<Route path="/tv/:chave" element={<TvEfetivo />} />, { em: "/tv/abc" });
}

test("uma página por turma, com a grade, o motivo e o total, sem login", async () => {
  servidor.use(http.get("/api/tv/abc/efetivo", () => HttpResponse.json(dados)));
  abrir();
  expect(await screen.findByRole("heading", { name: "CFO 1" })).toBeInTheDocument();
  expect(screen.getByText("Eberson")).toBeInTheDocument();
  expect(screen.getByText("UPA")).toBeInTheDocument();
  expect(screen.getByText("TOTAL GERAL")).toBeInTheDocument();
  expect(screen.queryByText("Ingrid")).not.toBeInTheDocument(); // está na próxima página
});

test("troca de turma a cada 30 segundos", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  servidor.use(http.get("/api/tv/abc/efetivo", () => HttpResponse.json(dados)));
  abrir();
  expect(await screen.findByRole("heading", { name: "CFO 1" })).toBeInTheDocument();
  await act(async () => {
    vi.advanceTimersByTime(SEGUNDOS_POR_TURMA * 1000);
  });
  expect(screen.getByRole("heading", { name: "CFO 2" })).toBeInTheDocument();
  expect(screen.getByText("Ingrid")).toBeInTheDocument();
});

test("avisa quando a chamada de hoje ainda não foi feita", async () => {
  servidor.use(
    http.get("/api/tv/abc/efetivo", () => HttpResponse.json({ ...dados, atualizado_em: null })),
  );
  abrir();
  expect(await screen.findByText("Efetivo ainda não realizado hoje")).toBeInTheDocument();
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
