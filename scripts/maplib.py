"""Спільні функції для карти: нормалізація назв і розбір шляхів."""
import re

STOP = {"район", "р-н", "області", "область", "обл.", "обл", "громада", "громади", "територіальна", "територіальної",
        "міська", "міської", "селищна", "селищної", "сільська", "сільської", "місто", "м.", "м", "смт", "селище", "с.", "с",
        "територіальні", "громад"}

def norm(s):
    """'Куп’янська територіальна громада' -> 'куп'янська'; 'м. Харків' -> 'харків'."""
    s = (s or "").lower()
    for ch in "’ʼ`´":
        s = s.replace(ch, "'")
    s = re.sub(r"\(.*?\)", " ", s)
    toks = [t for t in re.split(r"[\s,;]+", s) if t and t not in STOP]
    return " ".join(toks)

def region_keys(regions):
    """regions — список (id, назва, регулярний вираз) з fetch.REGIONS. Повертає {норм.назва: id}."""
    out = {}
    for rid, name, _ in regions:
        out[norm(name)] = rid
    out["київ"] = "kyiv"
    return out

def oblast_id(name, keys):
    n = norm(name)
    if "крим" in n or "севастопол" in n:
        return "crimea"
    return keys.get(n)

def parse_d(d):
    """Мій компактний формат: 'Mx y l dx dy dx dy z M…' (відносні кроки) -> список кілець [(x, y), …]."""
    rings, cur, x, y, mode = [], None, 0, 0, None
    toks = re.findall(r"[MlLz]|-?\d+", d)
    i = 0
    while i < len(toks):
        t = toks[i]
        if t in "MlL":
            mode = t
            i += 1
            continue
        if t == "z":
            if cur:
                rings.append(cur)
            cur, mode = None, None
            i += 1
            continue
        a, b = int(toks[i]), int(toks[i + 1])
        i += 2
        if mode == "M":
            x, y, cur = a, b, [(a, b)]
            mode = "l"
        elif mode == "l":
            x, y = x + a, y + b
            cur.append((x, y))
        else:
            x, y = a, b
            cur.append((x, y))
    if cur:
        rings.append(cur)
    return rings
