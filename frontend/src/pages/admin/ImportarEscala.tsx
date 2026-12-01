import { FileUp } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import { useConfirmarEscala, usePreviaEscala } from "@/api/efetivo";
import type { ImportacaoEscala, LinhaEscala } from "@/api/tipos";
import { TabelaResponsiva, Titulo, type Coluna } from "@/components/anotacoes";
import { ErroFormulario } from "@/components/formulario";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatarData, formatarDataHora, ROTULO_TURNO } from "@/lib/formato";
import { cn } from "@/lib/utils";

const SELO: Record<LinhaEscala["acao"], [string, string]> = {
  ok: ["Ok", "bg-green-100 text-green-900"],
  aviso: ["Conferir", "bg-amber-100 text-amber-900"],
  erro: ["Fica de fora", "bg-red-100 text-red-900"],
};

const colunas: Coluna<LinhaEscala>[] = [
  {
    titulo: "Dia",
    className: "md:w-24",
    celula: (l) => (l.data ? formatarData(l.data).slice(0, 5) : "—"),
  },
  { titulo: "Função", className: "md:w-40", celula: (l) => l.funcao ?? "—" },
  { titulo: "Turno", className: "md:w-20", celula: (l) => (l.turno ? ROTULO_TURNO[l.turno] : "—") },
  {
    titulo: "Na escala",
    className: "md:w-40",
    celula: (l) => (l.numerica ? `${l.numerica} · ${l.nome}` : l.texto),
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
        {[...l.erros, ...l.avisos].map((m) => (
          <span key={m} className="block text-xs text-muted-foreground">
            {m}
          </span>
        ))}
      </>
    ),
  },
];

export function ImportarEscala() {
  const previa = usePreviaEscala();
  const confirmar = useConfirmarEscala();
  const [arquivo, setArquivo] = useState<File | null>(null);

  function enviar(evento: React.FormEvent) {
    evento.preventDefault();
    if (arquivo) {
      confirmar.reset();
      previa.mutate(arquivo);
    }
  }

  return (
    <>
      <Titulo>Importar a escala da semana</Titulo>
      <p className="mb-4 text-sm text-muted-foreground">
        Envie o PDF da escala de serviço que a P/1 publica (o mesmo que é assinado). O sistema lê as
        linhas dos cadetes (Cad PM) e casa cada um com o cadastro pela numérica. Oficiais, praças e
        o expediente das seções ficam de fora.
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
        <Button type="submit" disabled={!arquivo || previa.isPending}>
          <FileUp aria-hidden /> {previa.isPending ? "Lendo…" : "Ver prévia"}
        </Button>
      </form>
      <ErroFormulario erro={previa.error} />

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
        previa.data && <Previa dados={previa.data} confirmar={confirmar} />
      )}
    </>
  );
}

function Previa({
  dados,
  confirmar,
}: {
  dados: ImportacaoEscala;
  confirmar: ReturnType<typeof useConfirmarEscala>;
}) {
  const { ok, aviso, erro } = dados.totais;
  return (
    <section aria-label="Prévia da importação" className="flex flex-col gap-4">
      <p className="text-sm">
        <strong>
          Semana de {formatarData(dados.data_inicio)} a {formatarData(dados.data_fim)}
        </strong>{" "}
        · {ok} ok · {aviso} para conferir · {erro} ficam de fora · prévia válida até{" "}
        {formatarDataHora(dados.expira_em)}
      </p>
      {dados.existentes > 0 && (
        <Alert>
          <AlertDescription>
            Já existem {dados.existentes} linha(s) de escala nesses dias, inclusive ajustes feitos à
            mão. Ao confirmar, elas são substituídas por esta importação.
          </AlertDescription>
        </Alert>
      )}
      {erro > 0 && (
        <p className="text-sm text-muted-foreground">
          As linhas que ficam de fora não travam a importação. Se for um cadete sem cadastro,
          cadastre-o e importe de novo, ou lance à mão na aba Escala.
        </p>
      )}
      <TabelaResponsiva
        itens={dados.linhas}
        colunas={colunas}
        chave={(l) => l.linha}
        legenda="Linhas da escala"
      />
      <ErroFormulario erro={confirmar.error} />
      <Button
        variant="sucesso"
        className="self-start"
        disabled={confirmar.isPending || ok + aviso === 0}
        onClick={() =>
          confirmar.mutate(dados.id, {
            onSuccess: () => toast.success("Escala da semana gravada."),
          })
        }
      >
        {confirmar.isPending ? "Gravando…" : `Gravar ${ok + aviso} linha(s) na escala`}
      </Button>
    </section>
  );
}
