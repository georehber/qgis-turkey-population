import os
import random
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from georehber_turkey_population.core.placement import Mask, Rect, place

ROOM = Rect(8, 8, 281, 194)
AREA = Rect(11, 11, 275, 188)
BLOCKS = [(32, 38), (58, 28), (62, 17), (56, 10)]
WISHES = [("bl", "tl", "br", "tr"), ("bl", "br", "tr", "tl"), ("br", "bl", "tr", "tl"), ("br", "bl", "tr", "tl")]


def blob(seed, w, h):
    rnd = random.Random(seed)
    rows = [[0] * w for _ in range(h)]
    for _ in range(6):
        a, b = sorted(rnd.sample(range(w + 1), 2))
        c, d = sorted(rnd.sample(range(h + 1), 2))
        for y in range(c, d):
            rows[y][a:b] = [1] * (b - a)
    return rows


def test_mask_is_trimmed():
    m = Mask([[0, 0, 0, 0], [0, 1, 1, 0], [0, 0, 1, 0]], 2)
    assert (m.left, m.top, m.w, m.h) == (2, 2, 4, 4)
    assert m.free(Rect(0, 2, 1.9, 1.9), 0, 0, 0) and not m.free(Rect(2, 0, 1, 1), 0, 0, 0)
    assert m.free(Rect(50, 50, 5, 5), 0, 0, 1)


@pytest.mark.parametrize("seed", range(25))
def test_nothing_overlaps(seed):
    rows = blob(seed, 200, 110)
    mask = Mask(rows, 1)
    found = place(mask, ROOM, AREA, (100, 9), BLOCKS, WISHES, 6)
    if found is None:
        return
    (x, y), spots = found
    assert ROOM.x <= x and x + mask.w <= ROOM.right + 1e-6 and ROOM.y <= y and y + mask.h <= ROOM.bottom + 1e-6
    rects = [Rect(AREA.x, AREA.y, 100, 9)] + spots
    assert [(r.w, r.h) for r in spots] == BLOCKS
    for i, r in enumerate(rects):
        assert mask.free(r, x, y, 0)
        assert r.x >= AREA.x - 1e-6 and r.right <= AREA.right + 1e-6 and r.bottom <= AREA.bottom + 1e-6
        assert not any(r.near(q, 5.9) for q in rects[i + 1:])


def test_too_big_or_full_page_is_refused():
    assert place(Mask([[1] * 300] * 10, 1), ROOM, AREA, (100, 9), BLOCKS, WISHES, 6) is None
    assert place(Mask([[1] * 280] * 193, 1), ROOM, AREA, (100, 9), BLOCKS, WISHES, 6) is None


def test_small_map_always_fits():
    assert place(Mask([[1] * 150] * 60, 1), ROOM, AREA, (100, 9), BLOCKS, WISHES, 6)
