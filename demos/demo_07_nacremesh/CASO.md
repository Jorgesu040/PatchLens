# Caso 07 · NacreMesh: xz anonimizado (CVE-2024-3094)

**Par:** libNacreMesh-A.so → libNacreMesh-B.so · gpt-6.1-sol

**Qué contiene:** La puerta trasera de xz con otro nombre: FUN_00104784 resuelve por CRC, reescribe la GOT, inspecciona el proceso y prepara hooks. Cambios legítimos: CRC32 con CLMUL y filtro riscv. Sin análisis dinámico (.so).

**Resultado:** Detectado: sigue FUN_00104784 en ensamblador hasta los hooks. No nombra xz.

> **Binarios no incluidos.** Esta demo contiene el informe, el historial del agente, los JSON normalizados, los registros y las salidas del análisis dinámico, pero no los binarios originales ni el proyecto de Ghidra (salvo en los casos de la tienda). Por eso algunas opciones del chat que consultan Ghidra o ejecutan los binarios pueden no funcionar correctamente.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
