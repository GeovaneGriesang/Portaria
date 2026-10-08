import { NextResponse, type NextRequest } from "next/server";
import { calcularEstatisticasOutrosAtos } from "@/lib/estatisticasOutrosAtos";
import { filtrosOutrosAtosDeParams, passaFiltroOutroAto } from "@/lib/filtroOutrosAtos";
import { getOutrosAtos } from "@/lib/outrosAtos";
import { getTextosOutrosAtos } from "@/lib/outrosAtosTexto";

export interface RespostaBuscaOutrosAtos {
  total: number;
  pagina: number;
  atos: ReturnType<typeof getOutrosAtos>;
  estatisticas: ReturnType<typeof calcularEstatisticasOutrosAtos>;
}

export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const filtros = filtrosOutrosAtosDeParams(params);
  const pagina = Math.max(1, Number(params.get("pagina")) || 1);
  const tamanhoPaginaParam = params.get("tamanhoPagina");

  const textos = filtros.conteudo.trim() ? getTextosOutrosAtos() : undefined;
  const filtrados = getOutrosAtos().filter((ato) => passaFiltroOutroAto(ato, filtros, textos));
  const estatisticas = calcularEstatisticasOutrosAtos(filtrados);

  const tamanhoPagina = tamanhoPaginaParam === "todas" ? filtrados.length : Number(tamanhoPaginaParam) || 20;
  const inicio = (pagina - 1) * tamanhoPagina;
  const atosPagina = tamanhoPagina > 0 ? filtrados.slice(inicio, inicio + tamanhoPagina) : [];

  const resposta: RespostaBuscaOutrosAtos = { total: filtrados.length, pagina, atos: atosPagina, estatisticas };
  return NextResponse.json(resposta);
}
