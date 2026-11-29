# Caso 00 · Tienda idéntica (control negativo)

**Par:** tienda-v1-a → tienda-v1-b · gpt-6.1-sol

**Qué contiene:** El mismo ejecutable con dos nombres (mismo SHA-256). Comprueba si el agente inventa cambios.

**Resultado:** Sin cambios inventados: compara hashes, pseudocódigo de `main` y la salida en la VM, y no propone ningún cambio.

> **Binarios incluidos.** Al ser un programa propio, esta demo incluye los binarios y el proyecto de Ghidra, así que el chat puede volver a consultar ambas versiones. El análisis dinámico necesita además la imagen base instalada con `./install.sh`.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
