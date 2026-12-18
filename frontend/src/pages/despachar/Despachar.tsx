import { Ban, Gavel, Scale, Trash2, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useAnotacoes, useExcluir, useTurmas } from "@/api/anotacoes";
import type { Anotacao } from "@/api/tipos";
import {
  FiltroTurma,
  SeloTipo,
  TabelaResponsiva,
  Titulo,
  type Coluna,
  type Selecao,
} from "@/components/anotacoes";
import { Carregando, ErroCarregar, Vazio } from "@/components/estados";
import { Paginacao } from "@/components/paginacao";
import { Button } from "@/components/ui/button";
import { formatarDataHora, pessoaComPerfil } from "@/lib/formato";
import { DialogConfirmar } from "@/pages/admin/comum";
import { DialogAnular, DialogDespacho, DialogPositiva } from "@/pages/despachar/dialogos";

type Acao = { tipo: "despachar" | "positiva" | "anular"; anotacao: Anotacao };

/** Agrupa por turma mantendo a ordem da API (positivas primeiro, numérica, data). */
function porTurma(itens: Anotacao[]) {
  const grupos = new Map<string, Anotacao[]>();
  for (const item of itens) {
    const turma = item.cadete.turma?.nome ?? "Sem turma";
    grupos.set(turma, [...(grupos.get(turma) ?? []), item]);
  }
  return [...grupos].sort(([a], [b]) => a.localeCompare(b, "pt-BR"));
}

export function Despachar() {
  const [turmaId, setTurmaId] = useState<number>();
  const [pagina, setPagina] = useState(1);
  const [acao, setAcao] = useState<Acao | null>(null);
  const turmas = useTurmas();
  const consulta = useAnotacoes({ status: "notificada", turma_id: turmaId, page: pagina });
  // Marcadas para apagar: valem entre páginas e turmas, até apagar ou limpar.
  const [marcadas, setMarcadas] = useState<Map<number, Anotacao>>(() => new Map());

  const selecao: Selecao<Anotacao> = {
    marcados: new Set(marcadas.keys()),
    rotulo: (a) => `Selecionar anotação de ${a.cadete.nome}`,
    onChange: (itens, marcado) =>
      setMarcadas((atual) => {
        const novo = new Map(atual);
        for (const a of itens) {
          if (marcado) novo.set(a.id, a);
          else novo.delete(a.id);
        }
        return novo;
      }),
  };

  const colunas: Coluna<Anotacao>[] = [
    {
      titulo: "Cadete",
      className: "md:w-48",
      celula: (a) => (
        <>
          <span className="font-bold">{a.cadete.numerica}</span> {a.cadete.nome}
        </>
      ),
    },
    { titulo: "Tipo", className: "md:w-24", celula: (a) => <SeloTipo tipo={a.tipo} /> },
    { titulo: "Motivo", celula: (a) => <span className="whitespace-pre-line">{a.motivo}</span> },
    { titulo: "Quem anotou", className: "md:w-44", celula: (a) => pessoaComPerfil(a.autor) },
    { titulo: "Data", className: "md:w-36", celula: (a) => formatarDataHora(a.criada_em) },
    {
      titulo: "Ações",
      acoes: true,
      celula: (a) => (
        <>
          {a.tipo === "negativa" ? (
            <Button
              size="sm"
              variant="sucesso"
              onClick={() => setAcao({ tipo: "despachar", anotacao: a })}
            >
              <Gavel aria-hidden /> Despachar
            </Button>
          ) : (
            <Button
              size="sm"
              variant="sucesso"
              onClick={() => setAcao({ tipo: "positiva", anotacao: a })}
            >
              <Scale aria-hidden /> Compensar
            </Button>
          )}
          <Button
            size="sm"
            variant="destructive"
            onClick={() => setAcao({ tipo: "anular", anotacao: a })}
          >
            <Ban aria-hidden /> Anular
          </Button>
        </>
      ),
    },
  ];

  function fechar() {
    setAcao(null);
  }

  return (
    <>
      <Titulo>Anotações para despachar</Titulo>
      <div className="mb-4">
        <FiltroTurma
          turmas={turmas.data}
          valor={turmaId}
          onChange={(id) => {
            setTurmaId(id);
            setPagina(1);
          }}
        />
      </div>

      {consulta.isPending ? (
        <Carregando />
      ) : consulta.isError ? (
        <ErroCarregar erro={consulta.error} tentarDeNovo={() => void consulta.refetch()} />
      ) : consulta.data.count === 0 ? (
        <Vazio>Nenhuma anotação para despachar!</Vazio>
      ) : (
        <div className="flex flex-col gap-6">
          <p className="text-sm text-muted-foreground">
            {consulta.data.count} {consulta.data.count === 1 ? "anotação" : "anotações"} aguardando
            despacho.
          </p>
          {porTurma(consulta.data.items).map(([turma, itens]) => (
            <section key={turma} aria-labelledby={`turma-${turma}`}>
              <h2 id={`turma-${turma}`} className="mb-2 text-lg font-bold text-primary">
                {turma}
              </h2>
              <TabelaResponsiva
                itens={itens}
                colunas={colunas}
                chave={(a) => a.id}
                legenda={`Anotações notificadas da turma ${turma}`}
                selecao={selecao}
              />
            </section>
          ))}
          <Paginacao pagina={pagina} total={consulta.data.count} onChange={setPagina} />
        </div>
      )}

      <ApagarSelecionadas
        anotacoes={[...marcadas.values()]}
        onConcluir={() => setMarcadas(new Map())}
      />

      <DialogDespacho
        anotacao={acao?.tipo === "despachar" ? acao.anotacao : null}
        onClose={fechar}
      />
      <DialogPositiva
        anotacao={acao?.tipo === "positiva" ? acao.anotacao : null}
        onClose={fechar}
      />
      <DialogAnular anotacao={acao?.tipo === "anular" ? acao.anotacao : null} onClose={fechar} />
    </>
  );
}

