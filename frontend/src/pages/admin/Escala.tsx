import {
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  FileUp,
  Plus,
  Repeat,
  Trash2,
  X,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import {
  useEditarEscala,
  useEscalar,
  useGestaoEscala,
  useMeuServico,
  useTirarDaEscala,
} from "@/api/efetivo";
import type { EscalaItem } from "@/api/tipos";
import { TabelaResponsiva, Titulo, type Coluna } from "@/components/anotacoes";
import { SeloPermutada } from "@/components/escala";
import { Carregando, ErroCarregar } from "@/components/estados";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useUsuario } from "@/auth/sessao";
import {
  dataValida,
  diasDoPeriodo,
  gravarReferenciaEscala,
  lerReferenciaEscala,
  nomeDoDia,
  semanaQueContem,
  tercaDaSemana,
} from "@/lib/escala";
import { formatarData, formatarDiaDaSemana, ROTULO_TURNO, somarDias } from "@/lib/formato";
import { DialogConfirmar } from "@/pages/admin/comum";
import { AbasDosDias, FormularioLinha } from "@/pages/admin/escalaComum";

type Editando = { tipo: "novo"; data: string } | { tipo: "trocar"; item: EscalaItem };

export function Escala() {
  // O dia de serviço vem do servidor (EFETIVO_HORA_PASSAGEM), não do relógio do navegador.
  const servico = useMeuServico();
  if (servico.isPending) return <Carregando />;
  if (servico.isError) {
    return <ErroCarregar erro={servico.error} tentarDeNovo={() => void servico.refetch()} />;
  }
  return <EscalaDaSemana hoje={servico.data.dia} />;
}

