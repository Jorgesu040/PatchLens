"""Esquemas de herramientas auxiliares del agente."""

tools_schemas = [
    {
        "type": "function",
        "name": "evaluate_expression",
        "description": (
            "Calcular expresiones con +, -, *, /, //, %, &, |, ^, <<, >>, ~ y paréntesis. "
            "Usar para verificar direcciones, offsets, tamaños y máscaras antes de citarlos. "
            "input_type=int conserva enteros y divisiones exactas; float usa punto flotante. "
            "Se aceptan literales 0x... y 0b.... output_type=hex devuelve texto hexadecimal. "
            "Las salidas int y hex exigen un resultado entero. "
            "No interpreta desbordamientos ni tipos C como uint32_t."
        ),
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "maxLength": 1024},
                "input_type": {"type": "string", "enum": ["int", "float"]},
                "output_type": {"type": "string", "enum": ["int", "float", "hex"]},
            },
            "required": ["expression", "input_type", "output_type"],
            "additionalProperties": False,
        },
    },
]
