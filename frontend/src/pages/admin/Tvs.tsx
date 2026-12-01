import { Copy, Plus, Tv } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useCriarTv, useGestaoTvs, useRevogarTv } from "@/api/efetivo";
import type { PainelTv } from "@/api/tipos";
import { TabelaResponsiva, Titulo, type Coluna } from "@/components/anotacoes";
import { Carregando, ErroCarregar, Vazio } from "@/components/estados";
import { Campo, ErroFormulario } from "@/components/formulario";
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
import { Input } from "@/components/ui/input";
import { formatarDataHora } from "@/lib/formato";
import { DialogConfirmar, SeloAtivo } from "@/pages/admin/comum";

export function Tvs() {
  const consulta = useGestaoTvs();
  const revogar = useRevogarTv();
  const [criando, setCriando] = useState(false);
  const [revogando, setRevogando] = useState<PainelTv | null>(null);

  const colunas: Coluna<PainelTv>[] = [
    { titulo: "TV", celula: (p) => <strong>{p.nome}</strong> },
    {
      titulo: "Criada",
      className: "md:w-44",
      celula: (p) => (
        <>
          {formatarDataHora(p.criado_em)}
          <span className="block text-xs text-muted-foreground">
            por {p.criado_por.nome_guerra}
          </span>
        </>
      ),
    },
    {
      titulo: "Último acesso",
      className: "md:w-40",
      celula: (p) => (p.ultimo_acesso ? formatarDataHora(p.ultimo_acesso) : "Nunca"),
    },
    {
      titulo: "Situação",
      className: "md:w-28",
      celula: (p) => <SeloAtivo ativo={p.ativo} rotulos={["Ativa", "Revogada"]} />,
    },
    {
      titulo: "Ações",
      acoes: true,
      celula: (p) =>
        p.ativo && (
          <Button size="sm" variant="destructive" onClick={() => setRevogando(p)}>
            Revogar
          </Button>
        ),
    },
  ];

  return (
    <>
      <Titulo
        acao={
          <Button variant="sucesso" onClick={() => setCriando(true)}>
            <Plus aria-hidden /> Nova TV
          </Button>
        }
      >
        TVs do efetivo
      </Titulo>
      <p className="mb-4 text-sm text-muted-foreground">
        Cada TV abre um link próprio, sem login, que mostra só o efetivo (turmas, totais e o motivo
        dos ausentes). O link aparece uma vez, ao criar; se vazar, revogue e crie outro.
      </p>

      {consulta.isPending ? (
        <Carregando />
      ) : consulta.isError ? (
        <ErroCarregar erro={consulta.error} tentarDeNovo={() => void consulta.refetch()} />
      ) : consulta.data.length === 0 ? (
        <Vazio>Nenhuma TV cadastrada.</Vazio>
      ) : (
        <TabelaResponsiva
          itens={consulta.data}
          colunas={colunas}
          chave={(p) => p.id}
          legenda="TVs"
        />
      )}

      <Dialog open={criando} onOpenChange={setCriando}>
        <DialogContent>{criando && <NovaTv onClose={() => setCriando(false)} />}</DialogContent>
      </Dialog>

      <DialogConfirmar
        aberto={revogando !== null}
        titulo="Revogar TV"
        rotulo="Revogar"
        perigo
        pendente={revogar.isPending}
        erro={revogar.error}
        onClose={() => {
          setRevogando(null);
          revogar.reset();
        }}
        onConfirmar={() =>
          revogando &&
          revogar.mutate(revogando.id, {
            onSuccess: () => {
              toast.success("TV revogada.");
              setRevogando(null);
            },
          })
        }
      >
        A TV “{revogando?.nome}” para de atualizar e o link deixa de funcionar. Para voltar, crie
        uma TV nova.
      </DialogConfirmar>
    </>
  );
}

function NovaTv({ onClose }: { onClose: () => void }) {
  const criar = useCriarTv();
  const [nome, setNome] = useState("");
  const link = criar.data ? `${window.location.origin}/tv/${criar.data.chave}` : null;

  if (link) {
    return (
      <div className="flex flex-col gap-4">
        <DialogHeader>
          <DialogTitle>
            <Tv className="mr-1 inline size-5" aria-hidden /> Link da TV
          </DialogTitle>
          <DialogDescription>
            Abra este link no navegador da TV e toque em “Tela cheia”. Ele não aparece de novo:
            copie agora.
          </DialogDescription>
        </DialogHeader>
        <code className="rounded-md bg-muted p-3 text-sm break-all">{link}</code>
        <DialogFooter>
          <Button
            variant="outline"
            onClick={() =>
              void navigator.clipboard
                .writeText(link)
                .then(() => toast.success("Link copiado."))
                .catch(() => toast.error("Não deu para copiar; selecione o texto."))
            }
          >
            <Copy aria-hidden /> Copiar
          </Button>
          <Button onClick={onClose}>Já copiei</Button>
        </DialogFooter>
      </div>
    );
  }

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        criar.mutate(nome.trim());
      }}
    >
      <DialogHeader>
        <DialogTitle>Nova TV</DialogTitle>
      </DialogHeader>
      <Campo rotulo="Nome">
        {(props) => (
          <Input
            {...props}
            value={nome}
            maxLength={80}
            placeholder="TV do corpo da guarda"
            onChange={(e) => setNome(e.target.value)}
          />
        )}
      </Campo>
      <ErroFormulario erro={criar.error} />
      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline">
            Cancelar
          </Button>
        </DialogClose>
        <Button type="submit" variant="sucesso" disabled={criar.isPending || !nome.trim()}>
          {criar.isPending ? "Criando…" : "Criar"}
        </Button>
      </DialogFooter>
    </form>
  );
}