function EscalaDaSemana({ hoje }: { hoje: string }) {
  const usuario = useUsuario();
  // "Ver a partir de" é uma escolha fixa (guardada no navegador, por usuário). Sem ela, a semana
  // vai de terça a segunda, como o PDF da P/1. Os botões só mudam a semana exibida.
  const [referencia, setReferencia] = useState(() => lerReferenciaEscala(usuario.numerica));
  // O que está no campo, mesmo incompleto: só vira referência quando é uma data válida.
  const [campoData, setCampoData] = useState(referencia ?? "");
  // Abre sempre na semana de hoje, contada a partir da referência (ou de terça, sem ela).
  const [inicio, setInicio] = useState(() =>
    referencia ? semanaQueContem(referencia, hoje) : tercaDaSemana(hoje),
  );
  const [diaEscolhido, setDiaEscolhido] = useState<string | null>(null);
  const dias = diasDoPeriodo(inicio, 7);
  const diaAberto =
    diaEscolhido && dias.includes(diaEscolhido)
      ? diaEscolhido
      : dias.includes(hoje)
        ? hoje
        : dias[0];
  const consulta = useGestaoEscala(inicio);
  const [editando, setEditando] = useState<Editando | null>(null);
  const [tirando, setTirando] = useState<EscalaItem | null>(null);
  const tirar = useTirarDaEscala();

  function fixarReferencia(valor: string | null) {
    gravarReferenciaEscala(usuario.numerica, valor);
    setReferencia(valor);
    setCampoData(valor ?? "");
    setInicio(valor ?? tercaDaSemana(hoje));
    setDiaEscolhido(null);
  }

  // A semana de hoje contada a partir da escolha (ou de terça, sem escolha).
  const semanaAtual = referencia ? semanaQueContem(referencia, hoje) : tercaDaSemana(hoje);

  const navegacao = (
    <div className="flex flex-wrap items-center gap-2">
      <Button size="sm" variant="outline" onClick={() => setInicio(somarDias(inicio, -7))}>
        <ChevronLeft aria-hidden /> Anterior
      </Button>
      <Button
        size="sm"
        variant="outline"
        disabled={inicio === semanaAtual}
        onClick={() => setInicio(semanaAtual)}
      >
        Semana atual
      </Button>
      <Button size="sm" variant="outline" onClick={() => setInicio(somarDias(inicio, 7))}>
        Próxima <ChevronRight aria-hidden />
      </Button>
    </div>
  );

  const colunas: Coluna<EscalaItem>[] = [
    {
      titulo: "Função",
      className: "md:w-48",
      celula: (e) => (
        <>
          <strong>{e.funcao}</strong>
          <SeloPermutada escala={e} />
        </>
      ),
    },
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
        A escala de cada dia, preenchida pela importação do PDF e ajustada aqui (trocas e
        correções). O controle direto do efetivo aparece para quem está escalado como CAD de Dia ou
        AUX de Oficial.
      </p>

      <section
        aria-label="Semana"
        className="mb-4 flex flex-col gap-3 rounded-lg border bg-muted/30 p-3 md:flex-row md:items-center"
      >
        <div className="flex items-center gap-2 md:mr-auto">
          <CalendarDays className="size-5 text-primary" aria-hidden />
          <p className="font-bold">
            {formatarData(inicio).slice(0, 5)} a {formatarData(somarDias(inicio, 6))}
            <span className="ml-2 text-sm font-normal text-muted-foreground">
              {nomeDoDia(inicio)} a {nomeDoDia(somarDias(inicio, 6))}
            </span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-2 text-sm">
            Ver a partir de
            <Input
              type="date"
              className="w-40"
              value={campoData}
              onChange={(e) => {
                setCampoData(e.target.value);
                if (dataValida(e.target.value)) fixarReferencia(e.target.value);
              }}
            />
          </label>
          {referencia ? (
            <Button size="sm" variant="ghost" onClick={() => fixarReferencia(null)}>
              <X aria-hidden /> Voltar ao padrão
            </Button>
          ) : (
            <span className="text-xs text-muted-foreground">padrão: terça a segunda</span>
          )}
        </div>
      </section>

      {consulta.isPending ? (
        <Carregando />
      ) : consulta.isError ? (
        <ErroCarregar erro={consulta.error} tentarDeNovo={() => void consulta.refetch()} />
      ) : (
        <AbasDosDias
          valor={diaAberto}
          onChange={setDiaEscolhido}
          hoje={hoje}
          dias={dias.map((dia) => {
            const quantidade = consulta.data.filter((e) => e.data === dia).length;
            return { data: dia, quantidade, situacao: quantidade ? "ok" : "vazio" };
          })}
          conteudo={(dia) => {
            const itens = consulta.data.filter((e) => e.data === dia);
            return (
              <>
                <div className="mb-2 flex flex-wrap items-center gap-2">
                  <h2 className="mr-auto font-bold first-letter:uppercase">
                    {formatarDiaDaSemana(dia)}
                  </h2>
                  {navegacao}
                  <Button
                    size="sm"
                    variant="sucesso"
                    onClick={() => setEditando({ tipo: "novo", data: dia })}
                  >
                    <Plus aria-hidden /> Adicionar
                  </Button>
                </div>
                {itens.length === 0 ? (
                  <p className="rounded-md border border-dashed p-6 text-center text-sm text-muted-foreground">
                    Ninguém escalado neste dia. Importe o PDF da semana ou adicione à mão.
                  </p>
                ) : (
                  <TabelaResponsiva
                    itens={itens}
                    colunas={colunas}
                    chave={(e) => e.id}
                    legenda={`Escala de ${formatarDiaDaSemana(dia)}`}
                  />
                )}
              </>
            );
          }}
        />
      )}

      <Dialog open={editando !== null} onOpenChange={(valor) => !valor && setEditando(null)}>
        <DialogContent>
          {editando !== null && (
            <FormularioDaEscala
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

function FormularioDaEscala({ editando, onClose }: { editando: Editando; onClose: () => void }) {
  const escalar = useEscalar();
  const editar = useEditarEscala();
  const item = editando.tipo === "trocar" ? editando.item : null;
  const mutacao = item ? editar : escalar;
  const aoConcluir = {
    onSuccess: () => {
      toast.success(item ? "Escala alterada." : "Cadete escalado.");
      onClose();
    },
  };

  return (
    <FormularioLinha
      titulo={item ? "Trocar serviço" : "Adicionar à escala"}
      inicial={
        item
          ? { data: item.data, cadete_id: item.cadete.id, funcao: item.funcao, turno: item.turno }
          : { data: editando.tipo === "novo" ? editando.data : "" }
      }
      pendente={mutacao.isPending}
      erro={mutacao.error}
      onSalvar={({ data, ...dados }) =>
        item
          ? editar.mutate({ id: item.id, ...dados }, aoConcluir)
          : escalar.mutate({ data, ...dados }, aoConcluir)
      }
    />
  );
}
