import type { OutroAto } from "./types";

export interface EstatisticasOutrosAtos {
  total: number;
  porTipo: Record<string, number>;
}

/** Mesma ideia de `calcularEstatisticas()` — sem ativas/expiradas, que não existe para outros atos. */
export function calcularEstatisticasOutrosAtos(atos: OutroAto[]): EstatisticasOutrosAtos {
  const porTipo: Record<string, number> = {};
  for (const ato of atos) porTipo[ato.tipo] = (porTipo[ato.tipo] ?? 0) + 1;
  return { total: atos.length, porTipo };
}
