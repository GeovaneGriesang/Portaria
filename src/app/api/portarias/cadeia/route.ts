import { NextResponse, type NextRequest } from "next/server";
import { construirCadeiaPortaria, type Sequencia } from "@/lib/evolucaoFuncao";
import { getPortarias } from "@/lib/portarias";

export interface RespostaCadeia {
  numero: string;
  cadeia: Sequencia | null;
}

export async function GET(request: NextRequest) {
  const numero = request.nextUrl.searchParams.get("numero") ?? "";

  if (!numero.trim()) {
    return NextResponse.json({ erro: "Parâmetro 'numero' é obrigatório." }, { status: 400 });
  }

  const cadeia = construirCadeiaPortaria(getPortarias(), numero);

  const resposta: RespostaCadeia = { numero, cadeia };
  return NextResponse.json(resposta);
}
