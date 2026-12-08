import { AlertTriangle, FileUp, Pencil, Plus, Undo2, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import {
  useConfirmarEscala,
  useEditarLinhaEscala,
  useIncluirLinhaEscala,
  usePreviaEscala,
} from "@/api/efetivo";
import { mensagemDeErro } from "@/api/erros";
import type { DiaEscala, ImportacaoEscala, LinhaEscala } from "@/api/tipos";
import { TabelaResponsiva, Titulo, type Coluna } from "@/components/anotacoes";
import { ErroFormulario } from "@/components/formulario";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { diasDoPeriodo } from "@/lib/escala";
import { formatarData, formatarDataHora, formatarDiaDaSemana, ROTULO_TURNO } from "@/lib/formato";
import { cn } from "@/lib/utils";
import { AbasDosDias, FormularioLinha, type Situacao } from "@/pages/admin/escalaComum";

const SELO: Record<LinhaEscala["acao"], [string, string]> = {
  ok: ["Ok", "bg-green-100 text-green-900"],
  aviso: ["Conferir", "bg-amber-100 text-amber-900"],
  erro: ["Fica de fora", "bg-red-100 text-red-900"],
  removida: ["Tirada", "bg-muted text-muted-foreground"],
};

function situacaoDoDia(dia: DiaEscala): Situacao {
  if (dia.erro > 0) return "erro";
  if (dia.aviso > 0 || dia.avisos.length > 0) return "aviso";
  return dia.ok > 0 ? "ok" : "vazio";
}

type Editando = { tipo: "linha"; linha: LinhaEscala } | { tipo: "nova"; data: string };

export function ImportarEscala() {
  const criarPrevia = usePreviaEscala();
  const confirmar = useConfirmarEscala();
  const [arquivo, setArquivo] = useState<File | null>(null);
  // A prévia muda a cada correção: a resposta de cada edição substitui a anterior.
  const [previa, setPrevia] = useState<ImportacaoEscala | null>(null);

  function enviar(evento: React.FormEvent) {
    evento.preventDefault();
    if (!arquivo) return;
    confirmar.reset();
    criarPrevia.mutate(arquivo, { onSuccess: setPrevia });
  }

  return (
    <>
      <Titulo>Importar a escala da semana</Titulo>
      <p className="mb-4 text-sm text-muted-foreground">
        Envie o PDF da escala de serviço que a P/1 publica. O sistema lê as linhas dos cadetes (Cad
        PM), casa cada um com o cadastro pela numérica e preenche a escala dos dias do período.
        Antes de gravar, dá para corrigir na prévia o que não bateu.
      </p>

      <form onSubmit={enviar} className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end">
        <label className="flex flex-1 flex-col gap-1 text-sm font-medium">
          PDF da escala
          <Input
            type="file"
            accept=".pdf,application/pdf"
            onChange={(e) => setArquivo(e.target.files?.[0] ?? null)}
          />
        </label>
        <Button type="submit" disabled={!arquivo || criarPrevia.isPending}>
          <FileUp aria-hidden /> {criarPrevia.isPending ? "Lendo…" : "Ver prévia"}
        </Button>
      </form>
      <ErroFormulario erro={criarPrevia.error} />

      {confirmar.data ? (
        <Alert>
          <AlertDescription>
            Escala gravada: {confirmar.data.gravadas} linha(s)
            {confirmar.data.ignoradas > 0 && `, ${confirmar.data.ignoradas} ficaram de fora`}
            {confirmar.data.substituidas > 0 &&
              `, ${confirmar.data.substituidas} linha(s) antigas substituídas`}
            .{" "}
            <Link to="/admin/escala" className="font-bold underline">
              Ver a escala
            </Link>
          </AlertDescription>
        </Alert>
      ) : (
        previa && (
          <Previa key={previa.id} previa={previa} onMudar={setPrevia} confirmar={confirmar} />
        )
      )}
    </>
  );
}

function Previa({
  previa,
  onMudar,
  confirmar,
}: {
  previa: ImportacaoEscala;
  onMudar: (previa: ImportacaoEscala) => void;
  confirmar: ReturnType<typeof useConfirmarEscala>;
}) {
  const editar = useEditarLinhaEscala();
  const [diaAberto, setDiaAberto] = useState(() => {
    // Abre no primeiro dia com problema; sem problema, no primeiro dia.
    const comProblema = previa.dias.find((d) => situacaoDoDia(d) !== "ok");
    return (comProblema ?? previa.dias[0]).data;
  });
  const [editando, setEditando] = useState<Editando | null>(null);
  const { ok, aviso, erro, removida } = previa.totais;
  const gravaveis = ok + aviso;
  const diasDoPdf = diasDoPeriodo(previa.data_inicio, previa.dias.length);

  function alternarRemovida(linha: LinhaEscala) {
    editar.mutate(
      { id: previa.id, numero: linha.linha, removida: linha.acao !== "removida" },
      { onSuccess: onMudar, onError: (e) => toast.error(mensagemDeErro(e)) },
    );
  }

  const colunas: Coluna<LinhaEscala>[] = [
    { titulo: "Função", className: "md:w-40", celula: (l) => l.funcao ?? "—" },
    {
      titulo: "Turno",
      className: "md:w-20",
      celula: (l) => (l.turno ? ROTULO_TURNO[l.turno] : "—"),
    },
    {
      titulo: "Na escala",
      className: "md:w-40",
      celula: (l) =>
        l.origem === "manual" ? (
          <span className="text-muted-foreground">Incluída na prévia</span>
        ) : l.numerica ? (
          `${l.numerica} · ${l.nome}`
        ) : (
          <span className="text-xs text-muted-foreground">{l.texto}</span>
        ),
    },
    {
      titulo: "No sistema",
      celula: (l) =>
        l.cadete ? (
          <>
            {l.cadete.numerica} · {l.cadete.nome_guerra}
            <span className="block text-xs text-muted-foreground">{l.cadete.turma}</span>
          </>
        ) : (
          "—"
        ),
    },
    {
      titulo: "Situação",
      className: "md:w-64",
      celula: (l) => (
        <>
          <span
            className={cn(
              "inline-flex rounded-full px-2 py-0.5 text-xs font-medium",
              SELO[l.acao][1],
            )}
          >
            {SELO[l.acao][0]}
          </span>
          {l.editada && l.acao !== "removida" && (
            <span className="ml-1 text-xs text-muted-foreground">corrigida</span>
          )}
          {[...l.erros, ...l.avisos].map((m) => (
            <span key={m} className="block text-xs text-muted-foreground">
              {m}
            </span>
          ))}
        </>
      ),
    },
    {
      titulo: "Ações",
      acoes: true,
      celula: (l) =>
        l.acao === "removida" ? (
          <Button
            size="sm"
            variant="outline"
            disabled={editar.isPending}
            onClick={() => alternarRemovida(l)}
          >
            <Undo2 aria-hidden /> Devolver
          </Button>
        ) : (
          <>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setEditando({ tipo: "linha", linha: l })}
            >
              <Pencil aria-hidden /> Corrigir
            </Button>
            <Button
              size="sm"
              variant="destructive"
              disabled={editar.isPending}
              onClick={() => alternarRemovida(l)}
            >
              <X aria-hidden /> Tirar
            </Button>
          </>
        ),
    },
  ];

  return (
    <section aria-label="Prévia da importação" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1 rounded-lg border bg-muted/30 p-3 text-sm">
        <p>
          <strong>
            Semana de {formatarData(previa.data_inicio)} a {formatarData(previa.data_fim)}
          </strong>{" "}
          · {previa.nome_arquivo}
        </p>
        <p className="flex flex-wrap gap-x-3 gap-y-1">
          <span className="text-green-800">{ok} ok</span>
          <span className="text-amber-800">{aviso} para conferir</span>
          <span className="text-red-800">{erro} ficam de fora</span>
          {removida > 0 && <span className="text-muted-foreground">{removida} tirada(s)</span>}
          <span className="text-muted-foreground">
            · prévia válida até {formatarDataHora(previa.expira_em)} (renova a cada correção)
          </span>
        </p>
      </div>
      {previa.existentes > 0 && (
        <Alert>
          <AlertDescription>
            Já existem {previa.existentes} linha(s) de escala nesses dias, inclusive ajustes feitos
            à mão. Ao gravar, elas são substituídas por esta importação.
          </AlertDescription>
        </Alert>
      )}

      <AbasDosDias
        valor={diaAberto}
        onChange={setDiaAberto}
        dias={previa.dias.map((d) => ({
          data: d.data,
          quantidade: d.ok + d.aviso,
          situacao: situacaoDoDia(d),
        }))}
        conteudo={(data) => {
          const dia = previa.dias.find((d) => d.data === data)!;
          const linhas = previa.linhas.filter((l) => l.data === data);
          return (
            <div className="flex flex-col gap-3">
              <div className="flex items-center gap-2">
                <h2 className="mr-auto font-bold first-letter:uppercase">
                  {formatarDiaDaSemana(data)}
                </h2>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setEditando({ tipo: "nova", data })}
                >
                  <Plus aria-hidden /> Incluir linha
                </Button>
              </div>
              {dia.avisos.map((a) => (
                <p
                  key={a}
                  className="flex items-center gap-2 rounded-md border border-amber-300 bg-amber-50 p-2 text-sm text-amber-900"
                >
                  <AlertTriangle className="size-4 shrink-0" aria-hidden /> {a}
                </p>
              ))}
              {linhas.length > 0 && (
                <TabelaResponsiva
                  itens={linhas}
                  colunas={colunas}
                  chave={(l) => l.linha}
                  legenda={`Linhas de ${formatarDiaDaSemana(data)}`}
                />
              )}
            </div>
          );
        }}
      />

      <LinhasSemDia previa={previa} onCorrigir={(l) => setEditando({ tipo: "linha", linha: l })} />

      {erro > 0 && (
        <p className="text-sm text-muted-foreground">
          As linhas que ficam de fora não travam a gravação. Corrija-as aqui (Corrigir) ou tire-as.
        </p>
      )}
      <ErroFormulario erro={confirmar.error} />
      <Button
        variant="sucesso"
        className="self-start"
        disabled={confirmar.isPending || gravaveis === 0}
        onClick={() =>
          confirmar.mutate(previa.id, {
            onSuccess: () => toast.success("Escala da semana gravada."),
          })
        }
      >
        {confirmar.isPending ? "Gravando…" : `Gravar ${gravaveis} linha(s) na escala`}
      </Button>

      <Dialog open={editando !== null} onOpenChange={(valor) => !valor && setEditando(null)}>
        <DialogContent>
          {editando !== null && (
            <CorrigirLinha
              key={editando.tipo === "linha" ? editando.linha.linha : `nova-${editando.data}`}
              previa={previa}
              editando={editando}
              dias={diasDoPdf}
              onMudar={onMudar}
              onClose={() => setEditando(null)}
            />
          )}
        </DialogContent>
      </Dialog>
    </section>
  );
}

