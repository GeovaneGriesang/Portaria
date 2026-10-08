import fs from "node:fs";
import path from "node:path";
import type { OutroAto } from "./types";

const DATA_DIR = path.join(process.cwd(), "data", "outros_atos");

/**
 * Mesmo padrão de `getPortarias()`: lê todos os `<dir>/<ano>.json`, sem
 * cache entre requisições. `dir` existe para apontar testes a fixtures
 * isoladas em vez de `data/outros_atos` real.
 */
export function getOutrosAtos(dir: string = DATA_DIR): OutroAto[] {
  if (!fs.existsSync(dir)) return [];

  const arquivos = fs.readdirSync(dir).filter((nome) => nome.endsWith(".json") && !nome.endsWith(".texto.json"));

  const atos = arquivos.flatMap((nome) => {
    const conteudo = fs.readFileSync(path.join(dir, nome), "utf-8");
    return JSON.parse(conteudo) as OutroAto[];
  });

  return atos.sort((a, b) => {
    if (a.ano !== b.ano) return b.ano - a.ano;
    if (a.mes !== b.mes) return b.mes - a.mes;
    return b.numero.localeCompare(a.numero, "pt-BR", { numeric: true });
  });
}
