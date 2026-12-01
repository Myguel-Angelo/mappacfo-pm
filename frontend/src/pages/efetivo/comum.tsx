import type { StatusControle } from "@/api/tipos";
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
