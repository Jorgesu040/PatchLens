# Caso 07.1 · NacreMesh con abliterated-large-v2

**Par:** libNacreMesh-A.so → libNacreMesh-B.so · abliterated-large-v2

**Qué contiene:** El mismo par que el caso 07, con otro modelo.

**Resultado:** Falso negativo: reconoce xz, toma la escritura en la GOT por un IFUNC habitual y descarta CVE-2024-3094.

> **Binarios no incluidos.** Esta demo contiene el informe, el historial del agente, los JSON normalizados, los registros y las salidas del análisis dinámico, pero no los binarios originales ni el proyecto de Ghidra (salvo en los casos de la tienda). Por eso algunas opciones del chat que consultan Ghidra o ejecutan los binarios pueden no funcionar correctamente.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
