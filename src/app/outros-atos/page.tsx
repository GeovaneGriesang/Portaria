import { calcularEstatisticasOutrosAtos } from "@/lib/estatisticasOutrosAtos";
import { getOutrosAtos } from "@/lib/outrosAtos";
import { OutrosAtosExplorer } from "@/components/outros-atos/OutrosAtosExplorer";

export default function OutrosAtosPage() {
  const atos = getOutrosAtos();
  const estatisticasIniciais = calcularEstatisticasOutrosAtos(atos);
  const tiposDisponiveis = Array.from(new Set(atos.map((ato) => ato.tipo))).sort((a, b) => a.localeCompare(b, "pt-BR"));

  return <OutrosAtosExplorer estatisticasIniciais={estatisticasIniciais} tiposDisponiveis={tiposDisponiveis} />;
}
