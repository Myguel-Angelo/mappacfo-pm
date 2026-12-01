import { ChevronLeft, ChevronRight, FileUp, Plus, Repeat, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import {
  useCadetesEfetivo,
  useEditarEscala,
  useEscalar,
  useGestaoEscala,
  useTirarDaEscala,
} from "@/api/efetivo";
import type { CadeteEfetivo, EscalaItem, Turno } from "@/api/tipos";
import { SelectNativo, TabelaResponsiva, Titulo, type Coluna } from "@/components/anotacoes";
import { Carregando, ErroCarregar } from "@/components/estados";
import { Campo, ErroFormulario } from "@/components/formulario";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { formatarDiaDaSemana, hojeIso, ROTULO_TURNO, somarDias } from "@/lib/formato";
import { DialogConfirmar } from "@/pages/admin/comum";

// Funções que aparecem na escala da academia (o campo aceita qualquer outra).
const FUNCOES = [
  "AUX de Oficial",
  "CAD de Dia",
  "Cmt. da Guarda",
  "Cb da Guarda",
  "DAMS",
  "Sentinela",
  "Plantonista de Alojamento",
  "Permanência",
];

type Editando = { tipo: "novo"; data: string } | { tipo: "trocar"; item: EscalaItem };

export function Escala() {
  const [inicio, setInicio] = useState(hojeIso);
  const consulta = useGestaoEscala(inicio);
  const [editando, setEditando] = useState<Editando | null>(null);
  const [tirando, setTirando] = useState<EscalaItem | null>(null);
  const tirar = useTirarDaEscala();

  const dias = Array.from({ length: 7 }, (_, i) => somarDias(inicio, i));

  const colunas: Coluna<EscalaItem>[] = [
    { titulo: "Função", className: "md:w-48", celula: (e) => <strong>{e.funcao}</strong> },
    { titulo: "Turno", className: "md:w-24", celula: (e) => ROTULO_TURNO[e.turno] },
    {
      titulo: "Cadete",
      celula: (e) => (
        <>
          {e.cadete.numerica} · {e.cadete.nome_guerra}
          <span className="block text-xs text-muted-foreground">{e.cadete.turma.nome}</span>
        </>
      ),
    },
    {
      titulo: "Origem",
      className: "md:w-24",
      celula: (e) => (e.importada ? "PDF" : "Manual"),
    },
    {
      titulo: "Ações",
      acoes: true,
      celula: (e) => (
        <>
          <Button
            size="sm"
            variant="outline"
            onClick={() => setEditando({ tipo: "trocar", item: e })}
          >
            <Repeat aria-hidden /> Trocar
          </Button>
          <Button size="sm" variant="destructive" onClick={() => setTirando(e)}>
            <Trash2 aria-hidden /> Tirar
          </Button>
        </>
      ),
    },
  ];

  return (
    <>
      <Titulo
        acao={
          <Button asChild variant="outline">
            <Link to="/admin/importar-escala">
              <FileUp aria-hidden /> Importar PDF da semana
            </Link>
          </Button>
        }
      >
        Escala de serviço
      </Titulo>
      <p className="mb-4 text-sm text-muted-foreground">
        Os cadetes de serviço em cada dia. A semana vem do PDF da P/1; aqui ficam as trocas e as
        correções. O controle direto do efetivo aparece para quem está escalado como CAD de Dia ou
        AUX de Oficial.
      </p>

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" onClick={() => setInicio(somarDias(inicio, -7))}>
          <ChevronLeft aria-hidden /> Semana anterior
        </Button>
        <Button size="sm" variant="outline" onClick={() => setInicio(hojeIso())}>
          A partir de hoje
        </Button>
        <Button size="sm" variant="outline" onClick={() => setInicio(somarDias(inicio, 7))}>
          Próxima semana <ChevronRight aria-hidden />
        </Button>
        <label className="ml-auto flex items-center gap-2 text-sm">
          Começar em
          <Input
            type="date"
            className="w-40"
            value={inicio}
            onChange={(e) => e.target.value && setInicio(e.target.value)}
          />
        </label>
      </div>

      {consulta.isPending ? (
        <Carregando />
      ) : consulta.isError ? (
        <ErroCarregar erro={consulta.error} tentarDeNovo={() => void consulta.refetch()} />
      ) : (
        <div className="flex flex-col gap-6">
          {dias.map((dia) => {
            const itens = consulta.data.filter((e) => e.data === dia);
            return (
              <section key={dia} aria-label={formatarDiaDaSemana(dia)}>
                <div className="mb-2 flex items-center gap-2">
                  <h2 className="mr-auto font-bold capitalize">{formatarDiaDaSemana(dia)}</h2>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setEditando({ tipo: "novo", data: dia })}
                  >
                    <Plus aria-hidden /> Adicionar
                  </Button>
                </div>
                {itens.length === 0 ? (
                  <p className="rounded-md border border-dashed p-3 text-sm text-muted-foreground">
                    Ninguém escalado.
                  </p>
                ) : (
                  <TabelaResponsiva
                    itens={itens}
                    colunas={colunas}
                    chave={(e) => e.id}
                    legenda={`Escala de ${formatarDiaDaSemana(dia)}`}
                  />
                )}
              </section>
            );
          })}
        </div>
      )}

      <Dialog open={editando !== null} onOpenChange={(valor) => !valor && setEditando(null)}>
        <DialogContent>
          {editando !== null && (
            <FormularioEscala
              key={editando.tipo === "novo" ? editando.data : editando.item.id}
              editando={editando}
              onClose={() => setEditando(null)}
            />
          )}
        </DialogContent>
      </Dialog>

      <DialogConfirmar
        aberto={tirando !== null}
        titulo="Tirar da escala"
        rotulo="Tirar"
        perigo
        pendente={tirar.isPending}
        erro={tirar.error}
        onClose={() => {
          setTirando(null);
          tirar.reset();
        }}
        onConfirmar={() =>
          tirando &&
          tirar.mutate(tirando.id, {
            onSuccess: () => {
              toast.success("Cadete retirado da escala.");
              setTirando(null);
            },
          })
        }
      >
        {tirando && (
          <>
            {tirando.cadete.nome_guerra} sai da função {tirando.funcao} em{" "}
            {formatarDiaDaSemana(tirando.data)}. A mudança fica na auditoria.
          </>
        )}
      </DialogConfirmar>
    </>
  );
}

