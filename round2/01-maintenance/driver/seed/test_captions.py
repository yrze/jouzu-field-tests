import unittest
from captions import caption


class Captions(unittest.TestCase):
    def test_title_case(self):
        self.assertEqual(caption("winter picnic"), "Winter Picnic")
