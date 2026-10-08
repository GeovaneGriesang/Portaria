"use client";

import { assetUrl } from "@/lib/basePath";
import { formatarDataBr } from "@/lib/status";
import type { OutroAto } from "@/lib/types";

interface ResultsListOutrosAtosProps {
  atos: OutroAto[];
}

export function ResultsListOutrosAtos({ atos }: ResultsListOutrosAtosProps) {
  if (atos.length === 0) {
    return (
      <p className="rounded-lg border border-dashed border-neutral-300 p-8 text-center text-sm text-neutral-500 dark:border-neutral-700 dark:text-neutral-400">
        Nenhum documento encontrado com os filtros atuais.
      </p>
    );
  }

  return (
    <ul className="flex flex-col gap-3">
      {atos.map((ato) => (
        <li
          key={ato.id}
          className="flex flex-col gap-3 rounded-lg border border-neutral-200 bg-white p-4 sm:flex-row sm:items-start sm:gap-4 dark:border-neutral-800 dark:bg-neutral-900"
        >
          <div className="flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
                {ato.tipo} {ato.numero}
              </h3>
              {ato.orgao && (
                <span className="rounded-full bg-neutral-100 px-2 py-0.5 text-xs text-neutral-600 dark:bg-neutral-800 dark:text-neutral-300">
                  {ato.orgao}
                </span>
              )}
            </div>

            {ato.ementa && <p className="mt-1 text-sm text-neutral-700 dark:text-neutral-300">{ato.ementa}</p>}

            <p className="mt-1 text-xs text-neutral-500 dark:text-neutral-400">Data: {formatarDataBr(ato.data)}</p>
          </div>

          <a
            href={assetUrl(ato.arquivo)}
            target="_blank"
            rel="noreferrer"
            className="shrink-0 self-start rounded-md border border-if-green px-3 py-1.5 text-xs font-medium text-if-green hover:bg-if-green/10"
          >
            Baixar PDF
          </a>
        </li>
      ))}
    </ul>
  );
}