function SelectCadete({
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

function FormularioEscala({ editando, onClose }: { editando: Editando; onClose: () => void }) {
  const cadetes = useCadetesEfetivo();
  const escalar = useEscalar();
  const editar = useEditarEscala();
  const item = editando.tipo === "trocar" ? editando.item : null;
  const data = item?.data ?? (editando.tipo === "novo" ? editando.data : "");
  const [cadeteId, setCadeteId] = useState(item ? String(item.cadete.id) : "");
  const [funcao, setFuncao] = useState(item?.funcao ?? "");
  const [turno, setTurno] = useState<Turno>(item?.turno ?? "24h");
  const mutacao = item ? editar : escalar;

  function enviar(evento: React.FormEvent) {
    evento.preventDefault();
    const dados = { cadete_id: Number(cadeteId), funcao: funcao.trim(), turno };
    const aoConcluir = {
      onSuccess: () => {
        toast.success(item ? "Escala alterada." : "Cadete escalado.");
        onClose();
      },
    };
    if (item) editar.mutate({ id: item.id, ...dados }, aoConcluir);
    else escalar.mutate({ data, ...dados }, aoConcluir);
  }

  return (
    <form onSubmit={enviar} className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{item ? "Trocar serviço" : "Adicionar à escala"}</DialogTitle>
        <DialogDescription className="capitalize">{formatarDiaDaSemana(data)}</DialogDescription>
      </DialogHeader>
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
              {FUNCOES.map((f) => (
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
      <ErroFormulario erro={mutacao.error} />
      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline">
            Cancelar
          </Button>
        </DialogClose>
        <Button
          type="submit"
          variant="sucesso"
          disabled={mutacao.isPending || !cadeteId || !funcao.trim()}
        >
          {mutacao.isPending ? "Salvando…" : "Salvar"}
        </Button>
      </DialogFooter>
    </form>
  );
}
