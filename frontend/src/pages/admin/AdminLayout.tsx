import { NavLink, Outlet } from "react-router";

import type { Permissao } from "@/api/tipos";
import { temPermissao, useUsuario } from "@/auth/sessao";
import { cn } from "@/lib/utils";

const ABAS: { rota: string; rotulo: string; permissao?: Permissao }[] = [
  { rota: "usuarios", rotulo: "Usuários" },
  { rota: "turmas", rotulo: "Turmas" },
  { rota: "punicoes", rotulo: "Punições" },
  { rota: "importar", rotulo: "Importar cadetes" },
  { rota: "escala", rotulo: "Escala", permissao: "efetivo.gerenciar_efetivo" },
  {
    rota: "importar-escala",
    rotulo: "Importar escala",
    permissao: "efetivo.gerenciar_efetivo",
  },
  {
    rota: "motivos-ausencia",
    rotulo: "Motivos de ausência",
    permissao: "efetivo.gerenciar_efetivo",
  },
  { rota: "tvs", rotulo: "TVs", permissao: "efetivo.gerenciar_efetivo" },
  { rota: "auditoria", rotulo: "Auditoria" },
];

export function AdminLayout() {
  const usuario = useUsuario();
  const abas = ABAS.filter((aba) => !aba.permissao || temPermissao(usuario, aba.permissao));
  return (
    <>
      <p className="mb-1 text-sm font-bold tracking-wide text-muted-foreground uppercase">
        Administração
      </p>
      {/* No celular as abas rolam na horizontal em vez de quebrar a linha. */}
      <nav
        aria-label="Seções da administração"
        className="-mx-1 mb-6 overflow-x-auto overflow-y-hidden [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      >
        <ul className="flex min-w-max gap-1 border-b border-black/10 px-1">
          {abas.map((aba) => (
            <li key={aba.rota}>
              <NavLink
                to={aba.rota}
                className={({ isActive }) =>
                  cn(
                    "-mb-px block border-b-2 px-3 py-2 text-sm font-bold",
                    isActive
                      ? "border-primary text-primary"
                      : "border-transparent text-muted-foreground hover:text-primary",
                  )
                }
              >
                {aba.rotulo}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <Outlet />
    </>
  );
}
