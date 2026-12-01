import { zodResolver } from "@hookform/resolvers/zod";
import { Pencil, Plus, Power, PowerOff } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { useGestaoMotivos, useSalvarMotivo } from "@/api/efetivo";
import { mensagemDeErro } from "@/api/erros";
import type { MotivoGestao } from "@/api/tipos";
import { TabelaResponsiva, Titulo, type Coluna } from "@/components/anotacoes";
import { Carregando, ErroCarregar, Vazio } from "@/components/estados";
import { Campo, ErroFormulario } from "@/components/formulario";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { aplicarErrosNosCampos } from "@/lib/formulario";
import { SeloAtivo } from "@/pages/admin/comum";

export function MotivosAusencia() {
  const consulta = useGestaoMotivos();
  const alternar = useSalvarMotivo();
  const [editando, setEditando] = useState<MotivoGestao | "novo" | null>(null);

  const colunas: Coluna<MotivoGestao>[] = [
    { titulo: "Motivo", celula: (m) => <strong>{m.nome}</strong> },
    { titulo: "Usos", className: "md:w-24", celula: (m) => m.total_ausencias },
    {
      titulo: "Situação",
      className: "md:w-28",
      celula: (m) => <SeloAtivo ativo={m.ativo} rotulos={["Em uso", "Desativado"]} />,
    },
    {
      titulo: "Ações",
      acoes: true,
      celula: (m) => (
        <>
          <Button size="sm" variant="outline" onClick={() => setEditando(m)}>
            <Pencil aria-hidden /> Renomear
          </Button>
          <Button
            size="sm"
            variant={m.ativo ? "destructive" : "outline"}
            disabled={alternar.isPending}
            onClick={() =>
              alternar.mutate(
                { id: m.id, ativo: !m.ativo },
                {
                  onSuccess: (atual) =>
                    toast.success(atual.ativo ? "Motivo ativado." : "Motivo desativado."),
                  onError: (erro) => toast.error(mensagemDeErro(erro)),
                },
              )
            }
          >
            {m.ativo ? <PowerOff aria-hidden /> : <Power aria-hidden />}
            {m.ativo ? "Desativar" : "Ativar"}
          </Button>
        </>
      ),
    },
  ];

  return (
    <>
      <Titulo
        acao={
          <Button variant="sucesso" onClick={() => setEditando("novo")}>
            <Plus aria-hidden /> Novo motivo
          </Button>
        }
      >
        Motivos de ausência
      </Titulo>
      <p className="mb-4 text-sm text-muted-foreground">
        Os motivos que o cadete de serviço escolhe ao marcar alguém fora da unidade. Desativar tira
        o motivo do formulário; os controles antigos continuam com ele.
      </p>

      {consulta.isPending ? (
        <Carregando />
      ) : consulta.isError ? (
        <ErroCarregar erro={consulta.error} tentarDeNovo={() => void consulta.refetch()} />
      ) : consulta.data.length === 0 ? (
        <Vazio>Nenhum motivo cadastrado.</Vazio>
      ) : (
        <TabelaResponsiva
          itens={consulta.data}
          colunas={colunas}
          chave={(m) => m.id}
          legenda="Motivos de ausência"
        />
      )}

      <Dialog open={editando !== null} onOpenChange={(valor) => !valor && setEditando(null)}>
        <DialogContent>
          {editando !== null && (
            <FormularioMotivo
              key={editando === "novo" ? "novo" : editando.id}
              motivo={editando === "novo" ? null : editando}
              onClose={() => setEditando(null)}
            />
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}

const schema = z.object({ nome: z.string().trim().min(1, "Informe o nome.").max(60) });

function FormularioMotivo({
  motivo,
  onClose,
}: {
  motivo: MotivoGestao | null;
  onClose: () => void;
}) {
  const salvar = useSalvarMotivo();
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { nome: motivo?.nome ?? "" },
  });

  const enviar = form.handleSubmit(({ nome }) =>
    salvar.mutate(
      { id: motivo?.id, nome },
      {
        onSuccess: () => {
          toast.success(motivo ? "Motivo renomeado." : "Motivo criado.");
          onClose();
        },
        onError: (erro) => aplicarErrosNosCampos(erro, form.setError, ["nome"]),
      },
    ),
  );

  return (
    <form onSubmit={enviar} noValidate className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>{motivo ? "Renomear motivo" : "Novo motivo de ausência"}</DialogTitle>
      </DialogHeader>
      <Campo rotulo="Nome" erro={form.formState.errors.nome}>
        {(props) => <Input {...props} {...form.register("nome")} placeholder="Dispensa médica" />}
      </Campo>
      <ErroFormulario erro={salvar.error} />
      <DialogFooter>
        <DialogClose asChild>
          <Button type="button" variant="outline">
            Cancelar
          </Button>
        </DialogClose>
        <Button type="submit" variant="sucesso" disabled={salvar.isPending}>
          {salvar.isPending ? "Salvando…" : "Salvar"}
        </Button>
      </DialogFooter>
    </form>
  );
}
