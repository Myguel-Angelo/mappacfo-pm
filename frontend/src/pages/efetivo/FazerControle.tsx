import { ArrowLeft, Search, UserMinus, UserPlus } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import {
  useCadetesEfetivo,
  useMotivosAusencia,
  useRegistrarControle,
  useSituacao,
} from "@/api/efetivo";
import type { CadeteEfetivo, MotivoAusencia, Situacao } from "@/api/tipos";
import { SelectNativo, Titulo } from "@/components/anotacoes";
import { Carregando, ErroCarregar } from "@/components/estados";
import { ErroFormulario } from "@/components/formulario";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { hojeIso, somarDias } from "@/lib/formato";
import { NaoEncontrada } from "@/pages/NaoEncontrada";
import { Numeros } from "@/pages/efetivo/comum";

type Tipo = "direto" | "indireto";
type Fora = { motivo_id: string; local: string; retorno: string };

export function FazerControle() {
  const { tipo } = useParams();
  const situacao = useSituacao();
  const cadetes = useCadetesEfetivo();
  const motivos = useMotivosAusencia();

  if (tipo !== "direto" && tipo !== "indireto") return <NaoEncontrada />;
  const consultas = [situacao, cadetes, motivos];
  const falhou = consultas.find((c) => c.isError);
  if (falhou) {
    return (
      <ErroCarregar
        erro={falhou.error}
        tentarDeNovo={() => consultas.forEach((c) => void c.refetch())}
      />
    );
  }
  if (!situacao.data || !cadetes.data || !motivos.data) return <Carregando />;

  if (tipo === "direto" && !situacao.data.pode_direto) {
    return (
      <Alert>
        <AlertDescription>
          O controle direto é só para quem está escalado hoje como CAD de Dia ou AUX de Oficial.{" "}
          <Link to="/efetivo/controle/indireto" className="font-bold underline">
            Fazer um controle indireto
          </Link>
        </AlertDescription>
      </Alert>
    );
  }

  return (
    <Formulario
      tipo={tipo}
      situacao={situacao.data}
      cadetes={cadetes.data}
      motivos={motivos.data}
    />
  );
}

function vigentes(situacao: Situacao): Record<number, Fora> {
  const inicial: Record<number, Fora> = {};
  for (const turma of situacao.turmas) {
    for (const a of turma.ausentes) {
      inicial[a.cadete.id] = {
        motivo_id: String(a.motivo.id),
        local: a.local,
        retorno: a.retorno ?? "",
      };
    }
  }
  return inicial;
}

function semAcento(texto: string) {
  return texto
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();
}

