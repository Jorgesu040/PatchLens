# Caso 06.2 · jq con abliterated-large-flash (60 iteraciones)

**Par:** jq 1.7 → 1.7.1 · abliterated-large-flash · 60 iteraciones

**Qué contiene:** El mismo par con más iteraciones.

**Resultado:** Encuentra la corrección de heap (D+14 → D+15) gracias a search_strings; la de NaN, no.

> **Binarios no incluidos.** Esta demo contiene el informe, el historial del agente, los JSON normalizados, los registros y las salidas del análisis dinámico, pero no los binarios originales ni el proyecto de Ghidra (salvo en los casos de la tienda). Por eso algunas opciones del chat que consultan Ghidra o ejecutan los binarios pueden no funcionar correctamente.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
