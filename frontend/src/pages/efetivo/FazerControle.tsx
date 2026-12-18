import { ArrowLeft, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { toast } from "sonner";

import { useMotivosAusencia, usePainel, useRegistrarControle } from "@/api/efetivo";
import type { CadetePainel, MotivoAusencia, Painel } from "@/api/tipos";
import { SelectNativo, Titulo } from "@/components/anotacoes";
import { Carregando, ErroCarregar } from "@/components/estados";
import { ErroFormulario } from "@/components/formulario";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { dataValida } from "@/lib/escala";
import { formatarDiaDaSemana, somarDias } from "@/lib/formato";
import { cn } from "@/lib/utils";
import { NaoEncontrada } from "@/pages/NaoEncontrada";
import { Bolinhas, Numeros } from "@/pages/efetivo/comum";

type Tipo = "direto" | "indireto" | "ajuste";
type Fora = { motivo_id: string; local: string; retorno: string };

const TITULO: Record<Tipo, string> = {
  direto: "Chamada do dia",
  indireto: "Proposta de chamada (indireto)",
  ajuste: "Ajuste da chamada",
};

export function FazerControle() {
  const { tipo } = useParams();
  const [parametros] = useSearchParams();
  const diaPedido = parametros.get("dia") ?? "";
  const dia = tipo === "ajuste" && dataValida(diaPedido) ? diaPedido : undefined;
  const painel = usePainel(dia, { atualizar: false });
  const motivos = useMotivosAusencia();

  if (tipo !== "direto" && tipo !== "indireto" && tipo !== "ajuste") return <NaoEncontrada />;
  const falhou = [painel, motivos].find((c) => c.isError);
  if (falhou) {
    return (
      <ErroCarregar
        erro={falhou.error}
        tentarDeNovo={() => {
          void painel.refetch();
          void motivos.refetch();
        }}
      />
    );
  }
  if (!painel.data || !motivos.data) return <Carregando />;

  const permitido = {
    direto: painel.data.pode_direto,
    indireto: painel.data.pode_indireto,
    ajuste: painel.data.pode_ajustar,
  }[tipo];
  if (!permitido) {
    return (
      <Alert>
        <AlertDescription>
          {tipo === "direto"
            ? "A chamada direta é só de quem está escalado hoje como CAD de Dia ou AUX de Oficial."
            : tipo === "ajuste"
              ? "Só o administrador ou o perfil Efetivo ajusta a chamada de um dia."
              : "A proposta de chamada é para cadetes do 3º ano em diante com a permissão."}{" "}
          <Link to="/efetivo" className="font-bold underline">
            Voltar ao efetivo
          </Link>
        </AlertDescription>
      </Alert>
    );
  }

  // A chave reinicia o formulário só se o dia mudar, não a cada atualização do painel.
  return <Chamada key={painel.data.dia} tipo={tipo} painel={painel.data} motivos={motivos.data} />;
}

function semAcento(texto: string) {
  return texto
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();
}

function Chamada({
  tipo,
  painel,
  motivos,
}: {
  tipo: Tipo;
  painel: Painel;
  motivos: MotivoAusencia[];
}) {
  const navigate = useNavigate();
  const registrar = useRegistrarControle();
  const cadetes = useMemo(() => painel.turmas.flatMap((t) => t.cadetes), [painel]);
  // A chamada começa com a ficha do dia (ou a projeção do último dia): só se ajusta quem mudou.
  const [fora, setFora] = useState<Record<number, Fora>>(() =>
    Object.fromEntries(
      cadetes
        .filter((c) => !c.presente)
        .map((c) => [
          c.id,
          {
            // Motivo desativado desde a última chamada: o campo fica vazio e pede outro.
            motivo_id: motivos.some((m) => m.id === c.motivo?.id) ? String(c.motivo?.id) : "",
            local: c.local,
            retorno: c.retorno ?? "",
          },
        ]),
    ),
  );
  const [turmaAberta, setTurmaAberta] = useState(painel.turmas[0]?.nome ?? "");
  const [busca, setBusca] = useState("");
  const [revisando, setRevisando] = useState(false);
  const [enviado, setEnviado] = useState(false);
  const retornoMinimo = somarDias(painel.dia, 1);

  const porId = useMemo(() => new Map(cadetes.map((c) => [c.id, c])), [cadetes]);
  const idsFora = Object.keys(fora).map(Number);
  const problemas = idsFora.flatMap((id) => {
    const f = fora[id];
    const nome = porId.get(id)?.nome_guerra ?? "";
    const erros: string[] = [];
    if (!f.motivo_id) erros.push(`${nome}: escolha o motivo.`);
    if (f.retorno && f.retorno < retornoMinimo) {
      erros.push(`${nome}: o retorno deve ser depois do dia da chamada.`);
    }
    return erros;
  });

  function alternar(cadete: CadetePainel) {
    setFora((atual) => {
      if (atual[cadete.id]) {
        const { [cadete.id]: _, ...resto } = atual;
        return resto;
      }
      return {
        ...atual,
        // Sem motivo pré-escolhido: quem faz a chamada precisa dizer o porquê.
        [cadete.id]: { motivo_id: "", local: "", retorno: "" },
      };
    });
  }

  function alterar(id: number, campo: keyof Fora, valor: string) {
    setFora((atual) => ({ ...atual, [id]: { ...atual[id], [campo]: valor } }));
  }

  function enviar() {
    registrar.mutate(
      {
        tipo,
        // Sempre o dia em que a chamada foi aberta: se o dia de serviço virou nesse meio
        // tempo, o servidor recusa em vez de gravar no dia errado.
        dia: painel.dia,
        ausencias: idsFora.map((id) => ({
          cadete_id: id,
          motivo_id: Number(fora[id].motivo_id),
          local: fora[id].local.trim(),
          retorno: fora[id].retorno || null,
        })),
      },
      {
        onSuccess: () => {
          if (tipo === "indireto") {
            setEnviado(true);
            return;
          }
          toast.success("Chamada gravada. A TV atualiza em segundos.");
          void navigate("/efetivo");
        },
      },
    );
  }

  if (enviado) {
    return (
      <div className="flex flex-col gap-4">
        <Titulo>Proposta enviada</Titulo>
        <Alert>
          <AlertDescription>
            A proposta ficou <strong>pendente</strong>: a ficha do dia só muda depois que o CAD de
            Dia, o AUX de Oficial de serviço, o administrador ou o perfil Efetivo confirmar.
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

  const cabecalho = (
    <div>
      <Titulo>{TITULO[tipo]}</Titulo>
      <p className="text-sm text-muted-foreground first-letter:uppercase">
        {formatarDiaDaSemana(painel.dia)}
        {painel.registro
          ? " · já tem chamada: ao enviar, esta passa a valer no lugar dela"
          : " · primeira chamada do dia"}
      </p>
    </div>
  );

  if (revisando) {
    return (
      <div className="flex flex-col gap-4">
        {cabecalho}
        <div className="grid gap-3 md:grid-cols-3">
          {painel.turmas.map((t) => {
            const ausentes = t.cadetes.filter((c) => fora[c.id]);
            return (
              <section key={t.id} className="rounded-lg border p-3">
                <h2 className="mb-2 font-bold text-primary">{t.nome}</h2>
                <Numeros
                  efetivo={t.cadetes.length}
                  presentes={t.cadetes.length - ausentes.length}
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
        <ErroFormulario erro={registrar.error} />
        <div className="flex flex-col gap-2 sm:flex-row">
          <Button variant="outline" size="lg" onClick={() => setRevisando(false)}>
            <ArrowLeft aria-hidden /> Corrigir
          </Button>
          <Button variant="sucesso" size="lg" disabled={registrar.isPending} onClick={enviar}>
            {registrar.isPending
              ? "Enviando…"
              : tipo === "indireto"
                ? "Enviar proposta"
                : "Gravar chamada"}
          </Button>
        </div>
      </div>
    );
  }

  const termo = semAcento(busca.trim());
  const visivel = (c: CadetePainel) =>
    !termo ||
    semAcento(c.nome_guerra).includes(termo) ||
    semAcento(c.nome).includes(termo) ||
    c.numerica.toLowerCase().includes(termo);

  return (
    <div className="flex flex-col gap-4">
      {cabecalho}
      <p className="text-sm text-muted-foreground">
        Todos começam como estavam (presentes, ou fora pela última chamada). Toque em quem não está
        e informe o motivo; toque de novo para voltar a presente.
      </p>
      <label className="relative">
        <span className="sr-only">Buscar cadete</span>
        <Search
          className="pointer-events-none absolute top-2.5 left-2.5 size-4 text-muted-foreground"
          aria-hidden
        />
        <Input
          className="pl-8"
          value={busca}
          placeholder="Filtrar por nome de guerra ou numérica"
          onChange={(e) => setBusca(e.target.value)}
        />
      </label>

      <Tabs value={turmaAberta} onValueChange={setTurmaAberta}>
        <TabsList className="h-auto group-data-horizontal/tabs:h-auto flex-wrap justify-start gap-1 bg-muted/70 p-1">
          {painel.turmas.map((t) => {
            const ausentes = t.cadetes.filter((c) => fora[c.id]).length;
            return (
              <TabsTrigger
                key={t.id}
                value={t.nome}
                className="h-auto flex-col px-4 py-1.5 data-active:bg-background"
              >
                <span className="font-bold">{t.nome}</span>
                <span
                  className={cn(
                    "text-xs font-normal",
                    ausentes ? "text-red-700" : "text-muted-foreground",
                  )}
                >
                  {ausentes} fora · {t.cadetes.length - ausentes} presentes
                </span>
              </TabsTrigger>
            );
          })}
        </TabsList>
        {painel.turmas.map((t) => (
          <TabsContent key={t.id} value={t.nome} className="mt-3">
            <ul className="flex flex-col divide-y rounded-lg border">
              {t.cadetes.filter(visivel).map((c) => {
                const f = fora[c.id];
                return (
                  <li key={c.id} className={cn("flex flex-col gap-2 p-2", f && "bg-red-50")}>
                    <div className="flex items-center gap-3">
                      <span className="w-14 shrink-0 text-xs text-muted-foreground">
                        {c.numerica}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-bold">{c.nome_guerra}</span>
                        <Bolinhas historico={c.historico} dias={painel.dias_historico} />
                      </span>
                      <Button
                        type="button"
                        size="sm"
                        variant={f ? "perigo" : "outline"}
                        className={cn("w-24 shrink-0", !f && "border-green-300 text-green-800")}
                        aria-pressed={!!f}
                        aria-label={`${c.nome_guerra}: ${f ? "ausente" : "presente"}`}
                        onClick={() => alternar(c)}
                      >
                        {f ? "Ausente" : "Presente"}
                      </Button>
                    </div>
                    {f && (
                      <div className="grid gap-2 sm:grid-cols-3">
                        <label className="flex flex-col gap-1 text-xs">
                          Motivo
                          <SelectNativo
                            value={f.motivo_id}
                            onChange={(e) => alterar(c.id, "motivo_id", e.target.value)}
                          >
                            <option value="">Escolha</option>
                            {motivos.map((m) => (
                              <option key={m.id} value={m.id}>
                                {m.nome}
                              </option>
                            ))}
                          </SelectNativo>
                        </label>
                        <label className="flex flex-col gap-1 text-xs">
                          Onde está (vazio = sem localização)
                          <Input
                            value={f.local}
                            maxLength={120}
                            placeholder="Hospital, UPA, casa…"
                            onChange={(e) => alterar(c.id, "local", e.target.value)}
                          />
                        </label>
                        <label className="flex flex-col gap-1 text-xs">
                          Retorno (vazio se sem previsão)
                          <Input
                            type="date"
                            min={retornoMinimo}
                            value={f.retorno}
                            onChange={(e) => alterar(c.id, "retorno", e.target.value)}
                          />
                        </label>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          </TabsContent>
        ))}
      </Tabs>

      {problemas.length > 0 && (
        <ul className="text-sm text-destructive">
          {problemas.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}
      <div className="sticky bottom-3 flex flex-col gap-2 rounded-lg border bg-card p-3 shadow-lg sm:flex-row sm:items-center">
        <p className="text-sm sm:mr-auto">
          <strong>{idsFora.length}</strong> fora ·{" "}
          <strong>{cadetes.length - idsFora.length}</strong> presentes de {cadetes.length}
        </p>
        <Button asChild variant="outline">
          <Link to="/efetivo">Cancelar</Link>
        </Button>
        <Button
          variant="sucesso"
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
