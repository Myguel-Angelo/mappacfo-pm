import { Expand, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { useParams } from "react-router";

import { useTvEfetivo } from "@/api/efetivo";
import { NaoEncontrado } from "@/api/erros";
import type { TvEfetivo as Dados } from "@/api/tipos";
import brasao from "@/assets/brasao-apmgd.webp";
import { formatarHora } from "@/lib/efetivo";
import { cn } from "@/lib/utils";

// Tela da TV: sem menu, sem login, para 1080p vista de longe. Uma página por turma, trocando
// a cada 30 s: a grade dos cadetes em ordem de numérica, cada um com os últimos dias. Nunca
// rola. Se a consulta falha, os últimos dados ficam na tela com um aviso.

export const SEGUNDOS_POR_TURMA = 30;

const DIA_DA_SEMANA = new Intl.DateTimeFormat("pt-BR", { weekday: "long" });
const DATA = new Intl.DateTimeFormat("pt-BR", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
});

// Uma cor por turma, na ordem em que aparecem. Verde e vermelho ficam de fora: são de
// presentes e ausentes.
const CORES_TURMA = [
  "from-sky-500 to-sky-700",
  "from-violet-500 to-violet-700",
  "from-blue-800 to-indigo-950",
  "from-teal-500 to-teal-700",
  "from-pink-500 to-pink-700",
];

// Cada motivo com a sua cor; os cadastrados depois pegam uma da reserva pelo nome.
const CORES_MOTIVO: Record<string, string> = {
  UPA: "bg-red-500 text-white",
  Hospitalar: "bg-rose-600 text-white",
  "Atestado médico": "bg-orange-500 text-white",
  Doença: "bg-yellow-400 text-slate-950",
  Outro: "bg-slate-500 text-white",
};
const RESERVA_MOTIVO = [
  "bg-cyan-500 text-slate-950",
  "bg-fuchsia-500 text-white",
  "bg-lime-400 text-slate-950",
  "bg-indigo-500 text-white",
];

function corDoMotivo(motivo: string) {
  if (CORES_MOTIVO[motivo]) return CORES_MOTIVO[motivo];
  const soma = [...motivo].reduce((total, letra) => total + letra.charCodeAt(0), 0);
  return RESERVA_MOTIVO[soma % RESERVA_MOTIVO.length];
}

const COR_ESTADO = {
  presente: "bg-emerald-400",
  ausente: "bg-red-500",
  sem_registro: "bg-slate-600",
} as const;

