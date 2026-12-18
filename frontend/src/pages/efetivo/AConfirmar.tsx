import { Check, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useConfirmarControle, useControles, usePainel, useRejeitarControle } from "@/api/efetivo";
import { mensagemDeErro } from "@/api/erros";
import type { Controle, Painel } from "@/api/tipos";
import { useUsuario } from "@/auth/sessao";
import { Titulo } from "@/components/anotacoes";
import { Carregando, ErroCarregar, Vazio } from "@/components/estados";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { detalheAusencia } from "@/lib/efetivo";
import { formatarData, formatarDataHora } from "@/lib/formato";
import { DialogConfirmar } from "@/pages/admin/comum";

export function AConfirmar() {
  const pendentes = useControles("pendente");

  if (pendentes.isError) {
    return <ErroCarregar erro={pendentes.error} tentarDeNovo={() => void pendentes.refetch()} />;
  }
  if (!pendentes.data) return <Carregando />;

  return (
    <div className="flex flex-col gap-4">
      <div>
        <Titulo>Chamadas a confirmar</Titulo>
        <p className="text-sm text-muted-foreground">
          Propostas (indireto) de cadetes que não estavam escalados. Confirmar faz a proposta virar
          a chamada do dia; ninguém confirma a própria.
        </p>
      </div>
      {pendentes.data.length === 0 ? (
        <Vazio>Nenhuma proposta esperando confirmação.</Vazio>
      ) : (
        pendentes.data.map((c) => <Pendente key={c.id} controle={c} />)
      )}
    </div>
  );
}

type Item = { id: number; rotulo: string; detalhe: string };

/** O que a proposta muda em relação à ficha do dia dela (ou à situação que vem do último
 * dia registrado antes dele). */
function diferencas(controle: Controle, painel: Painel) {
  const atuais = new Map<number, Item>(
    painel.turmas.flatMap((t) =>
      t.cadetes
        .filter((c) => !c.presente)
        .map(
          (c) =>
            [
              c.id,
              {
                id: c.id,
                rotulo: `${c.numerica} · ${c.nome_guerra} (${t.nome})`,
                detalhe: detalheAusencia(c),
              },
            ] as const,
        ),
    ),
  );
  const novos = new Map<number, Item>(
    controle.ausentes.map((a) => [
      a.cadete.id,
      {
        id: a.cadete.id,
        rotulo: `${a.cadete.numerica} · ${a.cadete.nome_guerra} (${a.turma.nome})`,
        detalhe: detalheAusencia(a),
      },
    ]),
  );
  return {
    entram: [...novos.values()].filter((a) => !atuais.has(a.id)),
    saem: [...atuais.values()].filter((a) => !novos.has(a.id)),
    mudam: [...novos.values()].filter((a) => {
      const atual = atuais.get(a.id);
      return atual && atual.detalhe !== a.detalhe;
    }),
  };
}

function Lista({ titulo, itens }: { titulo: string; itens: Item[] }) {
  if (itens.length === 0) return null;
  return (
    <div>
      <h3 className="text-sm font-bold">{titulo}</h3>
      <ul className="text-sm">
        {itens.map((a) => (
          <li key={a.id}>
            {a.rotulo} — <span className="text-muted-foreground">{a.detalhe}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Pendente({ controle }: { controle: Controle }) {
  // Compara com a ficha do dia da proposta, não com a de hoje: quem acompanha o controle também vê
  // propostas de dias anteriores.
  const painel = usePainel(controle.dia_servico);
  if (painel.isError) {
    return <ErroCarregar erro={painel.error} tentarDeNovo={() => void painel.refetch()} />;
  }
  if (!painel.data) return <Carregando linhas={2} />;
  return <PendenteDoDia controle={controle} painel={painel.data} />;
}

function PendenteDoDia({ controle, painel }: { controle: Controle; painel: Painel }) {
  const usuario = useUsuario();
  const propria = controle.feito_por.numerica === usuario.numerica;
  const confirmar = useConfirmarControle();
  const rejeitar = useRejeitarControle();
  const [rejeitando, setRejeitando] = useState(false);
  const [motivo, setMotivo] = useState("");
  const { entram, saem, mudam } = diferencas(controle, painel);
  const igual = entram.length + saem.length + mudam.length === 0;

  return (
    <section className="flex flex-col gap-3 rounded-lg border p-4">
      <p>
        <strong>{controle.feito_por.nome_guerra}</strong>{" "}
        <span className="text-muted-foreground">
          ({controle.feito_por.numerica}), {formatarDataHora(controle.feito_em)} · chamada de{" "}
          {formatarData(controle.dia_servico)} · {controle.ausentes.length} fora de{" "}
          {controle.efetivo}
        </span>
      </p>
      {igual ? (
        <p className="text-sm text-muted-foreground">Mesma situação da ficha atual.</p>
      ) : (
        <>
          <Lista titulo="Passam a constar fora" itens={entram} />
          <Lista titulo="Voltam a constar presentes" itens={saem} />
          <Lista titulo="Mudam de motivo, local ou retorno" itens={mudam} />
        </>
      )}
      {propria ? (
        <p className="text-sm text-muted-foreground">
          Proposta sua: quem decide é outro escalado do dia, o administrador ou o perfil Efetivo.
        </p>
      ) : (
        <div className="flex flex-col gap-2 sm:flex-row">
          <Button
            variant="sucesso"
            disabled={confirmar.isPending}
            onClick={() =>
              confirmar.mutate(controle.id, {
                onSuccess: () => toast.success("Controle confirmado. A TV atualiza em segundos."),
                onError: (erro) => toast.error(mensagemDeErro(erro)),
              })
            }
          >
            <Check aria-hidden /> Confirmar
          </Button>
          <Button variant="destructive" onClick={() => setRejeitando(true)}>
            <X aria-hidden /> Rejeitar
          </Button>
        </div>
      )}

      <DialogConfirmar
        aberto={rejeitando}
        titulo="Rejeitar controle"
        rotulo="Rejeitar"
        perigo
        pendente={rejeitar.isPending}
        erro={rejeitar.error}
        onClose={() => {
          setRejeitando(false);
          rejeitar.reset();
        }}
        onConfirmar={() =>
          rejeitar.mutate(
            { id: controle.id, motivo },
            {
              onSuccess: () => {
                toast.success("Controle rejeitado.");
                setRejeitando(false);
              },
            },
          )
        }
      >
        <label className="flex flex-col gap-1">
          Por que a lista está errada? {controle.feito_por.nome_guerra} vai ver o motivo.
          <Textarea value={motivo} maxLength={500} onChange={(e) => setMotivo(e.target.value)} />
        </label>
      </DialogConfirmar>
    </section>
  );
}
