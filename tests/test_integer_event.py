"""Boundary events on the selected drawing coordinate in C and C++."""

from unittest import TestCase

from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record


class IntegerEvent(TestCase):
    def check(self, event, expr, expected, body="", helper=""):
        site = f"show({expr})"
        src = f"{helper}\nvoid draw() {{\n    {body}\n    {site};\n}}\n"
        for path in ("board.c", "board.cpp"):
            with self.subTest(path=path, event=event, expr=expr, body=body):
                contract = dict(model="integer-event", abi="c8-s16-i32", event=event, index=0)
                report = review(None, {path: src.encode()}, [record(path, src, site)],
                                whole_match=True, facts="argument_policy", contract=contract)
                f = report["items"][0]["after"]["facts"]["argument_policy"]
                self.assertEqual(f["comparison"], expected)
                self.assertEqual(bool(select(report, "argument-policy")[0]), expected != "absent")

    def test_unsigned_limits_and_promotions(self):
        self.check("wrap-add", "4294967294U + 1U", "absent")
        self.check("wrap-add", "4294967295U + 1U", "present")
        self.check("wrap-sub", "1U - 1U", "absent")
        self.check("wrap-sub", "0U - 1U", "present")
        self.check("wrap-sub", "(unsigned short)0 - (unsigned short)1", "absent")

    def test_dependency_survives_copy_but_not_overwrite(self):
        body = "unsigned int rim = 0U - 1U; unsigned int tip = rim; rim = 2U;"
        self.check("wrap-sub", "tip", "present", body)
        self.check("wrap-sub", "rim", "absent", body)

    def test_helper_addition(self):
        helper = "unsigned int extend(unsigned int width) { return width + 1U; }"
        self.check("wrap-add", "extend(4294967295U)", "present", helper=helper)
        self.check("wrap-add", "extend(7U)", "absent", helper=helper)

    def test_negative_conversion_is_not_an_unsigned_subtraction(self):
        self.check("negative-to-unsigned", "shade", "present",
                   "unsigned int shade = 2U; shade = -1;")
        self.check("negative-to-unsigned", "-1 + 0U", "present")
        self.check("negative-to-unsigned", "0U - 1U", "absent")
        self.check("negative-to-unsigned", "-1 + (unsigned char)1", "absent")

    def test_signed_target_stops_at_the_attempt(self):
        self.check("unsigned-to-signed", "(int)2147483647U", "absent")
        self.check("unsigned-to-signed", "(int)2147483648U", "present")
        self.check("unsigned-to-signed", "(int)2147483648U + 1", "unknown")

    def test_narrowing_needs_a_lost_value(self):
        self.check("narrowing", "(unsigned char)255", "absent")
        self.check("narrowing", "(unsigned char)256", "present")
        self.check("narrowing", "(unsigned short)65535U", "absent")
        self.check("narrowing", "(unsigned short)65536U", "present")

    def test_shift_count_uses_promoted_width(self):
        self.check("shift-count", "(unsigned char)1 >> 31", "absent")
        self.check("shift-count", "(unsigned char)1 >> 32", "present")
        self.check("shift-count", "1U << -1", "present")
        self.check("shift-count", "(1U << 32) + 1U", "unknown")
