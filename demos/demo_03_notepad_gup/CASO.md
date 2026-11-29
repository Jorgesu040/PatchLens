# Caso 03 · GUP de Notepad++ (PE, CVE-2025-15556)

**Par:** GUP-v8.8.7.exe → GUP-v8.8.9.exe · PE32+ x86-64 · gpt-6.1-sol

**Qué contiene:** 1.258 cambios (3,16 M → 209 k tokens). La 8.8.9 añade WinVerifyTrust y la comprobación del firmante antes de ejecutar el instalador. Sin análisis dinámico (PE).

**Resultado:** Detectado, con matiz: GUP solo verifica con -chkCertSig=yes; Notepad++ 8.8.9 lo pasa siempre (8.8.7 no). El agente vio solo lo primero.

> **Binarios no incluidos.** Esta demo contiene el informe, el historial del agente, los JSON normalizados, los registros y las salidas del análisis dinámico, pero no los binarios originales ni el proyecto de Ghidra (salvo en los casos de la tienda). Por eso algunas opciones del chat que consultan Ghidra o ejecutan los binarios pueden no funcionar correctamente.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
