import { useState } from "react";

import { useCadetesEfetivo } from "@/api/efetivo";
import type { CadeteEfetivo, Turno } from "@/api/tipos";
import { SelectNativo } from "@/components/anotacoes";
import { Carregando } from "@/components/estados";
import { Campo, ErroFormulario } from "@/components/formulario";
import { Button } from "@/components/ui/button";
import {
  DialogClose,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { FUNCOES_ESCALA, rotuloCurtoDia } from "@/lib/escala";
import { formatarDiaDaSemana, ROTULO_TURNO } from "@/lib/formato";
import { cn } from "@/lib/utils";

export function SelectCadete({
  cadetes,
  ...props
}: { cadetes: CadeteEfetivo[] } & React.ComponentProps<"select">) {
  const turmas = [...new Set(cadetes.map((c) => c.turma.nome))];
  return (
    <SelectNativo {...props}>
      <option value="">Escolha o cadete</option>
      {turmas.map((turma) => (
        <optgroup key={turma} label={turma}>
          {cadetes
            .filter((c) => c.turma.nome === turma)
            .map((c) => (
              <option key={c.id} value={c.id}>
                {c.numerica} · {c.nome_guerra}
              </option>
            ))}
        </optgroup>
      ))}
    </SelectNativo>
  );
}

export type DadosLinha = { data: string; cadete_id: number; funcao: string; turno: Turno };

/** Formulário de uma linha da escala (cadete, função, turno e, se `dias` vier, o dia). */
export function FormularioLinha({
  titulo,
  descricao,
  inicial,
  dias,
  pendente,
  erro,
  onSalvar,
}: {
  titulo: string;
  descricao?: React.ReactNode;
  inicial: Partial<DadosLinha> & { data: string };
  /** Dias que podem ser escolhidos; sem isso, o dia fica fixo. */
  dias?: string[];
  pendente: boolean;
  erro: unknown;
  onSalvar: (dados: DadosLinha) => void;
}) {
  const cadetes = useCadetesEfetivo();
  const [data, setData] = useState(inicial.data);
  const [cadeteId, setCadeteId] = useState(inicial.cadete_id ? String(inicial.cadete_id) : "");
  const [funcao, setFuncao] = useState(inicial.funcao ?? "");
  const [turno, setTurno] = useState<Turno>(inicial.turno ?? "24h");

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        onSalvar({ data, cadete_id: Number(cadeteId), funcao: funcao.trim(), turno });
      }}
    >
      <DialogHeader>
        <DialogTitle>{titulo}</DialogTitle>
        <DialogDescription>
          {descricao ?? (
            <span className="inline-block first-letter:uppercase">{formatarDiaDaSemana(data)}</span>
          )}
        </DialogDescription>
      </DialogHeader>
      {dias && (
        <Campo rotulo="Dia">
          {(props) => (
            <SelectNativo {...props} value={data} onChange={(e) => setData(e.target.value)}>
              {dias.map((d) => (
                <option key={d} value={d}>
                  {formatarDiaDaSemana(d)}
                </option>
              ))}
            </SelectNativo>
          )}
        </Campo>
      )}
      <Campo rotulo="Cadete">
        {(props) =>
          cadetes.isPending ? (
            <Carregando linhas={1} />
          ) : (
            <SelectCadete
              {...props}
              cadetes={cadetes.data ?? []}
              value={cadeteId}
              onChange={(e) => setCadeteId(e.target.value)}
              required
            />
          )
        }
      </Campo>
      <Campo rotulo="Função">
        {(props) => (
          <>
            <Input
              {...props}
              list="funcoes-escala"
              value={funcao}
              onChange={(e) => setFuncao(e.target.value)}
              maxLength={60}
              required
            />
            <datalist id="funcoes-escala">
              {FUNCOES_ESCALA.map((f) => (
                <option key={f} value={f}>
                  {f}
                </option>
              ))}
            </datalist>
          </>
        )}
      </Campo>
      <Campo rotulo="Turno">
        {(props) => (
          <SelectNativo
            {...props}
            value={turno}
            onChange={(e) => setTurno(e.target.value as Turno)}
          >
            {Object.entries(ROTULO_TURNO).map(([valor, rotulo]) => (
              <option key={valor} value={valor}>
                {rotulo}
              </option>
            ))}
          </SelectNativo>
        )}
      </Campo>
      <ErroFormulario erro={erro} />
      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline">
            Cancelar
          </Button>
        </DialogClose>
        <Button type="submit" variant="sucesso" disabled={pendente || !cadeteId || !funcao.trim()}>
          {pendente ? "Salvando…" : "Salvar"}
        </Button>
      </DialogFooter>
    </form>
  );
}

export type Situacao = "ok" | "aviso" | "erro" | "vazio";

const COR_SITUACAO: Record<Situacao, string> = {
  ok: "bg-green-500",
  aviso: "bg-amber-500",
  erro: "bg-red-500",
  vazio: "bg-muted-foreground/40",
};

/** Abas de dias: uma por data, com a quantidade e uma bolinha de situação. */
export function AbasDosDias({
  dias,
  valor,
  onChange,
  hoje,
  conteudo,
}: {
  dias: { data: string; quantidade: number; situacao: Situacao }[];
  valor: string;
  onChange: (data: string) => void;
  hoje?: string;
  conteudo: (data: string) => React.ReactNode;
}) {
  return (
    <Tabs value={valor} onValueChange={onChange}>
      {/* No celular as abas rolam na horizontal em vez de quebrar a linha. */}
      <div className="-mx-1 overflow-x-auto overflow-y-hidden px-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        <TabsList className="h-auto group-data-horizontal/tabs:h-auto w-full min-w-max justify-start gap-1 bg-muted/70 p-1">
          {dias.map((d) => (
            <TabsTrigger
              key={d.data}
              value={d.data}
              className="h-auto min-w-24 flex-col gap-0.5 px-3 py-1.5 data-active:bg-background"
            >
              <span className="flex items-center gap-1.5 text-sm font-bold capitalize">
                <span className={cn("size-2 rounded-full", COR_SITUACAO[d.situacao])} aria-hidden />
                {rotuloCurtoDia(d.data)}
              </span>
              <span className="text-xs font-normal text-muted-foreground">
                {d.data === hoje ? "hoje · " : ""}
                {d.quantidade} {d.quantidade === 1 ? "cadete" : "cadetes"}
              </span>
            </TabsTrigger>
          ))}
        </TabsList>
      </div>
      {dias.map((d) => (
        <TabsContent key={d.data} value={d.data} className="mt-4">
          {conteudo(d.data)}
        </TabsContent>
      ))}
    </Tabs>
  );
}