/** Mantém a tela acesa (Screen Wake Lock), pedindo de novo quando a aba volta a aparecer. */
function useTelaAcesa() {
  useEffect(() => {
    let trava: WakeLockSentinel | null = null;
    let encerrado = false;
    async function pedir() {
      // Uma trava por vez: o navegador solta a anterior quando a aba some; aqui só se pede de
      // novo se ela já foi solta.
      if (encerrado || document.visibilityState !== "visible" || !("wakeLock" in navigator)) {
        return;
      }
      if (trava && !trava.released) return;
      try {
        const nova = await navigator.wakeLock.request("screen");
        if (encerrado) {
          void nova.release(); // a página saiu enquanto o pedido estava em andamento
          return;
        }
        trava = nova;
      } catch {
        // Navegador sem suporte ou sem permissão: a TV pode apagar pelo próprio timer.
      }
    }
    void pedir();
    document.addEventListener("visibilitychange", pedir);
    return () => {
      encerrado = true;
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

/** Qual turma está na tela: troca a cada SEGUNDOS_POR_TURMA. */
function useRodizio(quantidade: number) {
  const [indice, setIndice] = useState(0);
  useEffect(() => {
    if (quantidade <= 1) return;
    const id = setInterval(
      () => setIndice((atual) => (atual + 1) % quantidade),
      SEGUNDOS_POR_TURMA * 1000,
    );
    return () => clearInterval(id);
  }, [quantidade]);
  return quantidade ? indice % quantidade : 0;
}

export function TvEfetivo() {
  const { chave = "" } = useParams();
  const consulta = useTvEfetivo(chave);
  const tela = useTelaCheia();
  const agora = useRelogio();
  const indice = useRodizio(consulta.data?.turmas.length ?? 0);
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

  const dados = consulta.data;
  const turma = dados.turmas[indice];
  return (
    <Fundo>
      <Cabecalho dados={dados} agora={agora} telaCheia={tela.cheia} onTelaCheia={tela.entrar} />
      {consulta.isError && (
        <output className="block bg-amber-400 px-8 py-2 text-2xl font-bold text-slate-950">
          Sem conexão desde {formatarHora(new Date(consulta.errorUpdatedAt).toISOString())}:
          mostrando os dados das {formatarHora(new Date(consulta.dataUpdatedAt).toISOString())}.
        </output>
      )}
      {turma ? (
        <PaginaDaTurma
          key={`${turma.nome}-${indice}`}
          turma={turma}
          cor={CORES_TURMA[indice % CORES_TURMA.length]}
          pagina={indice + 1}
          paginas={dados.turmas.length}
        />
      ) : (
        <p className="m-auto text-4xl text-slate-200">Nenhum cadete no efetivo.</p>
      )}
      <Rodape dados={dados} />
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
      <img src={brasao} alt="" className="h-14 w-auto" />
      <div className="mr-auto">
        <h1 className="text-3xl font-black tracking-wide">EFETIVO DOS CADETES</h1>
        <p className="text-lg text-sky-200">{dados.nome_tv}</p>
      </div>
      <p
        className={cn(
          "rounded-lg px-4 py-2 text-right text-xl",
          dados.atualizado_em ? "text-sky-100" : "bg-amber-400 font-bold text-slate-950",
        )}
      >
        {dados.atualizado_em ? (
          <>
            <span className="block text-sm tracking-wide text-sky-300 uppercase">
              Controle Efetivo
            </span>
            feito às {formatarHora(dados.atualizado_em)}
          </>
        ) : (
          "Efetivo ainda não realizado hoje"
        )}
      </p>
      <p className="flex items-center gap-4 rounded-xl bg-white/10 px-5 py-2">
        <span className="text-left leading-tight">
          <span className="block text-lg text-sky-200 capitalize">
            {DIA_DA_SEMANA.format(agora).replace("-feira", "")}
          </span>
          <span className="block text-2xl font-bold tabular-nums">{DATA.format(agora)}</span>
        </span>
        <span className="text-5xl font-black tabular-nums">
          {formatarHora(agora.toISOString())}
        </span>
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

function PaginaDaTurma({
  turma,
  cor,
  pagina,
  paginas,
}: {
  turma: Dados["turmas"][number];
  cor: string;
  pagina: number;
  paginas: number;
}) {
  const colunas = turma.cadetes.length > 50 ? 12 : turma.cadetes.length > 40 ? 10 : 8;
  const linhas = Math.max(Math.ceil(turma.cadetes.length / colunas), 1);
  return (
    <main className="flex min-h-0 flex-1 flex-col">
      <div className={cn("relative flex items-center gap-10 bg-gradient-to-r px-8 py-3", cor)}>
        <h2 className="text-6xl font-black tracking-wide">{turma.nome}</h2>
        <span className="text-4xl">
          <strong>{turma.efetivo}</strong> efetivo
        </span>
        <span className="text-4xl">
          <strong className="text-emerald-200">{turma.presentes}</strong> presentes
        </span>
        <span className="text-4xl">
          <strong className={turma.ausentes ? "text-red-200" : ""}>{turma.ausentes}</strong>{" "}
          ausentes
        </span>
        <span className="ml-auto flex gap-2" aria-label={`Turma ${pagina} de ${paginas}`}>
          {Array.from({ length: paginas }, (_, i) => (
            <span
              key={i}
              className={cn("size-4 rounded-full", i + 1 === pagina ? "bg-white" : "bg-white/40")}
            />
          ))}
        </span>
        {paginas > 1 && (
          <span
            className="absolute bottom-0 left-0 h-1.5 bg-white/80"
            style={{ animation: `tv-progresso ${SEGUNDOS_POR_TURMA}s linear forwards` }}
          />
        )}
      </div>
      <ol
        className="grid min-h-0 flex-1 gap-2 p-4"
        style={{
          gridTemplateColumns: `repeat(${colunas}, minmax(0, 1fr))`,
          gridTemplateRows: `repeat(${linhas}, minmax(0, 1fr))`,
        }}
      >
        {turma.cadetes.map((c) => (
          <li
            key={c.numerica}
            className={cn(
              "flex min-h-0 flex-col items-center justify-center gap-1 overflow-hidden rounded-xl border-2 px-2 py-1",
              c.presente ? "border-white/10 bg-white/[0.06]" : "border-red-400 bg-red-950/60",
            )}
          >
            <span
              className={cn(
                "flex size-11 shrink-0 items-center justify-center rounded-full",
                c.presente ? "bg-sky-400/20 text-sky-200" : "bg-red-500/30 text-red-200",
              )}
            >
              <UserRound className="size-7" aria-hidden />
            </span>
            <span className="w-full truncate text-center text-xl leading-tight font-bold">
              {c.nome_guerra}
            </span>
            <span className="text-sm leading-none text-slate-300">{c.numerica}</span>
            <span className="flex gap-1.5" aria-hidden>
              {c.historico.map((estado, i) => (
                <span key={i} className={cn("size-3.5 rounded-full", COR_ESTADO[estado])} />
              ))}
            </span>
            {!c.presente && c.motivo && (
              <span
                className={cn(
                  "max-w-full truncate rounded-full px-2 text-sm font-bold",
                  corDoMotivo(c.motivo),
                )}
              >
                {c.motivo}
              </span>
            )}
          </li>
        ))}
      </ol>
    </main>
  );
}

function Rodape({ dados }: { dados: Dados }) {
  return (
    <footer className="flex items-center justify-center gap-12 border-t border-white/10 bg-[#12384f]/80 px-8 py-2 text-3xl">
      <span className="font-black tracking-wide">TOTAL GERAL</span>
      <span>
        <strong className="text-4xl">{dados.total.efetivo}</strong> efetivo
      </span>
      <span>
        <strong className="text-4xl text-emerald-400">{dados.total.presentes}</strong> presentes
      </span>
      <span>
        <strong className={cn("text-4xl", dados.total.ausentes ? "text-red-400" : "")}>
          {dados.total.ausentes}
        </strong>{" "}
        ausentes
      </span>
      <span className="ml-8 flex items-center gap-3 text-lg text-slate-300">
        <span className="size-3.5 rounded-full bg-emerald-400" /> presente
        <span className="size-3.5 rounded-full bg-red-500" /> ausente
        <span className="size-3.5 rounded-full bg-slate-600" /> sem chamada
      </span>
    </footer>
  );
}
