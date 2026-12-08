import { Navigate, Route, Routes } from "react-router";

import { RotaProtegida } from "@/auth/RotaProtegida";
import { Layout } from "@/components/Layout";
import { AdminLayout } from "@/pages/admin/AdminLayout";
import { Auditoria } from "@/pages/admin/Auditoria";
import { Escala } from "@/pages/admin/Escala";
import { Importar } from "@/pages/admin/Importar";
import { ImportarEscala } from "@/pages/admin/ImportarEscala";
import { MotivosAusencia } from "@/pages/admin/MotivosAusencia";
import { Punicoes } from "@/pages/admin/Punicoes";
import { Turmas } from "@/pages/admin/Turmas";
import { Tvs } from "@/pages/admin/Tvs";
import { Usuarios } from "@/pages/admin/Usuarios";
import { Cadetes } from "@/pages/cadetes/Cadetes";
import { Despachadas } from "@/pages/despachadas/Despachadas";
import { Despachar } from "@/pages/despachar/Despachar";
import { AConfirmar } from "@/pages/efetivo/AConfirmar";
import { Efetivo } from "@/pages/efetivo/Efetivo";
import { veEfetivo } from "@/lib/efetivo";
import { FazerControle } from "@/pages/efetivo/FazerControle";
import { Inicio } from "@/pages/inicio/Inicio";
import { Login } from "@/pages/login/Login";
import { Mappas } from "@/pages/mappas/Mappas";
import { MinhasAnotacoes } from "@/pages/minhas-anotacoes/MinhasAnotacoes";
import { NaoEncontrada } from "@/pages/NaoEncontrada";
import { Perfil } from "@/pages/perfil/Perfil";
import { EsqueciSenha } from "@/pages/recuperar-senha/EsqueciSenha";
import { RedefinirSenha } from "@/pages/recuperar-senha/RedefinirSenha";
import { TrocarSenha } from "@/pages/trocar-senha/TrocarSenha";
import { TvEfetivo } from "@/pages/tv/TvEfetivo";

export function Rotas() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/esqueci-senha" element={<EsqueciSenha />} />
      <Route path="/redefinir-senha" element={<RedefinirSenha />} />
      {/* A TV fica fora do layout e sem login: a chave no link é o acesso. */}
      <Route path="/tv/:chave" element={<TvEfetivo />} />
      <Route
        element={
          <RotaProtegida>
            <Layout />
          </RotaProtegida>
        }
      >
        <Route index element={<Inicio />} />
        <Route path="trocar-senha" element={<TrocarSenha />} />
        <Route path="perfil" element={<Perfil />} />
        <Route path="minhas-anotacoes" element={<MinhasAnotacoes />} />
        <Route path="mappas" element={<Mappas />} />
        <Route
          path="cadetes"
          element={
            <RotaProtegida permissao="anotacoes.anotar">
              <Cadetes />
            </RotaProtegida>
          }
        />
        <Route element={<RotaProtegida permitir={veEfetivo} />}>
          <Route path="efetivo" element={<Efetivo />} />
          <Route path="efetivo/controle/:tipo" element={<FazerControle />} />
          <Route path="efetivo/confirmar" element={<AConfirmar />} />
        </Route>
        <Route element={<RotaProtegida permissao="anotacoes.despachar" />}>
          <Route path="despachar" element={<Despachar />} />
          <Route path="despachadas" element={<Despachadas />} />
        </Route>
        <Route
          path="admin"
          element={
            <RotaProtegida permissao="contas.gerenciar_usuarios">
              <AdminLayout />
            </RotaProtegida>
          }
        >
          <Route index element={<Navigate to="usuarios" replace />} />
          <Route path="usuarios" element={<Usuarios />} />
          <Route path="turmas" element={<Turmas />} />
          <Route path="punicoes" element={<Punicoes />} />
          <Route path="importar" element={<Importar />} />
          <Route path="auditoria" element={<Auditoria />} />
          <Route element={<RotaProtegida permissao="efetivo.gerenciar_efetivo" />}>
            <Route path="escala" element={<Escala />} />
            <Route path="importar-escala" element={<ImportarEscala />} />
            <Route path="motivos-ausencia" element={<MotivosAusencia />} />
            <Route path="tvs" element={<Tvs />} />
          </Route>
        </Route>
        <Route path="*" element={<NaoEncontrada />} />
      </Route>
    </Routes>
  );
}