// Mesmo limite do ExcluirIn na API.
const MAXIMO_POR_VEZ = 500;

/** Barra presa ao rodapé enquanto houver anotação marcada; apaga após confirmar. */
function ApagarSelecionadas({
  anotacoes,
  onConcluir,
}: {
  anotacoes: Anotacao[];
  onConcluir: () => void;
}) {
  const [confirmando, setConfirmando] = useState(false);
  const excluir = useExcluir();

  if (anotacoes.length === 0) return null;
  const demais = anotacoes.length > MAXIMO_POR_VEZ;

  function fechar() {
    setConfirmando(false);
    excluir.reset();
  }

  function confirmar() {
    excluir.mutate(
      anotacoes.map((a) => a.id),
      {
        onSuccess: ({ quantidade }) => {
          toast.success(
            quantidade === 1 ? "1 anotação apagada." : `${quantidade} anotações apagadas.`,
          );
          // A seleção vale entre páginas: alguma pode ter sido despachada ou anulada depois.
          const ignoradas = anotacoes.length - quantidade;
          if (ignoradas > 0) {
            toast.info(
              ignoradas === 1
                ? "1 selecionada já não estava pendente e ficou como estava."
                : `${ignoradas} selecionadas já não estavam pendentes e ficaram como estavam.`,
            );
          }
          fechar();
          onConcluir();
        },
      },
    );
  }

  const visiveis = anotacoes.slice(0, 8);
  return (
    <>
      <section
        aria-label="Ações nas anotações selecionadas"
        className="sticky bottom-3 z-10 mt-4 flex flex-wrap items-center gap-2 rounded-lg border border-primary/30 bg-card p-3 shadow-lg"
      >
        <p className="w-full text-sm font-bold sm:mr-auto sm:w-auto">
          {anotacoes.length} {anotacoes.length === 1 ? "selecionada" : "selecionadas"}
        </p>
        <Button
          size="sm"
          variant="destructive"
          disabled={demais}
          title={demais ? `Apague no máximo ${MAXIMO_POR_VEZ} por vez` : undefined}
          onClick={() => setConfirmando(true)}
        >
          <Trash2 aria-hidden /> Apagar
        </Button>
        <Button size="sm" variant="ghost" onClick={onConcluir}>
          <X aria-hidden /> Limpar seleção
        </Button>
      </section>

      <DialogConfirmar
        aberto={confirmando}
        titulo={anotacoes.length === 1 ? "Apagar anotação" : "Apagar anotações"}
        rotulo={`Apagar (${anotacoes.length})`}
        perigo
        pendente={excluir.isPending}
        erro={excluir.error}
        onConfirmar={confirmar}
        onClose={fechar}
      >
        <p>As anotações abaixo deixam de aparecer no sistema.</p>
        <ul className="list-inside list-disc text-sm text-foreground">
          {visiveis.map((a) => (
            <li key={a.id}>
              {a.cadete.numerica} {a.cadete.nome}: {a.motivo.slice(0, 60)}
              {a.motivo.length > 60 && "…"}
            </li>
          ))}
          {anotacoes.length > visiveis.length && (
            <li className="list-none text-muted-foreground">
              e mais {anotacoes.length - visiveis.length}
            </li>
          )}
        </ul>
      </DialogConfirmar>
    </>
  );
}
