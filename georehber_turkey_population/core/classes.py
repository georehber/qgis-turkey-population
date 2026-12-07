import math

PALETTES = {
    "blue": [(226, 238, 251), (150, 192, 236), (72, 137, 208), (0, 74, 173), (18, 36, 84)],
    "warm": [(255, 243, 205), (253, 205, 122), (244, 142, 75), (207, 66, 45), (122, 16, 30)],
    "gray": [(242, 242, 242), (200, 200, 200), (150, 150, 150), (95, 95, 95), (35, 35, 35)],
}
DECREASE = [(166, 78, 16), (232, 152, 82), (250, 222, 192)]
INCREASE = [(208, 226, 243), (106, 163, 214), (0, 74, 173)]
NICE_SCALES = (1, 1.25, 1.5, 1.75, 2, 2.25, 2.5, 3, 3.5, 4, 4.5, 5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5, 9, 10)


def format_number(value, lang="tr", decimals=1):
    s = f"{value:,.{decimals}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    if lang == "tr":
        s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return s


def ramp_colors(n, palette="blue"):
    stops = PALETTES[palette]
    if n == 1:
        return [stops[2]]
    out = []
    for i in range(n):
        pos = i * (len(stops) - 1) / (n - 1)
        j = min(int(pos), len(stops) - 2)
        t = pos - j
        out.append(tuple(round(a + (b - a) * t) for a, b in zip(stops[j], stops[j + 1])))
    return out


def round_significant(value, digits=2, mode=round):
    if value <= 0:
        return 0
    step = 10 ** (math.floor(math.log10(value)) - digits + 1)
    if mode is math.floor:
        q = math.floor(value / step + 1e-9)
    elif mode is math.ceil:
        q = math.ceil(value / step - 1e-9)
    else:
        q = math.floor(value / step + 0.5)
    result = q * step
    return round(result, 6) if step < 1 else int(round(result))


def quantile_breaks(values, n):
    ordered = sorted(values)
    last = len(ordered) - 1
    out = []
    for i in range(1, n):
        pos = last * i / n
        lo = int(pos)
        hi = min(lo + 1, last)
        out.append(ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo))
    return out


def class_limits(values, breaks):
    lo, hi = min(values), max(values)
    limits = [round_significant(lo, 2, math.floor)]
    top = round_significant(hi, 2, math.ceil)
    for b in sorted(breaks):
        b = round_significant(b)
        if limits[-1] < b < top and any(_inside(v, limits, b) for v in values) and any(v > b for v in values):
            limits.append(b)
    if top <= limits[-1]:
        top = limits[-1] + 1
    limits.append(top)
    return limits


def change_classes(values):
    size = sorted(abs(v) for v in values)
    small = nice_length(max(size[int((len(size) - 1) * 0.4)], 0.1))
    large = nice_length(max(size[int((len(size) - 1) * 0.8)], small))
    steps = [small, large] if large > small else [small]
    lo, hi = min(values), max(values)
    classes = []
    inner = [-s for s in reversed(steps)] + [0] + steps
    edges = [min(math.floor(lo), inner[0] - 1)] + inner + [max(math.ceil(hi), inner[-1] + 1)]
    half = len(steps) + 1
    colors = (DECREASE if half == 3 else DECREASE[::2]) + (INCREASE if half == 3 else INCREASE[::2])
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        classes.append((a, b, colors[i], i == 0, i == len(edges) - 2))
    while len(classes) > 1 and lo > classes[0][1]:
        classes.pop(0)
    while len(classes) > 1 and hi <= classes[-1][0]:
        classes.pop()
    return classes


def change_label(a, b, first, last, lang="tr"):
    low, high = (format_number(v, lang).replace("-", "−") for v in (a, b))
    if first:
        return f"< {high}"
    return f"> {low}" if last else f"{low} … {high}"


def _inside(value, limits, upper):
    if len(limits) == 1:
        return limits[0] <= value <= upper
    return limits[-1] < value <= upper


def class_index(value, limits):
    for i, upper in enumerate(limits[1:]):
        if value <= upper:
            return i
    return len(limits) - 2


def class_labels(limits, lang="tr"):
    text = [format_number(v, lang, 2 if v < 10 else 0) for v in limits]
    return [f"{a} – {b}" for a, b in zip(text, text[1:])]


def reference_values(biggest, count=4):
    exp = 10 ** math.floor(math.log10(biggest))
    series = [m * e for e in (exp / 1e6, exp / 1e5, exp / 1e4, exp / 1000, exp / 100, exp / 10, exp)
              for m in (1, 2.5, 5)]
    usable = [round(v) for v in series if 1 <= v <= biggest * (1 + 1e-9)]
    return sorted(usable[::-2][:count])


def circle_size(value, biggest, diameter):
    return diameter * math.sqrt(value / biggest)


def nice_scale(minimum):
    if minimum <= 1:
        return 1
    exp = 10 ** math.floor(math.log10(minimum))
    for m in NICE_SCALES:
        if m * exp >= minimum * (1 - 1e-9):
            return round(m * exp)
    return round(10 * exp)


def nice_length(maximum):
    exp = 10 ** math.floor(math.log10(maximum))
    for m in (5, 2, 1):
        if m * exp <= maximum * (1 + 1e-9):
            return m * exp
    return exp


def title_font_size(title, width_mm=277.0):
    return max(9.0, min(20.0, round(width_mm / (max(len(title or ""), 1) * 0.21), 1)))


def free_name(base, taken):
    name, i = base, 2
    while name in taken:
        name = f"{base} ({i})"
        i += 1
    return name
