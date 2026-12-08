import { UserRound } from "lucide-react";

import type { CadetePainel, EstadoDia, StatusControle } from "@/api/tipos";
import { detalheAusencia, ROTULO_ESTADO } from "@/lib/efetivo";
import { formatarData } from "@/lib/formato";
import { cn } from "@/lib/utils";

const ROTULO_STATUS: Record<StatusControle, string> = {
  aplicado: "Aplicado",
  pendente: "Pendente",
  rejeitado: "Rejeitado",
  superado: "Superado",
};

const COR_STATUS: Record<StatusControle, string> = {
  aplicado: "bg-green-100 text-green-900",
  pendente: "bg-amber-100 text-amber-900",
  rejeitado: "bg-red-100 text-red-900",
  superado: "bg-muted text-muted-foreground",
};

export function SeloControle({ status }: { status: StatusControle }) {
  return (
    <span
      className={cn("inline-flex rounded-full px-2 py-0.5 text-xs font-medium", COR_STATUS[status])}
    >
      {ROTULO_STATUS[status]}
    </span>
  );
}

export function Numeros({
  efetivo,
  presentes,
  ausentes,
  className,
}: {
  efetivo: number;
  presentes: number;
  ausentes: number;
  className?: string;
}) {
  return (
    <dl className={cn("grid grid-cols-3 gap-2 text-center", className)}>
      {(
        [
          ["Efetivo", efetivo, "text-primary"],
          ["Presentes", presentes, "text-green-800"],
          ["Ausentes", ausentes, ausentes > 0 ? "text-destructive" : "text-muted-foreground"],
        ] as const
      ).map(([rotulo, valor, cor]) => (
        <div key={rotulo} className="rounded-md bg-muted/50 p-2">
          <dt className="text-xs text-muted-foreground">{rotulo}</dt>
          <dd className={cn("text-2xl font-bold", cor)}>{valor}</dd>
        </div>
      ))}
    </dl>
  );
}

const COR_ESTADO: Record<EstadoDia, string> = {
  presente: "bg-green-500",
  ausente: "bg-red-500",
  sem_registro: "bg-slate-300",
};

/** Os últimos dias do cadete, do mais antigo ao mais recente (o último é o dia mostrado). */
export function Bolinhas({
  historico,
  dias,
  className,
}: {
  historico: EstadoDia[];
  dias: string[];
  className?: string;
}) {
  const descricao = historico
    .map((estado, i) => `${formatarData(dias[i]).slice(0, 5)}: ${ROTULO_ESTADO[estado]}`)
    .join(", ");
  return (
    <span className={cn("flex items-center gap-1", className)}>
      <span className="sr-only">Últimos dias: {descricao}</span>
      {historico.map((estado, i) => (
        <span
          key={dias[i]}
          aria-hidden
          title={`${formatarData(dias[i])}: ${ROTULO_ESTADO[estado]}`}
          className={cn("size-2.5 rounded-full", COR_ESTADO[estado])}
        />
      ))}
    </span>
  );
}

/** Um cadete na grade da turma: ícone, numérica, nome de guerra e os últimos dias. */
export function CartaoCadete({
  cadete,
  dias,
  onClick,
  children,
}: {
  cadete: CadetePainel;
  dias: string[];
  onClick?: () => void;
  children?: React.ReactNode;
}) {
  const ausente = !cadete.presente;
  const Elemento = onClick ? "button" : "div";
  return (
    <Elemento
      {...(onClick ? { type: "button" as const, onClick } : {})}
      className={cn(
        "flex flex-col items-center gap-1 rounded-lg border p-2 text-center",
        ausente ? "border-red-300 bg-red-50" : "bg-background",
        onClick && "transition-colors hover:border-primary",
      )}
      title={ausente ? detalheAusencia(cadete) : undefined}
    >
      <span
        className={cn(
          "flex size-9 items-center justify-center rounded-full",
          ausente ? "bg-red-100 text-red-700" : "bg-primary/10 text-primary",
        )}
      >
        <UserRound className="size-5" aria-hidden />
      </span>
      <span className="text-[0.7rem] text-muted-foreground">{cadete.numerica}</span>
      <span className="w-full truncate text-sm font-bold">{cadete.nome_guerra}</span>
      <Bolinhas historico={cadete.historico} dias={dias} />
      {ausente && (
        <span className="w-full truncate text-[0.7rem] font-medium text-red-700">
          {cadete.motivo?.nome}
        </span>
      )}
      {children}
    </Elemento>
  );
}
