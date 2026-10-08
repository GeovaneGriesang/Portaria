"use client";

import { useState } from "react";
import { assetUrl } from "@/lib/basePath";
import type { EstatisticasOutrosAtos } from "@/lib/estatisticasOutrosAtos";
import {
  FILTROS_OUTROS_ATOS_INICIAIS,
  paramsDeFiltrosOutrosAtos,
  type FiltrosOutrosAtos,
  type TamanhoPaginaOutrosAtos,
} from "@/lib/filtroOutrosAtos";
import type { OutroAto } from "@/lib/types";
import { DashboardStatsOutrosAtos } from "./DashboardStatsOutrosAtos";
import { FilterPanelOutrosAtos } from "./FilterPanelOutrosAtos";
import { ResultsListOutrosAtos } from "./ResultsListOutrosAtos";
import { Pagination } from "../portarias/Pagination";
import { ProgressBar } from "../portarias/ProgressBar";
import type { RespostaBuscaOutrosAtos } from "@/app/api/outros-atos/route";

const TAMANHO_PAGINA_INICIAL: TamanhoPaginaOutrosAtos = "20";

interface OutrosAtosExplorerProps {
  estatisticasIniciais: EstatisticasOutrosAtos;
  tiposDisponiveis: string[];
}

interface Resultado {
  total: number;
  pagina: number;
  atos: OutroAto[];
  estatisticas: EstatisticasOutrosAtos;
}

export function OutrosAtosExplorer({ estatisticasIniciais, tiposDisponiveis }: OutrosAtosExplorerProps) {
  const [filtrosAplicados, setFiltrosAplicados] = useState<FiltrosOutrosAtos>(FILTROS_OUTROS_ATOS_INICIAIS);
  const [tamanhoPaginaAplicado, setTamanhoPaginaAplicado] = useState<TamanhoPaginaOutrosAtos>(TAMANHO_PAGINA_INICIAL);
  const [resultado, setResultado] = useState<Resultado | null>(null);
  const [buscando, setBuscando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  async function buscar(filtros: FiltrosOutrosAtos, tamanhoPagina: TamanhoPaginaOutrosAtos, pagina: number) {
    setBuscando(true);
    setErro(null);
    try {
      const params = paramsDeFiltrosOutrosAtos(filtros, pagina, tamanhoPagina);
      const resposta = await fetch(assetUrl(`/api/outros-atos?${params.toString()}`));
      if (!resposta.ok) throw new Error("Não foi possível buscar os documentos.");

      const dados: RespostaBuscaOutrosAtos = await resposta.json();
      setResultado(dados);
      setFiltrosAplicados(filtros);
      setTamanhoPaginaAplicado(tamanhoPagina);
    } catch {
      setErro("Não foi possível buscar os documentos. Tente novamente.");
    } finally {
      setBuscando(false);
    }
  }

  const tamanhoPaginaNumero = tamanhoPaginaAplicado === "todas" ? resultado?.total || 1 : Number(tamanhoPaginaAplicado);
  const totalPaginas = resultado ? Math.max(1, Math.ceil(resultado.total / tamanhoPaginaNumero)) : 1;

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-6 sm:px-6">
      <p className="text-sm text-neutral-600 dark:text-neutral-400">
        Documentos institucionais que não são portarias — Resoluções do CONSUP, Instruções Normativas, Notas
        Técnicas e afins, publicados junto dos boletins mensais.
      </p>

      <DashboardStatsOutrosAtos estatisticas={resultado?.estatisticas ?? estatisticasIniciais} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[300px_1fr]">
        <FilterPanelOutrosAtos
          filtrosIniciais={filtrosAplicados}
          tamanhoPaginaInicial={tamanhoPaginaAplicado}
          tiposDisponiveis={tiposDisponiveis}
          onBuscar={(filtros, tamanhoPagina) => buscar(filtros, tamanhoPagina, 1)}
          buscando={buscando}
        />

        <div className="flex flex-col gap-4">
          {buscando && <ProgressBar />}

          {erro && <p className="text-sm text-if-red">{erro}</p>}

          {!resultado && !buscando && !erro && (
            <p className="rounded-lg border border-dashed border-neutral-300 p-8 text-center text-sm text-neutral-500 dark:border-neutral-700 dark:text-neutral-400">
              Use os filtros ao lado e clique em &quot;Buscar&quot; para ver os documentos.
            </p>
          )}

          {resultado && (
            <Pagination
              pagina={resultado.pagina}
              totalPaginas={totalPaginas}
              total={resultado.total}
              onIrParaPagina={(pagina) => buscar(filtrosAplicados, tamanhoPaginaAplicado, pagina)}
              tamanhoPagina={tamanhoPaginaAplicado}
              onMudarTamanhoPagina={(tamanho) => buscar(filtrosAplicados, tamanho, 1)}
              disabled={buscando}
            />
          )}

          {resultado && (
            <div className={buscando ? "pointer-events-none opacity-50" : undefined}>
              <ResultsListOutrosAtos atos={resultado.atos} />
            </div>
          )}

          {resultado && (
            <Pagination
              pagina={resultado.pagina}
              totalPaginas={totalPaginas}
              total={resultado.total}
              onIrParaPagina={(pagina) => buscar(filtrosAplicados, tamanhoPaginaAplicado, pagina)}
              tamanhoPagina={tamanhoPaginaAplicado}
              onMudarTamanhoPagina={(tamanho) => buscar(filtrosAplicados, tamanho, 1)}
              disabled={buscando}
            />
          )}
        </div>
      </div>
    </div>
  );
}
