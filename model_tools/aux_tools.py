"""Cálculos auxiliares de solo lectura para el agente."""

import ast
import math
import operator
from fractions import Fraction
from typing import Literal

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
}
UNARY_OPERATORS = {ast.UAdd: operator.pos, ast.USub: operator.neg, ast.Invert: operator.invert}


def evaluate_expression(
    expression: str,
    input_type: Literal["int", "float"],
    output_type: Literal["int", "float", "hex"],
) -> dict[str, str | int | float]:
    """Evaluar aritmética y operaciones de bits, sin nombres ni llamadas.

    int acepta literales decimales, hexadecimales y binarios y conserva las
    divisiones como fracciones exactas. float convierte los operandos a float.
    int y hex de salida exigen un resultado integral, sin truncarlo.
    No simula desbordamientos ni tipos C de tamaño fijo.
    """
    if input_type not in ("int", "float") or output_type not in ("int", "float", "hex"):
        raise ValueError("Tipos admitidos: entrada int/float; salida int/float/hex.")
    if len(expression) > 1024:
        raise ValueError("La expresión supera 1024 caracteres.")
    tree = ast.parse(expression.strip(), mode="eval")
    if sum(1 for _ in ast.walk(tree)) > 128:
        raise ValueError("La expresión supera 128 nodos.")

    def evaluate(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            if input_type == "int" and type(node.value) is not int:
                raise ValueError("Con entrada int todos los operandos deben ser enteros.")
            result = float(node.value) if input_type == "float" else node.value
        elif isinstance(node, ast.UnaryOp) and type(node.op) in UNARY_OPERATORS:
            result = UNARY_OPERATORS[type(node.op)](evaluate(node.operand))
        elif isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            left, right = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, (ast.LShift, ast.RShift)):
                if type(right) is not int or not 0 <= right <= 4096:
                    raise ValueError("El desplazamiento debe ser un entero entre 0 y 4096.")
            if input_type == "int" and isinstance(node.op, ast.Div):
                result = Fraction(left, right)
            else:
                result = OPERATORS[type(node.op)](left, right)
        else:
            raise ValueError("Solo se admiten números, paréntesis y operadores aritméticos o de bits.")

        if isinstance(result, Fraction) and result.denominator == 1:
            result = result.numerator
        if type(result) is float:
            if not math.isfinite(result):
                raise ValueError("El resultado no es un número finito.")
        elif isinstance(result, Fraction):
            if max(result.numerator.bit_length(), result.denominator.bit_length()) > 4096:
                raise ValueError("El resultado supera 4096 bits.")
        elif result.bit_length() > 4096:
            raise ValueError("El resultado supera 4096 bits.")
        return result

    result = evaluate(tree.body)
    if output_type == "float":
        result = float(result)
        if not math.isfinite(result):
            raise ValueError("El resultado no cabe en un float finito.")
    else:
        integer = int(result)
        if result != integer:
            raise ValueError("La salida int/hex exige un resultado entero.")
        result = hex(integer) if output_type == "hex" else integer
    return {
        "expression": expression,
        "input_type": input_type,
        "output_type": output_type,
        "result": result,
    }
