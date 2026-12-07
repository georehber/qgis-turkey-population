import ast
import os
import random
import string
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from georehber_turkey_population.core import classes as C
from georehber_turkey_population.core.english import STRINGS

PLUGIN = os.path.join(ROOT, "georehber_turkey_population")


@pytest.mark.parametrize("seed", range(40))
@pytest.mark.parametrize("n", [3, 5, 7])
def test_every_value_in_one_nonempty_class(seed, n):
    rnd = random.Random(seed)
    values = [rnd.lognormvariate(4, 2) for _ in range(rnd.randint(1, 300))]
    limits = C.class_limits(values, C.quantile_breaks(values, n))
    assert limits == sorted(set(limits))
    assert limits[0] <= min(values) and limits[-1] >= max(values)
    assert {C.class_index(v, limits) for v in values} == set(range(len(limits) - 1))


def test_single_and_equal_values():
    assert len(C.class_limits([5.0], C.quantile_breaks([5.0], 1))) == 2
    limits = C.class_limits([40, 40, 40], C.quantile_breaks([40, 40, 40], 3))
    assert limits[0] <= 40 <= limits[-1]


def test_round_significant():
    assert C.round_significant(1349) == 1300
    assert C.round_significant(0.0274) == 0.027
    assert C.round_significant(11.4) == 11


def test_labels():
    assert C.class_labels([2.8, 40, 1300], "tr") == ["2,8 – 40", "40 – 1.300"]
    assert C.class_labels([2.8, 40, 1300], "en") == ["2.8 – 40", "40 – 1,300"]


@pytest.mark.parametrize("top,refs", [
    (15701602, [100000, 500000, 2500000, 10000000]), (523193, [5000, 25000, 100000, 500000]), (8, [1, 5])])
def test_reference_values(top, refs):
    assert C.reference_values(top) == refs


def test_circle_area_is_proportional():
    a, b = C.circle_size(100, 400, 14), C.circle_size(400, 400, 14)
    assert b == 14 and abs((b / a) ** 2 - 4) < 1e-9


@pytest.mark.parametrize("palette", list(C.PALETTES))
def test_ramps_get_darker(palette):
    for n in range(2, 8):
        light = [0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in C.ramp_colors(n, palette)]
        assert light == sorted(light, reverse=True) and len(set(light)) == n


def _fields(text):
    return sorted(n for _, n, _, _ in string.Formatter().parse(text) if n)


def test_every_text_has_english():
    used = set()
    for name in os.listdir(PLUGIN):
        if name.endswith(".py"):
            with open(os.path.join(PLUGIN, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr" and \
                        isinstance(node.args[0], ast.Constant):
                    used.add(node.args[0].value)
                if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "STATUS_TEXT":
                    used.update(v.value for v in node.value.values)
    assert used - set(STRINGS) == set()
    assert set(STRINGS) - used == set()
    for tr, en in STRINGS.items():
        assert _fields(tr) == _fields(en), tr


@pytest.mark.parametrize("values", [
    [-12.4, -3, -1, 0, 0.5, 2, 4, 30], [1, 2, 3], [-1, -2, -8], [0], [0, 0], [0.02, -0.03], [5],
    [-60, 400, 3, 2, 1], [i / 7 - 20 for i in range(973)],
])
def test_change_classes_cover_values_and_split_at_zero(values):
    found = C.change_classes(values)
    assert found[0][0] <= min(values) and found[-1][1] >= max(values)
    assert all(a[1] == b[0] for a, b in zip(found, found[1:]))
    assert all(a >= 0 or b <= 0 for a, b, *_ in found)
    for a, b, color, first, last in found:
        assert color in (C.DECREASE if b <= 0 else C.INCREASE)
        assert "-" not in C.change_label(a, b, first, last)
