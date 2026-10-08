"use client";

import { useState } from "react";
import { type FiltrosOutrosAtos, type TamanhoPaginaOutrosAtos } from "@/lib/filtroOutrosAtos";

interface FilterPanelOutrosAtosProps {
  filtrosIniciais: FiltrosOutrosAtos;
  tamanhoPaginaInicial: TamanhoPaginaOutrosAtos;
  tiposDisponiveis: string[];
  onBuscar: (filtros: FiltrosOutrosAtos, tamanhoPagina: TamanhoPaginaOutrosAtos) => void;
  buscando: boolean;
}

const CHECKBOX_LABEL_CLASS = "flex items-start gap-2 text-sm text-neutral-700 dark:text-neutral-300";
const CHECKBOX_CLASS =
  "mt-0.5 h-4 w-4 shrink-0 rounded border-neutral-300 text-if-green focus:ring-if-green dark:border-neutral-700";
const INPUT_CLASS =
  "w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm text-neutral-900 placeholder:text-neutral-400 focus:border-if-green focus:outline-none focus:ring-1 focus:ring-if-green dark:border-neutral-700 dark:bg-neutral-950 dark:text-neutral-100";

export function FilterPanelOutrosAtos({
  filtrosIniciais,
  tamanhoPaginaInicial,
  tiposDisponiveis,
  onBuscar,
  buscando,
}: FilterPanelOutrosAtosProps) {
  const [filtros, setFiltros] = useState<FiltrosOutrosAtos>(filtrosIniciais);
  const [tamanhoPagina, setTamanhoPagina] = useState<TamanhoPaginaOutrosAtos>(tamanhoPaginaInicial);

  function alternarTipo(tipo: string) {
    const novosTipos = new Set(filtros.tipos);
    if (novosTipos.has(tipo)) novosTipos.delete(tipo);
    else novosTipos.add(tipo);
    setFiltros({ ...filtros, tipos: novosTipos });
  }

  function handleSubmit(evento: React.FormEvent) {
    evento.preventDefault();
    onBuscar(filtros, tamanhoPagina);
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex flex-col gap-5 rounded-lg border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-900"
    >
      <div>
        <label htmlFor="oa-numero" className="mb-1 block text-sm font-medium text-neutral-700 dark:text-neutral-300">
          Número
        </label>
        <input
          id="oa-numero"
          type="text"
          value={filtros.numero}
          onChange={(evento) => setFiltros({ ...filtros, numero: evento.target.value })}
          placeholder="Ex.: 0016/2024 ou 0016"
          className={INPUT_CLASS}
        />
      </div>

      <div>
        <label htmlFor="oa-conteudo" className="mb-1 block text-sm font-medium text-neutral-700 dark:text-neutral-300">
          Buscar no texto do documento
        </label>
        <input
          id="oa-conteudo"
          type="text"
          value={filtros.conteudo}
          onChange={(evento) => setFiltros({ ...filtros, conteudo: evento.target.value })}
          placeholder="Ex.: Jovem Aprendiz"
          className={INPUT_CLASS}
        />
      </div>

      <div>
        <span className="mb-2 block text-sm font-medium text-neutral-700 dark:text-neutral-300">Tipo</span>
        <div className="flex flex-col gap-2">
          {tiposDisponiveis.map((tipo) => (
            <label key={tipo} className={CHECKBOX_LABEL_CLASS}>
              <input
                type="checkbox"
                className={CHECKBOX_CLASS}
                checked={filtros.tipos.has(tipo)}
                onChange={() => alternarTipo(tipo)}
              />
              {tipo}
            </label>
          ))}
        </div>
      </div>

      <div>
        <label htmlFor="oa-tamanho-pagina" className="mb-1 block text-sm font-medium text-neutral-700 dark:text-neutral-300">
          Resultados por página
        </label>
        <select
          id="oa-tamanho-pagina"
          value={tamanhoPagina}
          onChange={(evento) => setTamanhoPagina(evento.target.value as TamanhoPaginaOutrosAtos)}
          className={INPUT_CLASS}
        >
          <option value="20">20</option>
          <option value="50">50</option>
          <option value="todas">Todas</option>
        </select>
      </div>

      <button
        type="submit"
        disabled={buscando}
        className="rounded-md bg-if-green px-4 py-2 text-sm font-medium text-white hover:bg-if-green/90 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {buscando ? "Buscando…" : "Buscar"}
      </button>
    </form>
  );
}
