import { Check, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import {
  useConfirmarControle,
  useControles,
  useRejeitarControle,
  useSituacao,
} from "@/api/efetivo";
import { mensagemDeErro } from "@/api/erros";
import type { Ausencia, Controle, Situacao } from "@/api/tipos";
import { Titulo } from "@/components/anotacoes";
import { Carregando, ErroCarregar, Vazio } from "@/components/estados";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { formatarDataHora } from "@/lib/formato";
import { DialogConfirmar } from "@/pages/admin/comum";
import { detalheAusencia } from "@/lib/efetivo";

export function AConfirmar() {
  const situacao = useSituacao();
  const pendentes = useControles("pendente");

  const falhou = [situacao, pendentes].find((c) => c.isError);
  if (falhou) {
    return (
      <ErroCarregar
        erro={falhou.error}
        tentarDeNovo={() => {
          void situacao.refetch();
          void pendentes.refetch();
        }}
      />
    );
  }
  if (!situacao.data || !pendentes.data) return <Carregando />;

  return (
    <div className="flex flex-col gap-4">
      <div>
        <Titulo>Controles a confirmar</Titulo>
        <p className="text-sm text-muted-foreground">
          Controles indiretos de cadetes que não estavam na escala. Confirmar faz a lista valer na
          hora; ninguém confirma o próprio.
        </p>
      </div>
      {pendentes.data.length === 0 ? (
        <Vazio>Nenhum controle esperando confirmação.</Vazio>
      ) : (
        pendentes.data.map((c) => <Pendente key={c.id} controle={c} situacao={situacao.data} />)
      )}
    </div>
  );
}

function diferencas(controle: Controle, situacao: Situacao) {
  const atuais = new Map<number, Ausencia>(
    situacao.turmas.flatMap((t) => t.ausentes.map((a) => [a.cadete.id, a] as const)),
  );
  const novos = new Map(controle.ausencias.map((a) => [a.cadete.id, a] as const));
  return {
    entram: controle.ausencias.filter((a) => !atuais.has(a.cadete.id)),
    saem: [...atuais.values()].filter((a) => !novos.has(a.cadete.id)),
    mudam: controle.ausencias.filter((a) => {
      const atual = atuais.get(a.cadete.id);
      return atual && detalheAusencia(atual) !== detalheAusencia(a);
    }),
  };
}

function Lista({ titulo, itens }: { titulo: string; itens: Ausencia[] }) {
  if (itens.length === 0) return null;
  return (
    <div>
      <h3 className="text-sm font-bold">{titulo}</h3>
      <ul className="text-sm">
        {itens.map((a) => (
          <li key={a.cadete.id}>
            {a.cadete.numerica} · {a.cadete.nome_guerra} ({a.cadete.turma.nome}) —{" "}
            <span className="text-muted-foreground">{detalheAusencia(a)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Pendente({ controle, situacao }: { controle: Controle; situacao: Situacao }) {
  const confirmar = useConfirmarControle();
  const rejeitar = useRejeitarControle();
  const [rejeitando, setRejeitando] = useState(false);
  const [motivo, setMotivo] = useState("");
  const { entram, saem, mudam } = diferencas(controle, situacao);
  const igual = entram.length + saem.length + mudam.length === 0;

  return (
    <section className="flex flex-col gap-3 rounded-lg border p-4">
      <p>
        <strong>{controle.feito_por.nome_guerra}</strong>{" "}
        <span className="text-muted-foreground">
          ({controle.feito_por.numerica}), {formatarDataHora(controle.feito_em)} ·{" "}
          {controle.ausencias.length} ausente(s) na lista
        </span>
      </p>
      {igual ? (
        <p className="text-sm text-muted-foreground">Mesma lista da situação atual.</p>
      ) : (
        <>
          <Lista titulo="Passam a constar fora" itens={entram} />
          <Lista titulo="Voltam a constar presentes" itens={saem} />
          <Lista titulo="Mudam de motivo, local ou retorno" itens={mudam} />
        </>
      )}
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
