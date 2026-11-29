# Caso 04 · vsftpd sin símbolos (CVE-2011-0762)

**Par:** vsftpd 2.3.2 → 2.3.4 · stripped, -O2 · gpt-6.1-sol

**Qué contiene:** 247 cambios: tope de 1000 iteraciones en los comodines (DoS), memcpy de 8 a 4 bytes, closedir añadido y close(-2) retirado.

**Resultado:** 4 de 4. Avisa de que agotar el presupuesto cuenta como «no coincide».

> **Binarios no incluidos.** Esta demo contiene el informe, el historial del agente, los JSON normalizados, los registros y las salidas del análisis dinámico, pero no los binarios originales ni el proyecto de Ghidra (salvo en los casos de la tienda). Por eso algunas opciones del chat que consultan Ghidra o ejecutan los binarios pueden no funcionar correctamente.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
