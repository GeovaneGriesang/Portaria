import type { EstatisticasOutrosAtos } from "@/lib/estatisticasOutrosAtos";

interface DashboardStatsOutrosAtosProps {
  estatisticas: EstatisticasOutrosAtos;
}

export function DashboardStatsOutrosAtos({ estatisticas }: DashboardStatsOutrosAtosProps) {
  const porTipo = Object.entries(estatisticas.porTipo).sort((a, b) => b[1] - a[1]);

  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-col gap-1 rounded-lg border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-900">
        <span className="text-2xl font-semibold tabular-nums text-if-green">{estatisticas.total}</span>
        <span className="text-xs text-neutral-500 dark:text-neutral-400">Documentos encontrados</span>
      </div>

      {porTipo.length > 0 && (
        <div className="rounded-lg border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-900">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-neutral-500 dark:text-neutral-400">
            Por tipo
          </h3>
          <ul className="flex flex-col gap-1.5">
            {porTipo.map(([tipo, total]) => (
              <li key={tipo} className="flex items-center justify-between text-sm text-neutral-700 dark:text-neutral-300">
                <span>{tipo}</span>
                <span className="tabular-nums font-medium text-neutral-900 dark:text-neutral-100">{total}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
