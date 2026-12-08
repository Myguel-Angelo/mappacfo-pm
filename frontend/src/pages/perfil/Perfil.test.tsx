import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { Route } from "react-router";
import { beforeEach, expect, test, vi } from "vitest";

import type { Me } from "@/api/tipos";
import { RotaProtegida } from "@/auth/RotaProtegida";
import { Perfil } from "@/pages/perfil/Perfil";
import { servidor } from "@/test/servidor";
import { renderizar, usuario } from "@/test/utils";

const COM_FOTO = "/api/auth/me/foto?v=abc";

let enviados: string[];
let removidos: number;
let atual: Me;

beforeEach(() => {
  document.cookie = "csrftoken=abc";
  enviados = [];
  removidos = 0;
  atual = usuario();
  // jsdom não tem URL.createObjectURL
  URL.createObjectURL = vi.fn(() => "blob:previa");
  URL.revokeObjectURL = vi.fn();
  servidor.use(
    http.get("/api/auth/me", () => HttpResponse.json(atual)),
    http.post("/api/auth/me/foto", ({ request }) => {
      // O FormData do jsdom não passa pelo parser do Node: confere só que foi multipart.
      enviados.push(request.headers.get("content-type") ?? "");
      atual = usuario({ foto_url: COM_FOTO });
      return HttpResponse.json(atual);
    }),
    http.delete("/api/auth/me/foto", () => {
      removidos += 1;
      atual = usuario();
      return HttpResponse.json(atual);
    }),
  );
});

async function abrir() {
  renderizar(
    <Route
      path="/perfil"
      element={
        <RotaProtegida>
          <Perfil />
        </RotaProtegida>
      }
    />,
    { em: "/perfil" },
  );
  await screen.findByRole("heading", { name: "Minha foto" });
}

function arquivo(nome: string, tipo: string, bytes = 1000) {
  return new File([new Uint8Array(bytes)], nome, { type: tipo });
}

test("escolhe, vê a prévia e salva a foto", async () => {
  await abrir();

  await userEvent.upload(
    screen.getByLabelText(/Escolher uma foto/),
    arquivo("eu.png", "image/png"),
  );
  expect(screen.getByText("Prévia")).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: /Salvar foto/ }));

  await waitFor(() => expect(enviados).toHaveLength(1));
  expect(enviados[0]).toContain("multipart/form-data");
  expect(await screen.findByRole("button", { name: /Remover foto/ })).toBeInTheDocument();
  expect(screen.queryByText("Prévia")).not.toBeInTheDocument();
});

test("recusa na hora o que passa de 2 MB, sem chamar a API", async () => {
  await abrir();

  await userEvent.upload(
    screen.getByLabelText(/Escolher uma foto/),
    arquivo("grande.jpg", "image/jpeg", 2 * 1024 * 1024 + 1),
  );

  expect(screen.getByRole("alert")).toHaveTextContent("A foto passa de 2 MB.");
  expect(screen.queryByRole("button", { name: /Salvar foto/ })).not.toBeInTheDocument();
  expect(enviados).toHaveLength(0);
});

test("recusa o que não é JPG, PNG ou WebP", async () => {
  await abrir();

  // `applyAccept: false`: o teste manda o arquivo errado mesmo com o accept do input
  await userEvent
    .setup({ applyAccept: false })
    .upload(screen.getByLabelText(/Escolher uma foto/), arquivo("a.gif", "image/gif"));

  expect(screen.getByRole("alert")).toHaveTextContent("Use uma foto JPG, PNG ou WebP.");
});

test("cancelar descarta a escolha", async () => {
  await abrir();
  await userEvent.upload(
    screen.getByLabelText(/Escolher uma foto/),
    arquivo("eu.png", "image/png"),
  );

  await userEvent.click(screen.getByRole("button", { name: "Cancelar" }));

  expect(screen.queryByText("Prévia")).not.toBeInTheDocument();
  expect(enviados).toHaveLength(0);
});

test("mostra o erro da API quando o envio falha", async () => {
  servidor.use(
    http.post("/api/auth/me/foto", () =>
      HttpResponse.json({ detail: "Não foi possível ler esta imagem." }, { status: 400 }),
    ),
  );
  await abrir();
  await userEvent.upload(
    screen.getByLabelText(/Escolher uma foto/),
    arquivo("eu.png", "image/png"),
  );

  await userEvent.click(screen.getByRole("button", { name: /Salvar foto/ }));

  expect(await screen.findByText("Não foi possível ler esta imagem.")).toBeInTheDocument();
});

test("remove a foto atual", async () => {
  atual = usuario({ foto_url: COM_FOTO });
  await abrir();

  await userEvent.click(await screen.findByRole("button", { name: /Remover foto/ }));

  await waitFor(() => expect(removidos).toBe(1));
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: /Remover foto/ })).not.toBeInTheDocument(),
  );
});

test("sem foto não oferece remover", async () => {
  await abrir();

  expect(screen.queryByRole("button", { name: /Remover foto/ })).not.toBeInTheDocument();
});
