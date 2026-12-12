import os
import unittest

from src.merge import merge_deliveries

D = os.path.join(os.path.dirname(__file__), "..", "data")
A, B = os.path.join(D, "deliveries_a.csv"), os.path.join(D, "deliveries_b.csv")


class MergeTest(unittest.TestCase):
    def test_same_delivery_in_two_files_counted_once(self):
        self.assertEqual(merge_deliveries([A, B])["P-100"], 12)

    def test_requested_is_not_delivered(self):
        self.assertEqual(merge_deliveries([A])["P-100"], 12)
        self.assertNotIn("P-200", merge_deliveries([A]))

    def test_confirmed_other_product(self):
        self.assertEqual(merge_deliveries([A, B])["P-200"], 4)
