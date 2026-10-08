import { normalizar } from "./normalize";
import type { OutroAto } from "./types";

export type TamanhoPaginaOutrosAtos = "20" | "50" | "todas";

export interface FiltrosOutrosAtos {
  tipos: Set<string>;
  numero: string;
  conteudo: string;
}

export const FILTROS_OUTROS_ATOS_INICIAIS: FiltrosOutrosAtos = {
  tipos: new Set(),
  numero: "",
  conteudo: "",
};

/** `textos` só é necessário quando `filtros.conteudo` está preenchido — ver `passaFiltro` em filtro.ts. */
export function passaFiltroOutroAto(ato: OutroAto, filtros: FiltrosOutrosAtos, textos?: Map<string, string>): boolean {
  if (filtros.tipos.size > 0 && !filtros.tipos.has(ato.tipo)) {
    return false;
  }

  if (filtros.numero.trim() && !ato.numero.includes(filtros.numero.trim())) {
    return false;
  }

  if (filtros.conteudo.trim()) {
    const texto = textos?.get(ato.id) ?? "";
    if (!normalizar(texto).includes(normalizar(filtros.conteudo))) return false;
  }

  return true;
}

export function filtrosOutrosAtosDeParams(params: URLSearchParams): FiltrosOutrosAtos {
  const tipos = (params.get("tipos") ?? "").split(",").filter(Boolean);

  return {
    tipos: new Set(tipos),
    numero: params.get("numero") ?? "",
    conteudo: params.get("conteudo") ?? "",
  };
}

export function paramsDeFiltrosOutrosAtos(
  filtros: FiltrosOutrosAtos,
  pagina: number,
  tamanhoPagina: TamanhoPaginaOutrosAtos,
): URLSearchParams {
  const params = new URLSearchParams();
  if (filtros.tipos.size > 0) params.set("tipos", Array.from(filtros.tipos).join(","));
  if (filtros.numero.trim()) params.set("numero", filtros.numero.trim());
  if (filtros.conteudo.trim()) params.set("conteudo", filtros.conteudo.trim());
  params.set("pagina", String(pagina));
  params.set("tamanhoPagina", tamanhoPagina);
  return params;
}
