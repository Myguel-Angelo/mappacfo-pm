import {
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  ClipboardList,
  Inbox,
  Pencil,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { useControles, usePainel } from "@/api/efetivo";
import type { CadetePainel, Painel } from "@/api/tipos";
import { Titulo } from "@/components/anotacoes";
import { SeloPermutada } from "@/components/escala";
import { Carregando, ErroCarregar, Vazio } from "@/components/estados";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { dataValida } from "@/lib/escala";
import { detalheAusencia, formatarHora, ROTULO_ESTADO } from "@/lib/efetivo";
import { formatarData, formatarDataHora, formatarDiaDaSemana, somarDias } from "@/lib/formato";
import { cn } from "@/lib/utils";
import { CartaoCadete, Numeros, SeloControle } from "@/pages/efetivo/comum";

const ROTULO_TIPO = { direto: "direto", indireto: "indireto", ajuste: "ajuste" } as const;

export function Efetivo() {
  // Sem dia escolhido: o dia de serviço atual (o servidor decide qual é).
  const [dia, setDia] = useState<string | undefined>(undefined);
  const consulta = usePainel(dia);

  if (consulta.isPending) return <Carregando />;
  if (consulta.isError) {
    return <ErroCarregar erro={consulta.error} tentarDeNovo={() => void consulta.refetch()} />;
  }
  return (
    <PainelDoDia
      key={consulta.data.dia}
      painel={consulta.data}
      onDia={(novo) => setDia(novo === consulta.data.hoje ? undefined : novo)}
    />
  );
}

function PainelDoDia({ painel, onDia }: { painel: Painel; onDia: (dia: string) => void }) {
  const [turmaAberta, setTurmaAberta] = useState(painel.turmas[0]?.nome ?? "");
  const [cadeteAberto, setCadeteAberto] = useState<CadetePainel | null>(null);
  const ehHoje = painel.dia === painel.hoje;
  const registro = painel.registro;

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-3 md:flex-row md:items-end">
        <div className="md:mr-auto">
          <Titulo>Efetivo</Titulo>
          <p className="text-sm text-muted-foreground first-letter:uppercase">
            {formatarDiaDaSemana(painel.dia)}
            {ehHoje && " · dia de serviço atual"}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            aria-label="Dia anterior"
            onClick={() => onDia(somarDias(painel.dia, -1))}
          >
            <ChevronLeft aria-hidden />
          </Button>
          <Input
            type="date"
            className="w-40"
            aria-label="Dia"
            max={painel.hoje}
            defaultValue={painel.dia}
            onChange={(e) => dataValida(e.target.value) && onDia(e.target.value)}
          />
          <Button
            size="sm"
            variant="outline"
            aria-label="Dia seguinte"
            disabled={ehHoje}
            onClick={() => onDia(somarDias(painel.dia, 1))}
          >
            <ChevronRight aria-hidden />
          </Button>
          {!ehHoje && (
            <Button size="sm" variant="outline" onClick={() => onDia(painel.hoje)}>
              Hoje
            </Button>
          )}
        </div>
      </div>

      <p
        className={cn(
          "rounded-md border p-3 text-sm",
          registro ? "border-green-200 bg-green-50" : "border-amber-200 bg-amber-50",
        )}
      >
        {registro
          ? `Chamada ${ROTULO_TIPO[registro.tipo]} de ${registro.feito_por.nome_guerra}, ${formatarDataHora(registro.aplicado_em)}${registro.decidido_por ? `, confirmada por ${registro.decidido_por.nome_guerra}` : ""}.`
          : ehHoje
            ? "A chamada de hoje ainda não foi feita. Abaixo, a situação que vem do último dia registrado."
            : "Nenhuma chamada registrada neste dia."}
      </p>

      <Acoes painel={painel} />

      <section aria-labelledby="total-geral" className="rounded-lg border p-4">
        <h2 id="total-geral" className="mb-3 font-bold text-primary">
          Total geral
        </h2>
        <Numeros {...painel.total} />
      </section>

      {painel.turmas.length === 0 ? (
        <Vazio>Nenhum cadete no efetivo.</Vazio>
      ) : (
        <Tabs value={turmaAberta} onValueChange={setTurmaAberta}>
          <TabsList className="h-auto group-data-horizontal/tabs:h-auto flex-wrap justify-start gap-1 bg-muted/70 p-1">
            {painel.turmas.map((t) => (
              <TabsTrigger
                key={t.id}
                value={t.nome}
                className="h-auto flex-col px-4 py-1.5 data-active:bg-background"
              >
                <span className="font-bold">{t.nome}</span>
                <span className="text-xs font-normal text-muted-foreground">
                  {t.presentes}/{t.efetivo} presentes
                </span>
              </TabsTrigger>
            ))}
          </TabsList>
          {painel.turmas.map((t) => (
            <TabsContent key={t.id} value={t.nome} className="mt-4 flex flex-col gap-4">
              <Numeros efetivo={t.efetivo} presentes={t.presentes} ausentes={t.ausentes} />
              <p className="text-xs text-muted-foreground">
                Bolinhas: os últimos {painel.dias_historico.length} dias, do mais antigo ao dia
                mostrado (verde presente, vermelho ausente, cinza sem chamada). Toque no cadete para
                ver os detalhes.
              </p>
              <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 md:grid-cols-6 lg:grid-cols-8">
                {t.cadetes.map((c) => (
                  <CartaoCadete
                    key={c.id}
                    cadete={c}
                    dias={painel.dias_historico}
                    onClick={() => setCadeteAberto(c)}
                  />
                ))}
              </div>
            </TabsContent>
          ))}
        </Tabs>
      )}

      <section aria-labelledby="de-servico">
        <h2 id="de-servico" className="mb-2 font-bold text-primary">
          De serviço neste dia
        </h2>
        {painel.escalados.length === 0 ? (
          <p className="text-sm text-muted-foreground">Ninguém na escala deste dia.</p>
        ) : (
          <ul className="grid gap-1 text-sm sm:grid-cols-2">
            {painel.escalados.map((e) => (
              <li key={e.id}>
                <span className="text-muted-foreground">{e.funcao}:</span> {e.cadete.numerica} ·{" "}
                {e.cadete.nome_guerra}
                <SeloPermutada escala={e} />
              </li>
            ))}
          </ul>
        )}
      </section>

      <UltimosControles />

      <Dialog open={cadeteAberto !== null} onOpenChange={(v) => !v && setCadeteAberto(null)}>
        <DialogContent>
          {cadeteAberto && <DetalheCadete cadete={cadeteAberto} painel={painel} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function Acoes({ painel }: { painel: Painel }) {
  const temChamada = painel.registro !== null;
  const botoes = [];
  if (painel.pode_direto) {
    botoes.push(
      <Button key="direto" asChild variant="sucesso" size="lg">
        <Link to="/efetivo/controle/direto">
          <ClipboardCheck aria-hidden />
          {temChamada ? "Editar a chamada de hoje" : "Fazer a chamada de hoje"}
        </Link>
      </Button>,
    );
  } else if (painel.pode_indireto) {
    botoes.push(
      <Button key="indireto" asChild variant="outline" size="lg">
        <Link to="/efetivo/controle/indireto">
          <ClipboardList aria-hidden /> Propor a chamada de hoje (indireto)
        </Link>
      </Button>,
    );
  }
  if (painel.pode_ajustar) {
    botoes.push(
      <Button key="ajuste" asChild variant="outline" size="lg">
        <Link to={`/efetivo/controle/ajuste?dia=${painel.dia}`}>
          <Pencil aria-hidden /> Ajustar este dia
        </Link>
      </Button>,
    );
  }
  if (painel.pode_decidir && painel.pendentes > 0) {
    botoes.push(
      <Button key="confirmar" asChild variant="outline" size="lg">
        <Link to="/efetivo/confirmar">
          <Inbox aria-hidden /> A confirmar ({painel.pendentes})
        </Link>
      </Button>,
    );
  }
  return (
    <>
      {botoes.length > 0 && (
        <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">{botoes}</div>
      )}
      {painel.dia === painel.hoje && painel.pode_indireto && !painel.pode_direto && (
        <p className="text-sm text-muted-foreground">
          A chamada direta é de quem está escalado hoje como CAD de Dia ou AUX de Oficial. A
          proposta (indireto) só vale depois que um deles, o administrador ou o perfil Efetivo
          confirmar.
        </p>
      )}
    </>
  );
}

function DetalheCadete({ cadete, painel }: { cadete: CadetePainel; painel: Painel }) {
  return (
    <>
      <DialogHeader>
        <DialogTitle>
          {cadete.numerica} · {cadete.nome_guerra}
        </DialogTitle>
        <DialogDescription>{cadete.nome}</DialogDescription>
      </DialogHeader>
      <p className={cn("font-bold", cadete.presente ? "text-green-800" : "text-red-700")}>
        {cadete.presente ? "Presente" : `Ausente: ${detalheAusencia(cadete)}`}
        <span className="block text-sm font-normal text-muted-foreground first-letter:uppercase">
          {formatarDiaDaSemana(painel.dia)}
        </span>
      </p>
      <ul className="flex flex-col gap-1 text-sm">
        {painel.dias_historico.map((d, i) => (
          <li key={d} className="flex items-center gap-2">
            <span
              className={cn(
                "size-3 rounded-full",
                cadete.historico[i] === "presente"
                  ? "bg-green-500"
                  : cadete.historico[i] === "ausente"
                    ? "bg-red-500"
                    : "bg-slate-300",
              )}
              aria-hidden
            />
            <span className="w-28 first-letter:uppercase">
              {formatarDiaDaSemana(d).split(",")[0]}
            </span>
            <span className="text-muted-foreground">{formatarData(d)}</span>
            <span className="ml-auto">{ROTULO_ESTADO[cadete.historico[i]]}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

function UltimosControles() {
  const consulta = useControles();
  if (consulta.isPending || consulta.isError || consulta.data.length === 0) return null;
  return (
    <section aria-labelledby="ultimos-controles">
      <h2 id="ultimos-controles" className="mb-2 font-bold text-primary">
        Últimas chamadas
      </h2>
      <ul className="flex flex-col gap-2 text-sm">
        {consulta.data.slice(0, 6).map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-2">
            <SeloControle status={c.status} />
            <span>
              {ROTULO_TIPO[c.tipo]} de {c.feito_por.nome_guerra} para{" "}
              {formatarData(c.dia_servico).slice(0, 5)}, às {formatarHora(c.feito_em)} ·{" "}
              {c.ausentes.length} ausente(s)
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
