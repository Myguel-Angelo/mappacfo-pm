import { Expand } from "lucide-react";
import { useEffect, useState } from "react";
import { useParams } from "react-router";

import { useTvEfetivo } from "@/api/efetivo";
import { NaoEncontrado } from "@/api/erros";
import type { TvEfetivo as Dados } from "@/api/tipos";
import brasao from "@/assets/brasao-apmgd.webp";
import { formatarHora } from "@/lib/efetivo";
import { hojeIso, somarDias } from "@/lib/formato";
import { cn } from "@/lib/utils";

// Tela da TV: sem menu, sem login, feita para 1080p vista de longe. Nunca rola. Se a consulta
// falha, os últimos dados ficam na tela com um aviso.

// Uma cor por turma, na ordem em que aparecem (CFO 1, CFO 2, CFO 3...). Verde e vermelho
// ficam de fora: são de presentes e ausentes.
const CORES_TURMA = [
  { faixa: "from-sky-500 to-sky-700", borda: "border-sky-400/50", texto: "text-sky-300" },
  {
    faixa: "from-violet-500 to-violet-700",
    borda: "border-violet-400/50",
    texto: "text-violet-300",
  },
  { faixa: "from-amber-400 to-amber-600", borda: "border-amber-300/50", texto: "text-amber-200" },
  { faixa: "from-teal-500 to-teal-700", borda: "border-teal-400/50", texto: "text-teal-300" },
  { faixa: "from-pink-500 to-pink-700", borda: "border-pink-400/50", texto: "text-pink-300" },
];

// Cada motivo com a sua cor; os cadastrados depois pegam uma da reserva pelo nome.
const CORES_MOTIVO: Record<string, string> = {
  UPA: "bg-red-500/90 text-white",
  Hospitalar: "bg-rose-600/90 text-white",
  "Atestado médico": "bg-orange-500/90 text-white",
  Doença: "bg-yellow-400/90 text-slate-950",
  Outro: "bg-slate-500/90 text-white",
};
const RESERVA_MOTIVO = [
  "bg-cyan-500/90 text-slate-950",
  "bg-fuchsia-500/90 text-white",
  "bg-lime-400/90 text-slate-950",
  "bg-indigo-500/90 text-white",
];

function corDoMotivo(motivo: string) {
  if (CORES_MOTIVO[motivo]) return CORES_MOTIVO[motivo];
  const soma = [...motivo].reduce((total, letra) => total + letra.charCodeAt(0), 0);
  return RESERVA_MOTIVO[soma % RESERVA_MOTIVO.length];
}

/** "hoje às 20:22", "ontem às 20:22" ou "05/12 às 20:22". */
function quando(iso: string) {
  const data = new Date(iso);
  const dia = `${data.getFullYear()}-${String(data.getMonth() + 1).padStart(2, "0")}-${String(data.getDate()).padStart(2, "0")}`;
  const hoje = hojeIso();
  const prefixo =
    dia === hoje
      ? "hoje"
      : dia === somarDias(hoje, -1)
        ? "ontem"
        : `${dia.slice(8, 10)}/${dia.slice(5, 7)}`;
  return `${prefixo} às ${formatarHora(iso)}`;
}

/** Mantém a tela acesa (Screen Wake Lock), pedindo de novo quando a aba volta a aparecer. */
function useTelaAcesa() {
  useEffect(() => {
    let trava: WakeLockSentinel | null = null;
    async function pedir() {
      try {
        if (document.visibilityState === "visible" && "wakeLock" in navigator) {
          trava = await navigator.wakeLock.request("screen");
        }
      } catch {
        // Navegador sem suporte ou sem permissão: a TV pode apagar pelo próprio timer.
      }
    }
    void pedir();
    document.addEventListener("visibilitychange", pedir);
    return () => {
      document.removeEventListener("visibilitychange", pedir);
      void trava?.release();
    };
  }, []);
}

function useTelaCheia() {
  const [cheia, setCheia] = useState(() => document.fullscreenElement !== null);
  useEffect(() => {
    const aoMudar = () => setCheia(document.fullscreenElement !== null);
    document.addEventListener("fullscreenchange", aoMudar);
    return () => document.removeEventListener("fullscreenchange", aoMudar);
  }, []);
  // O navegador só entra em tela cheia com um clique de alguém.
  const entrar = () => void document.documentElement.requestFullscreen?.().catch(() => undefined);
  return { cheia, entrar };
}

function useRelogio() {
  const [agora, setAgora] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setAgora(new Date()), 10_000);
    return () => clearInterval(id);
  }, []);
  return agora;
}

export function TvEfetivo() {
  const { chave = "" } = useParams();
  const consulta = useTvEfetivo(chave);
  const tela = useTelaCheia();
  const agora = useRelogio();
  useTelaAcesa();

  if (consulta.error instanceof NaoEncontrado) {
    return (
      <Fundo>
        <p className="m-auto text-center text-5xl font-bold">
          TV não encontrada ou revogada.
          <span className="mt-4 block text-2xl font-normal text-slate-300">
            Peça um link novo ao administrador.
          </span>
        </p>
      </Fundo>
    );
  }
  if (!consulta.data) {
    return (
      <Fundo>
        <p className="m-auto text-4xl text-slate-200">
          {consulta.isError ? "Sem conexão. Tentando de novo…" : "Carregando o efetivo…"}
        </p>
      </Fundo>
    );
  }

  return (
    <Fundo>
      <Cabecalho
        dados={consulta.data}
        agora={agora}
        telaCheia={tela.cheia}
        onTelaCheia={tela.entrar}
      />
      {consulta.isError && (
        <output className="block bg-amber-400 px-8 py-2 text-2xl font-bold text-slate-950">
          Sem conexão desde {formatarHora(new Date(consulta.errorUpdatedAt).toISOString())}:
          mostrando os dados das {formatarHora(new Date(consulta.dataUpdatedAt).toISOString())}.
        </output>
      )}
      <Turmas dados={consulta.data} />
      <Rodape dados={consulta.data} />
    </Fundo>
  );
}

