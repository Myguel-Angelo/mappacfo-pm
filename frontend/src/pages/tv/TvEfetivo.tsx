import { Expand } from "lucide-react";
import { useEffect, useState } from "react";
import { useParams } from "react-router";

import { useTvEfetivo } from "@/api/efetivo";
import { NaoEncontrado } from "@/api/erros";
import type { TvEfetivo as Dados } from "@/api/tipos";
import { formatarHora } from "@/lib/efetivo";
import { cn } from "@/lib/utils";

// Tela da TV: sem menu, sem login, feita para 1080p vista de longe. Nunca rola: o que não
// couber divide em colunas. Se a consulta falha, os últimos dados ficam na tela com um aviso.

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
          <span className="mt-4 block text-2xl font-normal text-slate-400">
            Peça um link novo ao administrador.
          </span>
        </p>
      </Fundo>
    );
  }
  if (!consulta.data) {
    return (
      <Fundo>
        <p className="m-auto text-4xl text-slate-300">
          {consulta.isError ? "Sem conexão. Tentando de novo…" : "Carregando o efetivo…"}
        </p>
      </Fundo>
    );
  }

  const semConexao = consulta.isError;
  return (
    <Fundo>
      <Cabecalho dados={consulta.data} agora={agora} />
      {semConexao && (
        <output className="block bg-amber-400 px-8 py-2 text-2xl font-bold text-slate-950">
          Sem conexão desde {formatarHora(new Date(consulta.errorUpdatedAt).toISOString())}:
          mostrando os dados das {formatarHora(new Date(consulta.dataUpdatedAt).toISOString())}.
        </output>
      )}
      <Turmas dados={consulta.data} />
      <Rodape dados={consulta.data} />
      {!tela.cheia && (
        <button
          type="button"
          onClick={tela.entrar}
          className="fixed right-6 bottom-36 flex items-center gap-2 rounded-lg bg-white/15 px-4 py-3 text-xl font-bold hover:bg-white/25"
        >
          <Expand className="size-6" aria-hidden /> Tela cheia
        </button>
      )}
    </Fundo>
  );
}

function Fundo({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-svh flex-col overflow-hidden bg-slate-950 text-white">{children}</div>
  );
}

function Cabecalho({ dados, agora }: { dados: Dados; agora: Date }) {
  return (
    <header className="flex items-baseline gap-6 border-b border-white/15 px-8 py-4">
      <h1 className="text-4xl font-black tracking-wide">EFETIVO DOS CADETES</h1>
      <p className="mr-auto text-2xl text-slate-400">{dados.nome_tv}</p>
      <p className="text-2xl text-slate-300">
        {dados.atualizado_em
          ? `Atualizado às ${formatarHora(dados.atualizado_em)}`
          : "Nenhum controle feito"}
      </p>
      <p className="text-4xl font-bold tabular-nums">{formatarHora(agora.toISOString())}</p>
    </header>
  );
}

function Numero({ rotulo, valor, cor }: { rotulo: string; valor: number; cor: string }) {
  return (
    <div className="flex flex-col items-center">
      <span className={cn("leading-none font-black tabular-nums", cor)}>{valor}</span>
      <span className="text-[0.35em] tracking-wide text-slate-400 uppercase">{rotulo}</span>
    </div>
  );
}

function Turmas({ dados }: { dados: Dados }) {
  const colunas = Math.min(Math.max(dados.turmas.length, 1), 4);
  return (
    <main
      className="grid min-h-0 flex-1 gap-4 p-6"
      style={{ gridTemplateColumns: `repeat(${colunas}, minmax(0, 1fr))` }}
    >
      {dados.turmas.map((turma) => (
        <section
          key={turma.nome}
          className="flex min-h-0 flex-col gap-4 rounded-2xl border border-white/15 bg-white/5 p-5"
        >
          <h2 className="text-center text-5xl font-black">{turma.nome}</h2>
          <div className="flex justify-around text-7xl">
            <Numero rotulo="Efetivo" valor={turma.efetivo} cor="text-white" />
            <Numero rotulo="Presentes" valor={turma.presentes} cor="text-emerald-400" />
            <Numero
              rotulo="Ausentes"
              valor={turma.ausentes.length}
              cor={turma.ausentes.length ? "text-red-400" : "text-slate-500"}
            />
          </div>
          {turma.ausentes.length > 0 && (
            // Lista longa vira colunas em vez de rolar a tela.
            <ul className="min-h-0 flex-1 columns-[14rem] gap-6 overflow-hidden text-2xl">
              {turma.ausentes.map((a) => (
                <li key={a.numerica} className="mb-2 break-inside-avoid">
                  <strong>{a.nome_guerra}</strong>{" "}
                  <span className="text-slate-400">— {a.motivo}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </main>
  );
}

function Rodape({ dados }: { dados: Dados }) {
  return (
    <footer className="flex items-center justify-center gap-16 border-t border-white/15 bg-white/5 px-8 py-4 text-6xl">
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
