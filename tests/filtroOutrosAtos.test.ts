import { describe, expect, it } from "vitest";
import { passaFiltroOutroAto, type FiltrosOutrosAtos } from "@/lib/filtroOutrosAtos";
import type { OutroAto } from "@/lib/types";

function ato(sobrescritas: Partial<OutroAto> = {}): OutroAto {
  return {
    id: "2024-resolucao-consup-ifsul-0016",
    tipo: "Resolução CONSUP",
    orgao: null,
    numero: "0016/2024",
    ano: 2024,
    mes: 3,
    data: "2024-03-27",
    arquivo: "portarias/2024/03 - Março/Outros atos/Resolucao_CONSUP_IFSul_0016_2024-03-27.pdf",
    ementa: "Extinguir o curso de Especialização em Educação.",
    ...sobrescritas,
  };
}

const SEM_FILTRO: FiltrosOutrosAtos = { tipos: new Set(), numero: "", conteudo: "" };

describe("passaFiltroOutroAto", () => {
  it("sem nenhum filtro ativo, aceita qualquer ato", () => {
    expect(passaFiltroOutroAto(ato(), SEM_FILTRO)).toBe(true);
  });

  it("filtro de tipo exige correspondência exata", () => {
    const filtros: FiltrosOutrosAtos = { ...SEM_FILTRO, tipos: new Set(["Instrução Normativa"]) };
    expect(passaFiltroOutroAto(ato({ tipo: "Instrução Normativa" }), filtros)).toBe(true);
    expect(passaFiltroOutroAto(ato({ tipo: "Resolução CONSUP" }), filtros)).toBe(false);
  });

  it("busca por número aceita número parcial e completo", () => {
    expect(passaFiltroOutroAto(ato(), { ...SEM_FILTRO, numero: "0016" })).toBe(true);
    expect(passaFiltroOutroAto(ato(), { ...SEM_FILTRO, numero: "0016/2024" })).toBe(true);
    expect(passaFiltroOutroAto(ato(), { ...SEM_FILTRO, numero: "0017" })).toBe(false);
  });

  it("busca por conteúdo consulta o mapa de textos por id, tolerante a acento", () => {
    const textos = new Map([["2024-resolucao-consup-ifsul-0016", "Extinguir o curso de Especialização em Educação"]]);
    const filtros: FiltrosOutrosAtos = { ...SEM_FILTRO, conteudo: "especializacao em educacao" };
    expect(passaFiltroOutroAto(ato(), filtros, textos)).toBe(true);
    expect(passaFiltroOutroAto(ato({ id: "outro" }), filtros, textos)).toBe(false);
  });

  it("busca por conteúdo sem mapa de textos disponível rejeita tudo", () => {
    expect(passaFiltroOutroAto(ato(), { ...SEM_FILTRO, conteudo: "educação" })).toBe(false);
  });
});
