import brasao from "@/assets/brasao-apmgd.webp";

/** Cartão das telas sem login (entrar, esqueci a senha, redefinir). */
export function CartaoDeAcesso({
  titulo,
  children,
}: {
  titulo: string;
  children: React.ReactNode;
}) {
  return (
    <main className="flex min-h-svh items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-[15px] bg-superficie p-6 shadow-[0_4px_10px_rgba(0,0,0,0.5)] sm:p-8">
        <div className="mb-6 flex flex-col items-center gap-2 text-center">
          <img src={brasao} alt="" className="size-20 object-contain" />
          <p className="font-marca text-3xl font-black tracking-wide text-primary">MAPPA</p>
          <h1 className="text-lg font-bold">{titulo}</h1>
        </div>
        {children}
      </div>
    </main>
  );
}