function Fundo({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-svh flex-col overflow-hidden bg-gradient-to-br from-[#0b2a3c] via-[#0f1f33] to-[#0a1424] text-white">
      {children}
    </div>
  );
}

function Cabecalho({
  dados,
  agora,
  telaCheia,
  onTelaCheia,
}: {
  dados: Dados;
  agora: Date;
  telaCheia: boolean;
  onTelaCheia: () => void;
}) {
  return (
    <header className="flex items-center gap-5 border-b border-white/10 bg-[#12384f]/80 px-8 py-3 shadow-lg">
      <img src={brasao} alt="" className="h-16 w-auto" />
      <div className="mr-auto">
        <h1 className="text-4xl font-black tracking-wide">EFETIVO DOS CADETES</h1>
        <p className="text-xl text-sky-200">{dados.nome_tv}</p>
      </div>
      <p className="text-right text-2xl text-sky-100">
        <span className="block text-base tracking-wide text-sky-300 uppercase">
          Último controle
        </span>
        {dados.atualizado_em ? quando(dados.atualizado_em) : "nenhum ainda"}
      </p>
      <p className="rounded-xl bg-white/10 px-5 py-2 text-5xl font-black tabular-nums">
        {formatarHora(agora.toISOString())}
      </p>
      {!telaCheia && (
        <button
          type="button"
          onClick={onTelaCheia}
          className="flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-3 text-lg font-bold text-white hover:bg-sky-400"
        >
          <Expand className="size-5" aria-hidden /> Tela cheia
        </button>
      )}
    </header>
  );
}

function Numero({ rotulo, valor, cor }: { rotulo: string; valor: number; cor: string }) {
  return (
    <div className="flex flex-col items-center">
      <span className={cn("leading-none font-black tabular-nums", cor)}>{valor}</span>
      <span className="mt-1 text-[0.32em] font-bold tracking-wide text-slate-300 uppercase">
        {rotulo}
      </span>
    </div>
  );
}

function Turmas({ dados }: { dados: Dados }) {
  const colunas = Math.min(Math.max(dados.turmas.length, 1), 4);
  return (
    <main
      className="grid min-h-0 flex-1 gap-5 p-6"
      style={{ gridTemplateColumns: `repeat(${colunas}, minmax(0, 1fr))` }}
    >
      {dados.turmas.map((turma, i) => {
        const cor = CORES_TURMA[i % CORES_TURMA.length];
        const muitos = turma.ausentes.length > 8;
        return (
          <section
            key={turma.nome}
            className={cn(
              "flex min-h-0 flex-col overflow-hidden rounded-2xl border-2 bg-white/[0.06] shadow-xl",
              turma.ausentes.length > 0 ? "border-red-400/60" : cor.borda,
            )}
          >
            <h2
              className={cn(
                "bg-gradient-to-r py-3 text-center text-5xl font-black tracking-wide",
                cor.faixa,
              )}
            >
              {turma.nome}
            </h2>
            <div className="flex justify-around px-4 py-5 text-7xl">
              <Numero rotulo="Efetivo" valor={turma.efetivo} cor="text-white" />
              <Numero rotulo="Presentes" valor={turma.presentes} cor="text-emerald-400" />
              <Numero
                rotulo="Ausentes"
                valor={turma.ausentes.length}
                cor={turma.ausentes.length ? "text-red-400" : "text-slate-500"}
              />
            </div>
            {turma.ausentes.length === 0 ? (
              <p className={cn("mt-2 text-center text-3xl font-bold", cor.texto)}>
                Todos presentes
              </p>
            ) : (
              <ul
                className={cn(
                  "min-h-0 flex-1 overflow-hidden border-t border-white/10 px-5 pt-4",
                  muitos ? "columns-2 gap-4 text-2xl" : "text-3xl",
                )}
              >
                {turma.ausentes.map((a) => (
                  <li
                    key={a.numerica}
                    className="mb-3 flex break-inside-avoid flex-wrap items-center gap-x-3 gap-y-1"
                  >
                    <strong className="font-bold">{a.nome_guerra}</strong>
                    <span
                      className={cn(
                        "rounded-full px-3 py-0.5 text-[0.7em] font-bold whitespace-nowrap",
                        corDoMotivo(a.motivo),
                      )}
                    >
                      {a.motivo}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
    </main>
  );
}

function Rodape({ dados }: { dados: Dados }) {
  return (
    <footer className="flex items-center justify-center gap-16 border-t border-white/10 bg-[#12384f]/80 px-8 py-4 text-6xl">
      <span className="text-4xl font-black tracking-wide">TOTAL GERAL</span>
      <Numero rotulo="Efetivo" valor={dados.total.efetivo} cor="text-white" />
      <Numero rotulo="Presentes" valor={dados.total.presentes} cor="text-emerald-400" />
      <Numero
        rotulo="Ausentes"
        valor={dados.total.ausentes}
        cor={dados.total.ausentes ? "text-red-400" : "text-slate-500"}
      />
    </footer>
  );
}
