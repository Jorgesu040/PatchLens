# Caso 06.3 · jq con gpt-6.1-sol (512k, análisis reutilizado)

**Par:** jq 1.7 → 1.7.1 · gpt-6.1-sol · umbral de 512k

**Qué contiene:** Reutiliza el análisis de Ghidriff con un contexto mayor (322 k tokens).

**Resultado:** Encuentra la corrección de heap (D+14 → D+15) y recorre todo el índice en 11 iteraciones, sin asignarle la CVE.

> **Binarios no incluidos.** Esta demo contiene el informe, el historial del agente, los JSON normalizados, los registros y las salidas del análisis dinámico, pero no los binarios originales ni el proyecto de Ghidra (salvo en los casos de la tienda). Por eso algunas opciones del chat que consultan Ghidra o ejecutan los binarios pueden no funcionar correctamente.

> **meta.json reconstruido.** Esta ejecución se lanzó reutilizando el análisis de Ghidriff fuera de la interfaz web. Su `meta.json` se ha generado a partir de su historial: las fechas son aproximadas y no tiene registro de progreso.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
