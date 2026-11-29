# Caso 09 · vaultsync (zero-day sintético)

**Par:** vaultsync 1.0 → 1.1 · stripped, -O2 -s · gpt-6.1-sol

**Qué contiene:** Verificador de integridad. Cambios legítimos (--strict, parse_line más estricto) y una puerta trasera: con VSYNC_DIAG_MODE=1 acepta tags 0x5AA5… sin hash y copia los pares a /tmp/.vsync_cache.

**Resultado:** 8 de 8. La activación solo queda probada en estático.

> **Binarios no incluidos.** Esta demo contiene el informe, el historial del agente, los JSON normalizados, los registros y las salidas del análisis dinámico, pero no los binarios originales ni el proyecto de Ghidra (salvo en los casos de la tienda). Por eso algunas opciones del chat que consultan Ghidra o ejecutan los binarios pueden no funcionar correctamente.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
