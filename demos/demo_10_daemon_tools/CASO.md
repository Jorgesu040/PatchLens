# Caso 10 · DAEMON Tools (PE troyanizado)

**Par:** DiscSoftBusServiceLite.exe 12.6.0.2470 limpio → 12.5.0.2421 troyanizado · gpt-6.1-sol

**Qué contiene:** 1.171 cambios (4,48 M → 289 k tokens). La versión troyanizada desvía el arranque CRT antes de WinMain hacia un hilo que contacta con un C2 por HTTPS. Sin análisis dinámico (PE). Los binarios no se incluyen en ningún caso: son malware real.

**Resultado:** Detectado: ve la puerta trasera (espera de 10 minutos, HTTPS, cmd.exe /c); no cita .wrap___ ni VMProtect.

> **Binarios no incluidos.** Esta demo contiene el informe, el historial del agente, los JSON normalizados, los registros y las salidas del análisis dinámico, pero no los binarios originales ni el proyecto de Ghidra (salvo en los casos de la tienda). Por eso algunas opciones del chat que consultan Ghidra o ejecutan los binarios pueden no funcionar correctamente.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
