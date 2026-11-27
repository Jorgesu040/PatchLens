"""Esquemas de herramientas auxiliares del agente."""

tools_schemas = [
    {
        "type": "function",
        "name": "evaluate_expression",
        "description": (
            "Calcular expresiones con +, -, *, /, //, %, &, |, ^, <<, >>, ~ y paréntesis. "
            "Usar para verificar direcciones, offsets, tamaños y máscaras antes de citarlos. "
            "Acepta literales decimales, 0x... y 0b...; usa // para división entera exacta. "
            "Devuelve el resultado numérico y su valor hexadecimal cuando es entero. "
            "No interpreta desbordamientos ni tipos C como uint32_t."
        ),
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "maxLength": 1024},
            },
            "required": ["expression"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "get_change_code",
        "description": (
            "Consultar en solo lectura el pseudocódigo completo (old_function.code y new_function.code), "
            "el diff unificado y la procedencia completa (`sources` con `analysis`, `json_path`, `aspects` y `match_types`) "
            "de un cambio del informe normalizado original a partir de su change_id. "
            "Si el cambio corresponde a una función añadida o eliminada, el lado que no exista se devuelve como null."
        ),
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "change_id": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Identificador del cambio en analyses.static_analysis.changes, por ejemplo change_0039.",
                },
            },
            "required": ["change_id"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "list_dynamic_runs",
        "description": "Listar los runs de análisis dinámico disponibles (p. ej. initial, run-1, run-2) con su estado y código de salida.",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "read_dynamic_output",
        "description": (
            "Leer un rango acotado de líneas (1-indexado) de la salida del análisis dinámico en VM "
            "(trace de strace, stdout o stderr) para la versión old o new."
        ),
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "version": {"type": "string", "enum": ["old", "new"], "description": "Versión ejecutada en la VM."},
                "stream": {"type": "string", "enum": ["trace", "stdout", "stderr"], "description": "Salida a consultar."},
                "start_line": {"type": "integer", "minimum": 1, "description": "Primera línea a leer (1-indexada)."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "description": "Número máximo de líneas a devolver (entre 1 y 200)."},
                "run": {"type": ["string", "null"], "description": "ID del run (p. ej. initial, run-1) o null para el más reciente."},
            },
            "required": ["version", "stream", "start_line", "limit", "run"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "search_dynamic_output",
        "description": (
            "Buscar líneas que contengan una subcadena (sin distinguir mayúsculas) en trace, stdout "
            "o stderr del análisis dinámico en VM, devolviendo número de línea y contenido."
        ),
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "version": {"type": "string", "enum": ["old", "new"], "description": "Versión ejecutada en la VM."},
                "stream": {"type": "string", "enum": ["trace", "stdout", "stderr"], "description": "Salida en la que buscar."},
                "query": {"type": "string", "minLength": 1, "maxLength": 256, "description": "Subcadena a buscar (p. ej. openat, connect, ENOENT, execve)."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "description": "Máximo de coincidencias a devolver (entre 1 y 100)."},
                "run": {"type": ["string", "null"], "description": "ID del run (p. ej. initial, run-1) o null para el más reciente."},
            },
            "required": ["version", "stream", "query", "limit", "run"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "set_assessment_metrics",
        "description": (
            "Registrar entre 1 y 6 métricas de valoración del cambio (escala 0-100 o null si está pendiente de medir) "
            "para mostrarlas como tarjetas con indicador circular encima del informe final. "
            "Elige libremente cuántas métricas incluir (pueden ser menos o más de 3, dentro de 1 a 6) y qué dimensiones "
            "definir según el caso: nombres como Seguridad, Funcionalidad, Rendimiento, Confianza al actualizar o "
            "Compatibilidad son solo ejemplos orientativos, no una lista cerrada. Llámala antes de redactar la respuesta final."
        ),
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "metrics": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 6,
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 40,
                                "description": "Identificador breve único (p. ej. security, functionality, performance).",
                            },
                            "label": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 40,
                                "description": "Nombre corto visible en la tarjeta (p. ej. Seguridad, Funcionalidad).",
                            },
                            "score": {
                                "type": ["integer", "null"],
                                "minimum": 0,
                                "maximum": 100,
                                "description": "Puntuación de 0 a 100 basada en evidencia, o null si no se pudo medir.",
                            },
                            "level": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 40,
                                "description": "Etiqueta breve de nivel (p. ej. Prioridad alta, Impacto medio, Pendiente de medir).",
                            },
                            "tone": {
                                "type": "string",
                                "enum": ["safe", "info", "warning", "danger", "neutral"],
                                "description": "Color semántico del anillo: safe (verde), info (azul), warning (ámbar), danger (rojo), neutral (gris).",
                            },
                            "headline": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 120,
                                "description": "Titular corto del hallazgo principal de esta métrica.",
                            },
                            "summary": {
                                "type": "string",
                                "minLength": 1,
                                "maxLength": 400,
                                "description": "Explicación concisa de 1 a 2 frases justificando la puntuación.",
                            },
                            "evidence": {
                                "type": "string",
                                "maxLength": 200,
                                "description": "Referencia breve de evidencia (p. ej. Evidencia estática · new · iniciar_sesion · 0x00102340).",
                            },
                        },
                        "required": [
                            "id",
                            "label",
                            "score",
                            "level",
                            "tone",
                            "headline",
                            "summary",
                            "evidence",
                        ],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["metrics"],
            "additionalProperties": False,
        },
    },
]
