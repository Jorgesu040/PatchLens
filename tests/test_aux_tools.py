"""Comprobaciones de cálculo y límites de la herramienta del agente."""

import unittest

from model_tools.aux_tools import evaluate_expression


class EvaluateExpressionTests(unittest.TestCase):
    def test_address_and_mask_operations(self):
        for expression, expected in (
            ("0x13bce8 - 0x19d98", "0x121f50"),
            ("(0x135510 - (-0x67d8)) + 0x2f0", "0x13bfd8"),
            ("(0xff << 8) | 0x12", "0xff12"),
            ("~0xff & 0xffff", "0xff00"),
        ):
            with self.subTest(expression=expression):
                self.assertEqual(evaluate_expression(expression, "int", "hex")["result"], expected)

    def test_exact_integer_division_above_float_precision(self):
        self.assertEqual(
            evaluate_expression("18014398509481986 / 2", "int", "int")["result"],
            9007199254740993,
        )
        self.assertEqual(evaluate_expression("(1 / 3) * 3", "int", "int")["result"], 1)

    def test_requested_types(self):
        self.assertEqual(evaluate_expression("1 / 4", "int", "float")["result"], 0.25)
        self.assertEqual(evaluate_expression("1.5 * 2", "float", "int")["result"], 3)
        for expression, input_type, output_type in (
            ("1.5", "int", "float"), ("1 / 2", "int", "int"),
            ("1.5", "float", "hex"),
        ):
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError):
                    evaluate_expression(expression, input_type, output_type)

    def test_only_numeric_expressions(self):
        for expression in ("__import__('os').getcwd()", "(1).__class__", "True", "[1]", "2 ** 10"):
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError):
                    evaluate_expression(expression, "int", "int")

    def test_invalid_arithmetic_and_resource_limits(self):
        with self.assertRaises(ZeroDivisionError):
            evaluate_expression("1 / 0", "int", "float")
        for expression in ("1 << 1000000", "1e309", "1 << -1"):
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError):
                    evaluate_expression(expression, "float" if "e" in expression else "int", "int")


if __name__ == "__main__":
    unittest.main()