function Formulario({
  tipo,
  situacao,
  cadetes,
  motivos,
}: {
  tipo: Tipo;
  situacao: Situacao;
  cadetes: CadeteEfetivo[];
  motivos: MotivoAusencia[];
}) {
  const navigate = useNavigate();
  const registrar = useRegistrarControle();
  // O controle começa com a situação vigente: o cadete só ajusta o que mudou.
  const [fora, setFora] = useState<Record<number, Fora>>(() => vigentes(situacao));
  const [busca, setBusca] = useState("");
  const [revisando, setRevisando] = useState(false);
  const [enviado, setEnviado] = useState(false);
  const amanha = somarDias(hojeIso(), 1);

  const porId = useMemo(() => new Map(cadetes.map((c) => [c.id, c])), [cadetes]);
  // Ausente de uma turma que saiu da lista (formada) não volta no envio.
  const idsFora = Object.keys(fora)
    .map(Number)
    .filter((id) => porId.has(id));
  const turmas = [...new Set(cadetes.map((c) => c.turma.nome))];

  const problemas = idsFora.flatMap((id) => {
    const f = fora[id];
    const nome = porId.get(id)!.nome_guerra;
    const erros: string[] = [];
    if (!f.motivo_id) erros.push(`${nome}: escolha o motivo.`);
    if (!f.local.trim()) erros.push(`${nome}: informe onde está.`);
    if (f.retorno && f.retorno < amanha) erros.push(`${nome}: o retorno deve ser depois de hoje.`);
    return erros;
  });

  function marcar(cadete: CadeteEfetivo) {
    setFora((atual) => ({
      ...atual,
      [cadete.id]: { motivo_id: String(motivos[0]?.id ?? ""), local: "", retorno: "" },
    }));
    setBusca("");
  }

  function desmarcar(id: number) {
    setFora((atual) => {
      const { [id]: _, ...resto } = atual;
      return resto;
    });
  }

  function alterar(id: number, campo: keyof Fora, valor: string) {
    setFora((atual) => ({ ...atual, [id]: { ...atual[id], [campo]: valor } }));
  }

  function enviar() {
    registrar.mutate(
      {
        tipo,
        ausencias: idsFora.map((id) => ({
          cadete_id: id,
          motivo_id: Number(fora[id].motivo_id),
          local: fora[id].local.trim(),
          retorno: fora[id].retorno || null,
        })),
      },
      {
        onSuccess: () => {
          if (tipo === "direto") {
            toast.success("Controle aplicado. A TV atualiza em segundos.");
            void navigate("/efetivo");
          } else {
            setEnviado(true);
          }
        },
      },
    );
  }

  if (enviado) {
    return (
      <div className="flex flex-col gap-4">
        <Titulo>Controle indireto enviado</Titulo>
        <Alert>
          <AlertDescription>
            O controle ficou <strong>pendente</strong>: a TV só muda depois que o CAD de Dia, o AUX
            de Oficial de serviço ou o administrador confirmar.
          </AlertDescription>
        </Alert>
        <Button asChild variant="outline" className="self-start">
          <Link to="/efetivo">
            <ArrowLeft aria-hidden /> Voltar ao efetivo
          </Link>
        </Button>
      </div>
    );
  }

  const termo = semAcento(busca.trim());
  const encontrados = termo
    ? cadetes.filter(
        (c) =>
          !fora[c.id] &&
          (semAcento(c.nome_guerra).includes(termo) ||
            semAcento(c.nome).includes(termo) ||
            c.numerica.includes(termo)),
      )
    : [];

  if (revisando) {
    return (
      <div className="flex flex-col gap-4">
        <Titulo>Revisar o controle {tipo}</Titulo>
        <div className="grid gap-3 md:grid-cols-2">
          {turmas.map((turma) => {
            const daTurma = cadetes.filter((c) => c.turma.nome === turma);
            const ausentes = daTurma.filter((c) => fora[c.id]);
            return (
              <section key={turma} className="rounded-lg border p-3">
                <h2 className="mb-2 font-bold text-primary">{turma}</h2>
                <Numeros
                  efetivo={daTurma.length}
                  presentes={daTurma.length - ausentes.length}
                  ausentes={ausentes.length}
                />
                {ausentes.length > 0 && (
                  <ul className="mt-2 text-sm">
                    {ausentes.map((c) => (
                      <li key={c.id}>
                        {c.numerica} · {c.nome_guerra} —{" "}
                        {motivos.find((m) => String(m.id) === fora[c.id].motivo_id)?.nome}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            );
          })}
        </div>
        <section className="rounded-lg border p-3">
          <h2 className="mb-2 font-bold text-primary">Total geral</h2>
          <Numeros
            efetivo={cadetes.length}
            presentes={cadetes.length - idsFora.length}
            ausentes={idsFora.length}
          />
        </section>
        {tipo === "indireto" && (
          <p className="text-sm text-muted-foreground">
            O indireto fica pendente até alguém de serviço ou o administrador confirmar.
          </p>
        )}
        <ErroFormulario erro={registrar.error} />
        <div className="flex flex-col gap-2 sm:flex-row">
          <Button variant="outline" size="lg" onClick={() => setRevisando(false)}>
            <ArrowLeft aria-hidden /> Corrigir
          </Button>
          <Button variant="sucesso" size="lg" disabled={registrar.isPending} onClick={enviar}>
            {registrar.isPending ? "Enviando…" : "Enviar controle"}
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div>
        <Titulo>{tipo === "direto" ? "Controle direto" : "Controle indireto"}</Titulo>
        <p className="text-sm text-muted-foreground">
          Todos contam como presentes. Marque só quem está fora da unidade; a lista já vem com a
          situação atual.
        </p>
      </div>

      <section aria-labelledby="fora-da-unidade" className="flex flex-col gap-3">
        <h2 id="fora-da-unidade" className="font-bold text-primary">
          Fora da unidade ({idsFora.length})
        </h2>
        {idsFora.length === 0 && (
          <p className="text-sm text-muted-foreground">Ninguém fora: todos presentes.</p>
        )}
        {idsFora.map((id) => {
          const cadete = porId.get(id)!;
          const f = fora[id];
          return (
            <fieldset key={id} className="flex flex-col gap-2 rounded-lg border p-3">
              <legend className="px-1 text-sm font-bold">
                {cadete.numerica} · {cadete.nome_guerra}{" "}
                <span className="font-normal text-muted-foreground">({cadete.turma.nome})</span>
              </legend>
              <label className="flex flex-col gap-1 text-sm">
                Motivo
                <SelectNativo
                  value={f.motivo_id}
                  onChange={(e) => alterar(id, "motivo_id", e.target.value)}
                >
                  <option value="">Escolha</option>
                  {motivos.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.nome}
                    </option>
                  ))}
                </SelectNativo>
              </label>
              <label className="flex flex-col gap-1 text-sm">
                Onde está
                <Input
                  value={f.local}
                  maxLength={120}
                  placeholder="Hospital, UPA, casa…"
                  onChange={(e) => alterar(id, "local", e.target.value)}
                />
              </label>
              <label className="flex flex-col gap-1 text-sm">
                Retorno (vazio se não houver previsão)
                <Input
                  type="date"
                  min={amanha}
                  value={f.retorno}
                  onChange={(e) => alterar(id, "retorno", e.target.value)}
                />
              </label>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="self-start"
                onClick={() => desmarcar(id)}
              >
                <UserPlus aria-hidden /> Voltou: marcar presente
              </Button>
            </fieldset>
          );
        })}
      </section>

      <section aria-labelledby="marcar-fora" className="flex flex-col gap-2">
        <h2 id="marcar-fora" className="font-bold text-primary">
          Marcar alguém fora
        </h2>
        <label className="relative">
          <span className="sr-only">Buscar cadete</span>
          <Search
            className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground"
            aria-hidden
          />
          <Input
            className="pl-8"
            value={busca}
            placeholder="Nome de guerra ou numérica"
            onChange={(e) => setBusca(e.target.value)}
          />
        </label>
        {termo && encontrados.length === 0 && (
          <p className="text-sm text-muted-foreground">Nenhum cadete presente com esse nome.</p>
        )}
        <ul className="flex flex-col gap-1">
          {encontrados.slice(0, 8).map((c) => (
            <li key={c.id}>
              <Button
                type="button"
                variant="ghost"
                className="w-full justify-start"
                onClick={() => marcar(c)}
              >
                <UserMinus aria-hidden /> {c.numerica} · {c.nome_guerra}
                <span className="text-muted-foreground">({c.turma.nome})</span>
              </Button>
            </li>
          ))}
        </ul>
      </section>

      {problemas.length > 0 && (
        <ul className="text-sm text-destructive">
          {problemas.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}
      <div className="flex flex-col gap-2 sm:flex-row">
        <Button asChild variant="outline" size="lg">
          <Link to="/efetivo">Cancelar</Link>
        </Button>
        <Button
          variant="sucesso"
          size="lg"
          disabled={problemas.length > 0}
          onClick={() => {
            registrar.reset();
            setRevisando(true);
          }}
        >
          Revisar
        </Button>
      </div>
    </div>
  );
}
