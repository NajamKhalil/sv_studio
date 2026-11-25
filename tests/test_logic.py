"""Tests for four-state logic values and operators."""

import unittest

from svstudio.logic import (
    Bits,
    arithmetic,
    case_compare,
    concat,
    replicate,
    resolve,
    select,
    shift,
)


class LogicTests(unittest.TestCase):
    def test_literal_parsing(self):
        self.assertEqual(Bits.parse("8'hFF").text, "11111111")
        self.assertEqual(Bits.parse("4'b10xz").text, "10xz")
        self.assertEqual(Bits.parse("12").to_uint(), 12)
        self.assertEqual(Bits.parse("'0").text, "0")
        self.assertEqual(Bits.parse("'1").text, "1")

    def test_arithmetic_wraps_to_operand_width(self):
        self.assertEqual(arithmetic("+", Bits.from_int(15, 4), Bits("1")).text, "0000")
        self.assertEqual(arithmetic("-", Bits.from_int(2, 4), Bits.from_int(5, 4)).text, "1101")
        self.assertEqual(arithmetic("*", Bits.from_int(3, 4), Bits.from_int(3, 4)).text, "1001")

    def test_unknowns_propagate(self):
        self.assertTrue(arithmetic("+", Bits("x"), Bits("1")).has_x)
        self.assertIsNone(Bits("x").to_uint())

    def test_shifts_and_selects(self):
        value = Bits.from_int(0b1010, 4)
        self.assertEqual(shift("<<", value, Bits.from_int(1, 4)).text, "0100")
        self.assertEqual(shift(">>", value, Bits.from_int(1, 4)).text, "0101")
        self.assertEqual(select(value, Bits.from_int(0, 4)).text, "0")
        self.assertEqual(select(value, Bits.from_int(3, 4)).text, "1")

    def test_concat_and_replicate(self):
        self.assertEqual(concat([Bits("01"), Bits("11")]).text, "0111")
        self.assertEqual(replicate(Bits.from_int(3, 4), Bits("01")).text, "010101")

    def test_case_comparison(self):
        self.assertEqual(case_compare("===", Bits("x"), Bits("x")).to_uint(), 1)
        self.assertEqual(case_compare("!==", Bits("x"), Bits("0")).to_uint(), 1)
        self.assertEqual(case_compare("case", Bits("x"), Bits("x")).to_uint(), 1)
        self.assertIsNone(case_compare("case", Bits("x"), Bits("1")).to_uint())
        self.assertEqual(case_compare("casex", Bits("x"), Bits("1")).to_uint(), 1)
        self.assertEqual(case_compare("casez", Bits("z"), Bits("0")).to_uint(), 1)

    def test_net_resolution(self):
        self.assertEqual(resolve([Bits("z"), Bits("1")]).text, "1")
        self.assertEqual(resolve([Bits("0"), Bits("1")]).text, "x")
        self.assertEqual(resolve([Bits("z"), Bits("z")]).text, "z")

    def test_signed_and_unsized_literals(self):
        self.assertEqual(Bits.parse("4'shF").text, "1111")
        self.assertEqual(Bits.parse("'b101").text, "101")
        self.assertEqual(Bits.parse("1").width, 32)
        self.assertEqual(Bits.parse("'0").width, 1)
        self.assertEqual(shift("<<", Bits.parse("1"), Bits.from_int(3, 4)).to_uint(), 8)


if __name__ == "__main__":
    unittest.main()
