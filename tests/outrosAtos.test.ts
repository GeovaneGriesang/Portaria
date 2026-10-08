import path from "node:path";
import { describe, expect, it } from "vitest";
import { getOutrosAtos } from "@/lib/outrosAtos";
import { getTextosOutrosAtos } from "@/lib/outrosAtosTexto";

const FIXTURES_DIR = path.join(__dirname, "fixtures", "outros_atos");

describe("getOutrosAtos", () => {
  it("lê os arquivos de ano e ordena do mais recente para o mais antigo", () => {
    const atos = getOutrosAtos(FIXTURES_DIR);
    expect(atos).toHaveLength(2);
    expect(atos[0]!.mes).toBe(3);
    expect(atos[1]!.mes).toBe(2);
  });

  it("ignora os arquivos <ano>.texto.json (não é um array de OutroAto)", () => {
    const atos = getOutrosAtos(FIXTURES_DIR);
    expect(atos.every((a) => typeof a === "object" && "numero" in a)).toBe(true);
  });

  it("devolve lista vazia quando o diretorio nao existe", () => {
    expect(getOutrosAtos(path.join(__dirname, "fixtures", "inexistente"))).toEqual([]);
  });
});

describe("getTextosOutrosAtos", () => {
  it("lê os arquivos <ano>.texto.json e devolve um mapa id -> texto", () => {
    const textos = getTextosOutrosAtos(FIXTURES_DIR);
    expect(textos.get("2024-resolucao-consup-ifsul-0016")).toContain("PROEJA");
    expect(textos.has("2024-inexistente")).toBe(false);
  });
});
