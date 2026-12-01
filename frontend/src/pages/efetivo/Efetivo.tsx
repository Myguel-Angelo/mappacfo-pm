import { ClipboardCheck, ClipboardList, Inbox } from "lucide-react";
import { Link } from "react-router";

import { useControles, useSituacao } from "@/api/efetivo";
import type { Situacao } from "@/api/tipos";
import { temPermissao, useUsuario } from "@/auth/sessao";
import { Titulo } from "@/components/anotacoes";
import { Carregando, ErroCarregar } from "@/components/estados";
import { Button } from "@/components/ui/button";
import { formatarDataHora, formatarDiaDaSemana } from "@/lib/formato";
import { detalheAusencia, formatarHora } from "@/lib/efetivo";
import { Numeros, SeloControle } from "@/pages/efetivo/comum";

export function Efetivo() {
  const consulta = useSituacao();

  if (consulta.isPending) return <Carregando />;
  if (consulta.isError) {
    return <ErroCarregar erro={consulta.error} tentarDeNovo={() => void consulta.refetch()} />;
  }
  return <Painel situacao={consulta.data} />;
}

function Painel({ situacao }: { situacao: Situacao }) {
  const usuario = useUsuario();
  const controla = temPermissao(usuario, "efetivo.controlar_efetivo");

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Titulo>Efetivo</Titulo>
        <p className="text-sm text-muted-foreground">
          Serviço de <span className="capitalize">{formatarDiaDaSemana(situacao.dia_servico)}</span>
          {" · "}
          {situacao.atualizado_em
            ? `último controle às ${formatarHora(situacao.atualizado_em)} de ${formatarDataHora(situacao.atualizado_em).slice(0, 5)}`
            : "nenhum controle feito ainda"}
        </p>
      </div>

      {(controla || situacao.pode_decidir) && (
        <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
          {situacao.pode_direto && (
            <Button asChild variant="sucesso" size="lg">
              <Link to="/efetivo/controle/direto">
                <ClipboardCheck aria-hidden /> Controle direto
              </Link>
            </Button>
          )}
          {controla && (
            <Button asChild variant="outline" size="lg">
              <Link to="/efetivo/controle/indireto">
                <ClipboardList aria-hidden /> Controle indireto
              </Link>
            </Button>
          )}
          {situacao.pode_decidir && situacao.pendentes > 0 && (
            <Button asChild variant="outline" size="lg">
              <Link to="/efetivo/confirmar">
                <Inbox aria-hidden /> A confirmar ({situacao.pendentes})
              </Link>
            </Button>
          )}
        </div>
      )}
      {controla && !situacao.pode_direto && (
        <p className="text-sm text-muted-foreground">
          O controle direto aparece para quem está escalado hoje como CAD de Dia ou AUX de Oficial.
          O indireto fica pendente até um deles ou o administrador confirmar.
        </p>
      )}

      <section aria-labelledby="total-geral" className="rounded-lg border p-4">
        <h2 id="total-geral" className="mb-3 font-bold text-primary">
          Total geral
        </h2>
        <Numeros {...situacao.total} />
      </section>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {situacao.turmas.map((turma) => (
          <section
            key={turma.id}
            aria-labelledby={`turma-${turma.id}`}
            className="rounded-lg border p-4"
          >
            <h2 id={`turma-${turma.id}`} className="mb-3 font-bold text-primary">
              {turma.nome}
            </h2>
            <Numeros
              efetivo={turma.efetivo}
              presentes={turma.presentes}
              ausentes={turma.ausentes.length}
            />
            {turma.ausentes.length > 0 && (
              <ul className="mt-3 flex flex-col gap-2 text-sm">
                {turma.ausentes.map((a) => (
                  <li key={a.cadete.id}>
                    <strong>
                      {a.cadete.numerica} · {a.cadete.nome_guerra}
                    </strong>
                    <span className="block text-muted-foreground">{detalheAusencia(a)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        ))}
      </div>

      <section aria-labelledby="de-servico">
        <h2 id="de-servico" className="mb-2 font-bold text-primary">
          De serviço
        </h2>
        {situacao.escalados.length === 0 ? (
          <p className="text-sm text-muted-foreground">Ninguém na escala deste dia.</p>
        ) : (
          <ul className="grid gap-1 text-sm sm:grid-cols-2">
            {situacao.escalados.map((e) => (
              <li key={`${e.cadete.id}-${e.funcao}`}>
                <span className="text-muted-foreground">{e.funcao}:</span> {e.cadete.numerica} ·{" "}
                {e.cadete.nome_guerra}
              </li>
            ))}
          </ul>
        )}
      </section>

      <UltimosControles />
    </div>
  );
}

function UltimosControles() {
  const consulta = useControles();
  if (consulta.isPending || consulta.isError || consulta.data.length === 0) return null;
  return (
    <section aria-labelledby="ultimos-controles">
      <h2 id="ultimos-controles" className="mb-2 font-bold text-primary">
        Últimos controles
      </h2>
      <ul className="flex flex-col gap-2 text-sm">
        {consulta.data.slice(0, 5).map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-2">
            <SeloControle status={c.status} />
            <span>
              {c.tipo === "direto" ? "Direto" : "Indireto"} de {c.feito_por.nome_guerra},{" "}
              {formatarDataHora(c.feito_em)} · {c.ausencias.length} ausente(s)
            </span>
            {c.status === "rejeitado" && (
              <span className="w-full text-muted-foreground">Motivo: {c.motivo_rejeicao}</span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
