# Caso 02 · zip, parche de Debian

**Par:** zip 3.0-15 → 3.0-15+deb13u1 · stripped · gpt-6.1-sol

**Qué contiene:** Con -T/-TT, el nombre del ZIP llega al shell mediante system(); la versión parcheada lo escapa antes.

**Resultado:** Detectado, con matiz: ve el escapado y que system() sigue (caso.md hablaba de execvp). En la VM, con -T y un apóstrofo, old sale con 5 y new con 0.

> **Binarios no incluidos.** Esta demo contiene el informe, el historial del agente, los JSON normalizados, los registros y las salidas del análisis dinámico, pero no los binarios originales ni el proyecto de Ghidra (salvo en los casos de la tienda). Por eso algunas opciones del chat que consultan Ghidra o ejecutan los binarios pueden no funcionar correctamente.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
