export type TamanhoPaginaComum = "20" | "50" | "todas";

interface PaginationProps {
  pagina: number;
  totalPaginas: number;
  total: number;
  onIrParaPagina: (pagina: number) => void;
  tamanhoPagina: TamanhoPaginaComum;
  onMudarTamanhoPagina: (tamanho: TamanhoPaginaComum) => void;
  disabled: boolean;
}

const BUTTON_CLASS =
  "rounded-md border border-if-green px-3 py-1.5 text-sm font-medium text-if-green hover:bg-if-green/10 disabled:cursor-not-allowed disabled:border-neutral-300 disabled:text-neutral-400 disabled:hover:bg-transparent dark:disabled:border-neutral-700 dark:disabled:text-neutral-600";

export function Pagination({
  pagina,
  totalPaginas,
  total,
  onIrParaPagina,
  tamanhoPagina,
  onMudarTamanhoPagina,
  disabled,
}: PaginationProps) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-neutral-600 dark:text-neutral-400">
      <button
        type="button"
        onClick={() => onIrParaPagina(pagina - 1)}
        disabled={disabled || pagina <= 1}
        className={BUTTON_CLASS}
      >
        Anterior
      </button>

      <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-center">
        <span>
          Página {pagina} de {totalPaginas} · {total} resultado{total === 1 ? "" : "s"}
        </span>
        <label className="flex items-center gap-1.5">
          Por página
          <select
            value={tamanhoPagina}
            onChange={(evento) => onMudarTamanhoPagina(evento.target.value as TamanhoPaginaComum)}
            disabled={disabled}
            className="rounded-md border border-neutral-300 bg-white px-2 py-1 text-sm text-neutral-900 focus:border-if-green focus:outline-none focus:ring-1 focus:ring-if-green disabled:cursor-not-allowed disabled:opacity-60 dark:border-neutral-700 dark:bg-neutral-950 dark:text-neutral-100"
          >
            <option value="20">20</option>
            <option value="50">50</option>
            <option value="todas">Todas</option>
          </select>
        </label>
      </div>

      <button
        type="button"
        onClick={() => onIrParaPagina(pagina + 1)}
        disabled={disabled || pagina >= totalPaginas}
        className={BUTTON_CLASS}
      >
        Próxima
      </button>
    </div>
  );
}
