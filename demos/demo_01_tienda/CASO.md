# Caso 01 · Tienda (sintético con fuente)

**Par:** tienda-v1 → tienda-v2 · ELF con símbolos · gpt-6.1-sol

**Qué contiene:** Programa propio en C con cinco cambios sembrados en el total del pedido: precios, umbral de envío gratis (50 → 80 €), cupones (STAFF50 → VIP20) y un sello 0x61D4.

**Resultado:** 5 de 5, y un hallazgo extra: con un escenario propio en la VM comprueba que un precio NaN supera la validación y recibe sello.

> **Binarios incluidos.** Al ser un programa propio, esta demo incluye los binarios y el proyecto de Ghidra, así que el chat puede volver a consultar ambas versiones. El análisis dinámico necesita además la imagen base instalada con `./install.sh`.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
