"use client";

import { useEffect, useState } from "react";
import { assetUrl } from "@/lib/basePath";
import { formatarDataBr, formatarDuracao } from "@/lib/status";
import type { RespostaCadeia } from "@/app/api/portarias/cadeia/route";

interface EvolucaoPortariaProps {
  numero: string;
  onFechar: () => void;
}

export function EvolucaoPortaria({ numero, onFechar }: EvolucaoPortariaProps) {
  const [resposta, setResposta] = useState<RespostaCadeia | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    setCarregando(true);
    setErro(null);
    fetch(assetUrl(`/api/portarias/cadeia?numero=${encodeURIComponent(numero)}`))
      .then((res) => {
        if (!res.ok) throw new Error("Não foi possível carregar a linha do tempo.");
        return res.json() as Promise<RespostaCadeia>;
      })
      .then(setResposta)
      .catch(() => setErro("Não foi possível carregar a linha do tempo. Tente novamente."))
      .finally(() => setCarregando(false));
  }, [numero]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onFechar}>
      <div
        className="max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-lg bg-white p-6 dark:bg-neutral-900"
        onClick={(evento) => evento.stopPropagation()}
      >
        <div className="mb-4 flex items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold text-neutral-900 dark:text-neutral-100">Linha do tempo da portaria</h2>
            <p className="text-sm text-neutral-600 dark:text-neutral-400">Portaria {numero}</p>
          </div>
          <button
            type="button"
            onClick={onFechar}
            className="shrink-0 rounded-md px-2 py-1 text-sm text-neutral-500 hover:bg-neutral-100 dark:text-neutral-400 dark:hover:bg-neutral-800"
          >
            Fechar
          </button>
        </div>

        {carregando && <p className="text-sm text-neutral-500 dark:text-neutral-400">Carregando…</p>}
        {erro && <p className="text-sm text-if-red">{erro}</p>}

        {resposta?.cadeia && resposta.cadeia.entradas.length === 1 && !carregando && (
          <p className="mb-3 text-sm text-neutral-500 dark:text-neutral-400">
            Nenhuma outra portaria revoga ou é revogada por esta — vigência isolada.
          </p>
        )}

        {resposta?.cadeia && (
          <>
            <ul className="flex flex-col gap-3">
              {resposta.cadeia.entradas.map((entrada) => (
                <li
                  key={entrada.portaria.id}
                  className={`rounded-lg border p-3 text-sm ${
                    entrada.portaria.numero === resposta.numero
                      ? "border-if-green bg-if-green/5"
                      : "border-neutral-200 dark:border-neutral-800"
                  }`}
                >
                  <p className="font-medium text-neutral-900 dark:text-neutral-100">
                    📄 Portaria n.º {entrada.portaria.numero}
                  </p>
                  <p className="text-neutral-600 dark:text-neutral-400">
                    ▫️ Período: {formatarDataBr(entrada.inicio)} a{" "}
                    {entrada.emAndamento ? "hoje" : formatarDataBr(entrada.fim!)}
                  </p>
                  <p className="text-neutral-600 dark:text-neutral-400">
                    ▫️ Vigência: {formatarDuracao(entrada.duracao)} ({entrada.dias} dias)
                  </p>
                </li>
              ))}
            </ul>

            <div className="mt-3 rounded-lg bg-if-green/10 p-3 text-sm">
              <p className="font-medium text-if-green">📌 Total acumulado</p>
              <p className="text-neutral-700 dark:text-neutral-300">
                {formatarDuracao(resposta.cadeia.duracaoTotal)} ({resposta.cadeia.diasTotal} dias)
              </p>
              <p className="text-xs text-neutral-500 dark:text-neutral-400">
                Período: {formatarDataBr(resposta.cadeia.periodoTotal.inicio)} a{" "}
                {resposta.cadeia.emAndamento ? "hoje" : formatarDataBr(resposta.cadeia.periodoTotal.fim!)}
              </p>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
