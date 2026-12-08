import { beforeEach, expect, test } from "vitest";

import {
  dataValida,
  diasEntre,
  gravarReferenciaEscala,
  lerReferenciaEscala,
  nomeDoDia,
  semanaQueContem,
  tercaDaSemana,
} from "@/lib/escala";

beforeEach(() => localStorage.clear());

test("terça da semana da escala", () => {
  expect(tercaDaSemana("2026-12-07")).toBe("2026-12-01"); // segunda: semana que começou na terça
  expect(tercaDaSemana("2026-12-08")).toBe("2026-12-08");
  expect(tercaDaSemana("2026-12-13")).toBe("2026-12-08");
});

test("semana que contém hoje, contada a partir da referência", () => {
  // Referência numa quinta (26/11): as semanas vão de quinta a quarta.
  expect(semanaQueContem("2026-11-26", "2026-12-07")).toBe("2026-12-03");
  expect(semanaQueContem("2026-11-26", "2026-12-03")).toBe("2026-12-03");
  expect(semanaQueContem("2026-11-26", "2026-12-02")).toBe("2026-11-26");
  // Referência no futuro: volta semanas inteiras até a que contém o dia.
  expect(semanaQueContem("2026-12-24", "2026-12-07")).toBe("2026-12-03");
  expect(diasEntre("2026-12-31", "2027-01-01")).toBe(1);
  expect(nomeDoDia("2026-12-08")).toBe("terça");
});

test("a escolha fica guardada por usuário", () => {
  gravarReferenciaEscala("admin-a", "2026-11-26");
  expect(lerReferenciaEscala("admin-a")).toBe("2026-11-26");
  expect(lerReferenciaEscala("admin-b")).toBeNull();
  gravarReferenciaEscala("admin-a", null);
  expect(lerReferenciaEscala("admin-a")).toBeNull();
});

test("ano incompleto, enquanto se digita, não vale como data", () => {
  expect(dataValida("2026-12-03")).toBe(true);
  for (const parcial of ["0002-12-03", "0202-12-03", "2026-02-31", "20262-12-03", ""]) {
    expect(dataValida(parcial)).toBe(false);
  }
  localStorage.setItem("mappa:escala:ver-a-partir-de:admin-a", "0202-12-03");
  expect(lerReferenciaEscala("admin-a")).toBeNull();
});

test("somar dias mantém o ano com 4 dígitos", async () => {
  const { somarDias } = await import("@/lib/formato");
  expect(somarDias("0202-12-03", 1)).toBe("0202-12-04");
  expect(somarDias("2026-12-31", 1)).toBe("2027-01-01");
});
