"""Regression examples for the two proofs. The universal argument lives in proofs/grid.md."""
from fractions import Fraction as F
from itertools import combinations, product
import unittest
import xml.etree.ElementTree as ET

from analysis.grid import FIGURE, diagram, transfer


def squared_distance(a, b):
    return sum((x-y)**2 for x, y in zip(a, b))


class Grid(unittest.TestCase):
    def test_similarity(self):
        for a, b in [(2, 5), (5, 2), (3, 3)]:
            points = list(product([F(k*a, 3) for k in range(7)], repeat=2))
            images = {p: transfer(p, a, b) for p in points}
            for p, q in combinations(points, 2):
                self.assertEqual(squared_distance(images[p], images[q]), F(b, a)**2 * squared_distance(p, q))

    def test_distortion(self):
        for cell in range(3):
            xs = [transfer((cell + u, F(1, 2)), 1, 1, warp=True)[0] for u in (0, F(1, 2), 1)]
            a, b, c = xs
            self.assertEqual((a, c), (cell, cell+1))
            self.assertEqual(b-a, F(1, 4))
            self.assertEqual(c-b, 3*(b-a))

    def test_diagram_matches_map(self):
        svg = diagram()
        for label in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}text"):
            float(label.attrib["x"])
            float(label.attrib["y"])
        self.assertEqual(FIGURE.read_text(encoding="utf-8"), svg)
