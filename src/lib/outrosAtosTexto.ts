import fs from "node:fs";
import path from "node:path";

const DATA_DIR = path.join(process.cwd(), "data", "outros_atos");

/** Mesmo padrão de `getTextosPortarias()` — ver lá para o porquê de ser lazy. */
export function getTextosOutrosAtos(dir: string = DATA_DIR): Map<string, string> {
  const textos = new Map<string, string>();
  if (!fs.existsSync(dir)) return textos;

  const arquivos = fs.readdirSync(dir).filter((nome) => nome.endsWith(".texto.json"));
  for (const nome of arquivos) {
    const conteudo = fs.readFileSync(path.join(dir, nome), "utf-8");
    const porId = JSON.parse(conteudo) as Record<string, string>;
    for (const [id, texto] of Object.entries(porId)) textos.set(id, texto);
  }

  return textos;
}
