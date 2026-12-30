"""材質・空・小物の素材を Poly Haven（CC0）から取得する。追加の部品は要らない。

  python tools/assets.py <案件>     work/scene.json に書かれた素材を assets/ に取る

送るのは素材の名前とツール名だけ。出典は assets/出典.md に書く。
"""
import hashlib
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "assets"
AGENT = {"User-Agent": "perse-render/1.0 (architectural rendering from drawings)"}
MAPS = {"Diffuse": "col", "nor_gl": "nor", "Rough": "rough", "Displacement": "disp"}


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=120) as r:
        return r.read()


def save(url, path, md5):
    if path.exists() and hashlib.md5(path.read_bytes()).hexdigest() == md5:
        return
    data = fetch(url)
    if hashlib.md5(data).hexdigest() != md5:
        raise RuntimeError(f"取得した内容が壊れている: {url}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def nearest(options, res):
    """欲しい解像度が無ければ、それ以下で一番大きいもの。"""
    k = lambda r: int(r.rstrip("k"))
    fit = [r for r in options if k(r) <= k(res)]
    return max(fit, key=k) if fit else min(options, key=k)


def get(kind, name, res):
    files = json.loads(fetch(f"https://api.polyhaven.com/files/{name}"))
    folder = STORE / kind / name
    jobs, main = [], {}
    if kind == "textures":
        for src, dst in MAPS.items():
            if src in files:
                q = files[src][nearest(files[src], res)]
                ext = "png" if "png" in q and (dst == "disp" or "jpg" not in q) else "jpg"   # 高さは段差が出ないように 16 bit
                f = q[ext]
                main[dst] = f"{dst}_{res}.{ext}"
                jobs.append((f["url"], folder / main[dst], f["md5"]))
        main["size_m"] = json.loads(fetch(f"https://api.polyhaven.com/info/{name}"))["dimensions"][0] / 1000
    elif kind == "hdris":
        q = files["hdri"][nearest(files["hdri"], res)]
        f = q.get("exr") or q["hdr"]
        main["file"] = f"sky_{res}." + ("exr" if "exr" in q else "hdr")
        jobs.append((f["url"], folder / main["file"], f["md5"]))
    else:
        f = files["blend"][nearest(files["blend"], res)]["blend"]
        main["file"] = f"model_{res}.blend"
        jobs.append((f["url"], folder / main["file"], f["md5"]))
        for p, g in f.get("include", {}).items():
            target = (folder / p).resolve()
            if folder.resolve() not in target.parents:
                raise RuntimeError(f"素材の中のパスがフォルダの外を指している: {p}")
            jobs.append((g["url"], target, g["md5"]))
    for j in jobs:
        save(*j)
    (folder / f"{res}.json").write_text(json.dumps(main), encoding="utf-8")
    return name


def main(project, final=False):
    want = json.loads((Path(project) / "work" / "scene.json").read_text(encoding="utf-8")).get("assets", {})
    todo = [(k, n, r) for k, q in want.items() for n, rs in q.items() for r in rs if (final or k != "hdris" or r != "8k") and not (STORE / k / n / f"{r}.json").exists()]
    with ThreadPoolExecutor(4) as ex:
        for n in ex.map(lambda a: get(*a), todo):
            print("取得:", n, flush=True)
    names = sorted(f"{p.parent.name}/{p.name}" for k in ("textures", "hdris", "models") if (STORE / k).exists() for p in (STORE / k).iterdir())
    if names:
        (STORE / "出典.md").write_text("# 素材の出典\n\n3D assets from Poly Haven (https://polyhaven.com), CC0。\n\n" + "\n".join(f"- https://polyhaven.com/a/{n.split('/')[1]}（{n.split('/')[0]}）" for n in names) + "\n", encoding="utf-8")
    print(f"素材: {len(names)} 個")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1], "--final" in sys.argv)