/** Linhas sem dia ou fora do período não caem em aba nenhuma: ficam listadas à parte. */
function LinhasSemDia({
  previa,
  onCorrigir,
}: {
  previa: ImportacaoEscala;
  onCorrigir: (linha: LinhaEscala) => void;
}) {
  const datas = new Set(previa.dias.map((d) => d.data));
  const soltas = previa.linhas.filter((l) => !l.data || !datas.has(l.data));
  if (soltas.length === 0) return null;
  return (
    <Alert>
      <AlertDescription className="flex flex-col gap-2">
        <span>{soltas.length} linha(s) sem um dia do período:</span>
        {soltas.map((l) => (
          <span key={l.linha} className="flex flex-wrap items-center gap-2">
            <span className="text-xs">{l.texto}</span>
            <Button size="sm" variant="outline" onClick={() => onCorrigir(l)}>
              <Pencil aria-hidden /> Corrigir
            </Button>
          </span>
        ))}
      </AlertDescription>
    </Alert>
  );
}

function CorrigirLinha({
  previa,
  editando,
  dias,
  onMudar,
  onClose,
}: {
  previa: ImportacaoEscala;
  editando: Editando;
  dias: string[];
  onMudar: (previa: ImportacaoEscala) => void;
  onClose: () => void;
}) {
  const editar = useEditarLinhaEscala();
  const incluir = useIncluirLinhaEscala();
  const linha = editando.tipo === "linha" ? editando.linha : null;
  const mutacao = linha ? editar : incluir;
  const aoConcluir = {
    onSuccess: (atual: ImportacaoEscala) => {
      onMudar(atual);
      onClose();
    },
  };
  const dataInicial =
    linha?.data && dias.includes(linha.data)
      ? linha.data
      : editando.tipo === "nova"
        ? editando.data
        : dias[0];

  return (
    <FormularioLinha
      titulo={linha ? "Corrigir linha da prévia" : "Incluir linha na prévia"}
      descricao={
        linha ? (
          <>
            {linha.texto}
            {[...linha.erros, ...linha.avisos].map((m) => (
              <span key={m} className="block">
                {m}
              </span>
            ))}
          </>
        ) : (
          "A linha entra só nesta importação; nada é gravado até você gravar a escala."
        )
      }
      inicial={{
        data: dataInicial,
        cadete_id: linha?.cadete?.id,
        funcao: linha?.funcao ?? "",
        turno: linha?.turno ?? "24h",
      }}
      dias={dias}
      pendente={mutacao.isPending}
      erro={mutacao.error}
      onSalvar={(dados) =>
        linha
          ? editar.mutate({ id: previa.id, numero: linha.linha, ...dados }, aoConcluir)
          : incluir.mutate({ id: previa.id, ...dados }, aoConcluir)
      }
    />
  );
}
