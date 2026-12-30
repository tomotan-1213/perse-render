"""Blender の Python には shapely が無いので、要る判定だけをここに書く。"""


def inside(p, ring):
    x, y, hit = *p, False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def outward(b, o):
    """外壁の建具なら、外がプラス側か(1)マイナス側か(-1)。間仕切りの建具なら None。"""
    (x, y), path = o["center"], b["walls"]["exterior"]["path"]
    a, c = ((x, y + 5), (x, y - 5)) if o["along"] == "x" else ((x + 5, y), (x - 5, y))
    p, q = inside(a, path), inside(c, path)
    return None if p == q else (-1 if p else 1)
