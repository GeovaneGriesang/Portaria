import fs from "node:fs";
import path from "node:path";

const ARQUIVO = path.join(process.cwd(), "data", "atualizacao.json");

/**
 * Data (dd/mm/aaaa) da última ingestão de boletim, gravada por
 * scripts/atualizar_boletins.py. Devolve null se o arquivo não existir ou
 * não tiver uma data válida, e nesse caso o aviso omite a informação.
 */
export function getUltimaAtualizacao(arquivo: string = ARQUIVO): string | null {
  if (!fs.existsSync(arquivo)) return null;
  const { data } = JSON.parse(fs.readFileSync(arquivo, "utf-8")) as { data?: string };
  const partes = /^(\d{4})-(\d{2})-(\d{2})$/.exec(data ?? "");
  return partes ? `${partes[3]}/${partes[2]}/${partes[1]}` : null;
}
