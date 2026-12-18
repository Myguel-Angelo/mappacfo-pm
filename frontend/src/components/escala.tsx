import { ArrowLeftRight } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { useAtualizarMeuServico, useCadetesEfetivo, usePermutar } from "@/api/efetivo";
import type { Escalado } from "@/api/tipos";
import { SelectNativo } from "@/components/anotacoes";
import { Carregando, ErroCarregar } from "@/components/estados";
import { ErroFormulario } from "@/components/formulario";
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
import { formatarDataHora } from "@/lib/formato";

type Pessoa = { numerica: string; nome_guerra: string };

type Permuta = {
  cadete_anterior: Pessoa | null;
  permutada_por: Pessoa | null;
  permutada_em: string | null;
};

/** Selo ao lado da função quando o CAD de Dia ou o AUX de Oficial trocou quem está nela. */
export function SeloPermutada({ escala }: { escala: Permuta }) {
  if (!escala.cadete_anterior) return null;
  const detalhe = [
    `No lugar de ${escala.cadete_anterior.numerica} · ${escala.cadete_anterior.nome_guerra}`,
    escala.permutada_por && `permutado por ${escala.permutada_por.nome_guerra}`,
    escala.permutada_em && `em ${formatarDataHora(escala.permutada_em)}`,
  ]
    .filter(Boolean)
    .join(", ");
  return (
    <span
      title={detalhe}
      className="ml-1 inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 align-middle text-xs font-bold text-amber-900"
    >
      <ArrowLeftRight aria-hidden className="size-3" />
      Permutado
      <span className="sr-only">: {detalhe}</span>
    </span>
  );
}

/** Escolhe quem assume a função. Se ele já está na escala de hoje, os dois trocam. */
export function DialogPermuta({
  escala,
  escalados,
  onClose,
}: {
  escala: Escalado | null;
  escalados: Escalado[];
  onClose: () => void;
}) {
  // Guarda a última para o conteúdo não sumir durante a animação de fechar.
  const [ultima, setUltima] = useState(escala);
  if (escala && escala !== ultima) setUltima(escala);
  return (
    <Dialog open={escala !== null} onOpenChange={(aberto) => !aberto && onClose()}>
      <DialogContent className="max-h-[90svh] overflow-y-auto sm:max-w-lg">
        {ultima && (
          <FormPermuta key={ultima.id} escala={ultima} escalados={escalados} onClose={onClose} />
        )}
      </DialogContent>
    </Dialog>
  );
}

function FormPermuta({
  escala,
  escalados,
  onClose,
}: {
  escala: Escalado;
  escalados: Escalado[];
  onClose: () => void;
}) {
  const cadetes = useCadetesEfetivo();
  const permutar = usePermutar();
  const [cadeteId, setCadeteId] = useState("");
  const atualizar = useAtualizarMeuServico();
  // Ao abrir, relê a equipe: o aviso "os dois trocam" precisa refletir a escala de agora.
  useEffect(atualizar, [atualizar]);

  const funcaoDe = new Map(escalados.map((e) => [e.cadete.id, e.funcao]));
  const escolhido = cadeteId ? Number(cadeteId) : null;
  const funcaoDoEscolhido = escolhido !== null ? funcaoDe.get(escolhido) : undefined;

  function confirmar() {
    if (escolhido === null) return;
    permutar.mutate(
      { id: escala.id, cadete_id: escolhido },
      {
        onSuccess: () => {
          toast.success(`Permuta registrada em ${escala.funcao}.`);
          onClose();
        },
      },
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>Permutar {escala.funcao}</DialogTitle>
        <DialogDescription>
          Hoje: {escala.cadete.numerica} · {escala.cadete.nome_guerra}. A função fica marcada como
          permutada.
        </DialogDescription>
      </DialogHeader>

      {cadetes.isPending ? (
        <Carregando />
      ) : cadetes.isError ? (
        <ErroCarregar erro={cadetes.error} tentarDeNovo={() => void cadetes.refetch()} />
      ) : (
        <label className="flex flex-col gap-1 text-sm font-bold">
          Quem assume
          <SelectNativo value={cadeteId} onChange={(e) => setCadeteId(e.target.value)}>
            <option value="">Escolha o cadete</option>
            {cadetes.data
              .filter((c) => c.id !== escala.cadete.id)
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.numerica} · {c.nome_guerra} ({c.turma.nome})
                  {funcaoDe.has(c.id) ? ` · de serviço: ${funcaoDe.get(c.id)}` : ""}
                </option>
              ))}
          </SelectNativo>
        </label>
      )}

      {funcaoDoEscolhido && (
        <p className="rounded-md bg-muted p-3 text-sm">
          Ele já está de serviço hoje como <strong>{funcaoDoEscolhido}</strong>: os dois trocam de
          função.
        </p>
      )}

      <ErroFormulario erro={permutar.error} />
      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline">
            Cancelar
          </Button>
        </DialogClose>
        <Button
          variant="sucesso"
          disabled={escolhido === null || permutar.isPending}
          onClick={confirmar}
        >
          {permutar.isPending ? "Aguarde…" : "Permutar"}
        </Button>
      </DialogFooter>
    </div>
  );
}
