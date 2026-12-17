import type { PeriodoCobertura } from "@/lib/cobertura";

interface DataNoticeProps {
  periodo: PeriodoCobertura | null;
  /** Data (dd/mm/aaaa) em que os dados do site foram atualizados pela última vez. */
  ultimaAtualizacao: string | null;
}

export function DataNotice({ periodo, ultimaAtualizacao }: DataNoticeProps) {
  return (
    <p className="text-xs text-neutral-500 dark:text-neutral-400">
      {periodo && (
        <>
          Boletins de {periodo.inicio} a {periodo.fim} publicados pelo IFSul.{" "}
        </>
      )}
      {ultimaAtualizacao && <>Última atualização: {ultimaAtualizacao}. </>}
      Atenção: o boletim mensal regular de outubro/2023 não foi disponibilizado pelo IFSul. Está publicado
      apenas o boletim extra desse mês (uma portaria).
    </p>
  );
}
