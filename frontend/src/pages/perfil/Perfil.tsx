import { Camera, ImagePlus, Trash2, Upload } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { LIMITE_FOTO_MB, validarFoto, useEnviarFoto, useRemoverFoto } from "@/api/foto";
import { useUsuario } from "@/auth/sessao";
import { ErroFormulario } from "@/components/formulario";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { iniciais } from "@/lib/formato";
import { cn } from "@/lib/utils";

export function Perfil() {
  const usuario = useUsuario();
  const enviar = useEnviarFoto();
  const remover = useRemoverFoto();
  const idEntrada = useId();
  const entrada = useRef<HTMLInputElement>(null);

  const [escolhida, setEscolhida] = useState<File | null>(null);
  const [problema, setProblema] = useState<string | null>(null);
  const [arrastando, setArrastando] = useState(false);

  // A prévia é um link local para o arquivo escolhido; solta a memória ao trocar ou sair.
  const previa = useMemo(() => (escolhida ? URL.createObjectURL(escolhida) : null), [escolhida]);
  useEffect(() => {
    return () => {
      if (previa) URL.revokeObjectURL(previa);
    };
  }, [previa]);

  function escolher(arquivo: File | undefined) {
    enviar.reset();
    const erro = arquivo ? validarFoto(arquivo) : null;
    setProblema(erro);
    setEscolhida(arquivo && !erro ? arquivo : null);
    if (entrada.current) entrada.current.value = ""; // permite escolher o mesmo arquivo de novo
  }

  function cancelar() {
    setEscolhida(null);
    setProblema(null);
    enviar.reset();
  }

  function salvar() {
    if (!escolhida) return;
    enviar.mutate(escolhida, {
      onSuccess: () => {
        toast.success("Foto atualizada.");
        setEscolhida(null);
      },
    });
  }

  const fotoAtual = usuario.foto_url;
  const ocupado = enviar.isPending || remover.isPending;

  return (
    <section className="mx-auto flex max-w-md flex-col gap-6">
      <h1 className="text-2xl font-bold text-primary">Minha foto</h1>

      <div className="flex flex-col items-center gap-5 rounded-xl bg-card p-6 shadow-sm ring-1 ring-border">
        <div className="relative">
          <Avatar className="size-40 ring-4 ring-primary/20 after:border-0">
            {(previa ?? fotoAtual) && (
              <AvatarImage src={previa ?? fotoAtual ?? undefined} alt="Sua foto de perfil" />
            )}
            <AvatarFallback className="bg-primary text-4xl font-bold text-primary-foreground">
              {iniciais(usuario.nome)}
            </AvatarFallback>
          </Avatar>
          {previa && (
            <span className="absolute -bottom-2 left-1/2 -translate-x-1/2 rounded-full bg-sucesso px-3 py-0.5 text-xs font-bold whitespace-nowrap text-white">
              Prévia
            </span>
          )}
        </div>

        <div className="text-center">
          <p className="text-lg font-bold">{usuario.nome}</p>
          <p className="text-sm text-muted-foreground">
            {usuario.numerica}
            {usuario.perfil && ` · ${usuario.perfil}`}
          </p>
        </div>

        {/* Arrastar é um atalho: o rótulo + input continuam sendo o caminho por teclado. */}
        <div
          role="presentation"
          className="w-full"
          onDragOver={(e) => {
            e.preventDefault();
            setArrastando(true);
          }}
          onDragLeave={() => setArrastando(false)}
          onDrop={(e) => {
            e.preventDefault();
            setArrastando(false);
            escolher(e.dataTransfer.files[0]);
          }}
        >
          <label
            htmlFor={idEntrada}
            className={cn(
              "flex w-full cursor-pointer flex-col items-center gap-1 rounded-lg border-2 border-dashed border-border px-4 py-5 text-center text-sm transition-colors hover:border-primary hover:bg-accent focus-within:ring-3 focus-within:ring-ring/50",
              arrastando && "border-primary bg-accent",
            )}
          >
            <ImagePlus className="size-6 text-primary" aria-hidden />
            <span className="font-bold">Escolher uma foto</span>
            <span className="text-muted-foreground">ou arraste o arquivo até aqui</span>
            <input
              ref={entrada}
              id={idEntrada}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              className="sr-only"
              onChange={(e) => escolher(e.target.files?.[0])}
            />
          </label>
        </div>

        <p className="text-center text-xs text-muted-foreground">
          JPG, PNG ou WebP, até {LIMITE_FOTO_MB} MB. A foto é recortada em quadrado, então prefira
          uma com o rosto centralizado.
        </p>

        {problema && (
          <p role="alert" className="text-center text-sm font-medium text-destructive">
            {problema}
          </p>
        )}
        <ErroFormulario erro={enviar.error ?? remover.error} />

        {escolhida ? (
          <div className="flex w-full flex-col gap-2 sm:flex-row">
            <Button
              size="lg"
              variant="sucesso"
              className="flex-1"
              onClick={salvar}
              disabled={ocupado}
            >
              <Upload aria-hidden /> {enviar.isPending ? "Enviando…" : "Salvar foto"}
            </Button>
            <Button size="lg" variant="outline" onClick={cancelar} disabled={ocupado}>
              Cancelar
            </Button>
          </div>
        ) : (
          fotoAtual && (
            <Button
              variant="destructive"
              disabled={ocupado}
              onClick={() =>
                remover.mutate(undefined, { onSuccess: () => toast.success("Foto removida.") })
              }
            >
              <Trash2 aria-hidden /> {remover.isPending ? "Removendo…" : "Remover foto"}
            </Button>
          )
        )}
      </div>

      <p className="flex items-center justify-center gap-1.5 text-xs text-muted-foreground">
        <Camera className="size-3.5" aria-hidden /> Sua foto aparece no menu do seu perfil.
      </p>
    </section>
  );
}
