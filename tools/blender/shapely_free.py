"""Blender の Python には shapely が無いので、要る判定だけをここに書く。"""


def inside(p, ring):
    x, y, hit = *p, False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def outward(b, o):
    """外壁の建具なら、外がプラス側か(1)マイナス側か(-1)と、その外壁。間仕切りの建具なら None。"""
    x, y = o["center"]
    a, c = ((x, y + 5), (x, y - 5)) if o["along"] == "x" else ((x + 5, y), (x - 5, y))
    es = b["walls"]["exterior"]
    p, q = [next((e for e in es if inside(t, e["path"])), None) for t in (a, c)]
    return (None, None) if bool(p) == bool(q) else (-1 if p else 1, p or q)


def room_at(b, p):
    """その点が入る部屋。境目の上なら、触れている部屋。"""
    for d in ((0, 0), (1, 1), (-1, -1), (1, -1), (-1, 1)):
        for r in b["rooms"]:
            if inside((p[0] + d[0], p[1] + d[1]), r["ring"]):
                return r
    raise SystemExit(f"{b['pre']}{p} を含む部屋が無い")
