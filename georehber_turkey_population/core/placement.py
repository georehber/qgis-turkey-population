from dataclasses import dataclass
from itertools import accumulate

SHIFTS = (0.5, 0.25, 0.75, 0.0, 1.0)
CORNERS = ("bl", "br", "tr", "tl")


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self):
        return self.x + self.w

    @property
    def bottom(self):
        return self.y + self.h

    def near(self, other, gap):
        return (self.x < other.right + gap and other.x < self.right + gap
                and self.y < other.bottom + gap and other.y < self.bottom + gap)


class Mask:
    def __init__(self, rows, cell):
        used = [i for i, row in enumerate(rows) if any(row)]
        if not used:
            rows, used = [[1]], [0]
        rows = rows[used[0]:used[-1] + 1]
        columns = [i for i, col in enumerate(zip(*rows)) if any(col)]
        self.cell = cell
        self.left, self.top = columns[0] * cell, used[0] * cell
        self.columns, self.rows = columns[-1] - columns[0] + 1, len(rows)
        self.w, self.h = self.columns * cell, self.rows * cell
        self._sums = [[0] * (self.columns + 1)]
        for row in rows:
            line = accumulate((1 if v else 0 for v in row[columns[0]:columns[-1] + 1]), initial=0)
            self._sums.append([a + b for a, b in zip(line, self._sums[-1])])

    def free(self, rect, x, y, gap):
        x0 = max(int((rect.x - gap - x) / self.cell), 0)
        y0 = max(int((rect.y - gap - y) / self.cell), 0)
        x1 = min(int((rect.right + gap - x) / self.cell) + 1, self.columns)
        y1 = min(int((rect.bottom + gap - y) / self.cell) + 1, self.rows)
        if x0 >= x1 or y0 >= y1:
            return True
        s = self._sums
        return s[y1][x1] - s[y0][x1] - s[y1][x0] + s[y0][x0] == 0


def _options(size, stacks, area, gap):
    w, h = size
    for corner in CORNERS:
        left, top = corner[1] == "l", corner[0] == "t"
        stack = stacks[corner]
        if not stack:
            yield corner, Rect(area.x if left else area.right - w, area.y if top else area.bottom - h, w, h), 0
            continue
        last = stack[-1]
        side = last.right + gap if left else last.x - gap - w
        yield corner, Rect(side, last.y, w, h), 0.5
        yield corner, Rect(side, last.bottom - h, w, h), 1
        yield corner, Rect(last.x if left else last.right - w,
                           last.bottom + gap if top else last.y - gap - h, w, h), 0.5


def _inside(rect, area):
    return (rect.x >= area.x - 1e-6 and rect.y >= area.y - 1e-6
            and rect.right <= area.right + 1e-6 and rect.bottom <= area.bottom + 1e-6)


def place(mask, room, area, title, blocks, wishes, gap):
    if mask.w > room.w or mask.h > room.h:
        return None
    best = [float("inf"), None]
    for i, fy in enumerate(SHIFTS):
        for j, fx in enumerate(SHIFTS):
            x, y = room.x + (room.w - mask.w) * fx, room.y + (room.h - mask.h) * fy
            head = Rect(area.x, area.y, *title)
            if not mask.free(head, x, y, gap / 2):
                continue
            stacks = {c: [] for c in CORNERS}
            stacks["tl"].append(head)
            _search(mask, area, blocks, wishes, gap, (x, y), stacks, [], (i + j) * 0.2, best)
    return best[1]


def _search(mask, area, blocks, wishes, gap, shift, stacks, done, cost, best):
    if cost >= best[0]:
        return
    if len(done) == len(blocks):
        best[0], best[1] = cost, (shift, list(done))
        return
    for corner, rect, extra in _options(blocks[len(done)], stacks, area, gap):
        price = cost + extra + wishes[len(done)].index(corner)
        if price >= best[0] or not _inside(rect, area) or not mask.free(rect, *shift, gap / 2):
            continue
        if any(rect.near(r, gap - 0.01) for s in stacks.values() for r in s):
            continue
        stacks[corner].append(rect)
        done.append(rect)
        _search(mask, area, blocks, wishes, gap, shift, stacks, done, price, best)
        done.pop()
        stacks[corner].pop()
