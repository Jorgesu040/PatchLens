# Caso 05 · Expat -O3 (CVE-2022-40674)

**Par:** xmlwf 2.4.8 → 2.4.9 · libexpat estática · abliterated-large-flash

**Qué contiene:** Use-after-free en internalEntityProcessor: doContent añade storeRawNames(). Cambios secundarios en nsattcmp y processXmlDecl.

**Resultado:** Detectado. El más completo: ve también XML_ERROR_NO_MEMORY y versionEnd, y comprueba en la VM el cambio de orden de atributos.

> **Binarios no incluidos.** Esta demo contiene el informe, el historial del agente, los JSON normalizados, los registros y las salidas del análisis dinámico, pero no los binarios originales ni el proyecto de Ghidra (salvo en los casos de la tienda). Por eso algunas opciones del chat que consultan Ghidra o ejecutan los binarios pueden no funcionar correctamente.

Informe del agente: [agent/report.md](agent/report.md). Para importarla, ver [../README.md](../README.md).
