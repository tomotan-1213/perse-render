"""まとめて動かす入口。

  python tools/run.py new    <名前>                      projects/<名前> を作る

  python tools/run.py model  <案件>                      寸法データ → モデル → 図面との照合、視点を決める画面
  python tools/run.py render <案件> [--shots 名前,名前]   試し描き（小さく速い）
  python tools/run.py render <案件> --final              本番（照合に合格したモデルだけ）
  python tools/run.py render <案件> --shots 内観_昼 --view '{"at":[6100,3400,1400],"look":[1500,1200],"lens":24}'
                                                        その場で視点を変えて確かめる
  python tools/run.py render <案件> --cpu                GPU で失敗するとき
  python tools/run.py all    <案件> --preview            図面の読み取りから試し描きまで

手元の PC だけで動く。config.local.toml に [remote] があるときだけ、描画を別の PC に送る（--local で止められる）。
"""
import argparse
import hashlib
import io
import os
import shlex
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
QUIET = ("Fra:", "blend  ", "Blender ", "Read ", "Saved:", "Time:", "WARNING HIPEW", "Device with name")


def blender():
    got = sorted((ROOT / ".blender").glob("*/blender.exe" if os.name == "nt" else "*/blender"))
    if not got:
        raise SystemExit("Blender が無い。先に python tools/setup.py を実行する")
    return got[-1]


def sh(cmd, **k):
    """出力の多い Blender の経過を落として、必要な行だけ見せる。"""
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    p = subprocess.Popen([str(c) for c in cmd], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **k)
    for line in p.stdout:
        if line.strip() and not any(q in line for q in QUIET):
            print(line.rstrip(), flush=True)
    if p.wait():
        raise SystemExit(p.returncode)


def prepare(project):
    sh([PY, "-c", "import sys; sys.path.insert(0, 'tools'); import building, scene; building.prepare(sys.argv[1]); scene.prepare(sys.argv[1])", project])


def bl(script, *args):
    sh([blender(), "--background", "--factory-startup", "--python-exit-code", "3", "--python", ROOT / "tools" / "blender" / script, "--", *args])


def model(project):
    prepare(project)
    bl("model.py", project)
    bl("viewer.py", project)
    sh([PY, "tools/check.py", project])


def remote():
    f = ROOT / "config.local.toml"
    if not f.exists():
        return None
    import tomllib                       # Python 3.11 以上。この設定を使わない人には要らない
    return tomllib.loads(f.read_text(encoding="utf-8")).get("remote")


def render(project, args, local=False):
    prepare(project)
    r = None if local else remote()
    if not r:
        sh([PY, "tools/assets.py", project, *(["--final"] if "--final" in args else [])])
        return bl("render.py", project, *args)
    rel = project.relative_to(ROOT).as_posix()
    host, there = r["host"], r["dir"]
    if subprocess.run(["ssh", "-o", "ConnectTimeout=8", host, "true"]).returncode:
        raise SystemExit(f"描画用の PC（{host}）につながらない。電源を確かめるか、--local を付けて手元で描く")
    blend = f"{rel}/model/model.blend"
    same = subprocess.run(["ssh", host, f"mkdir -p {there}/{shlex.quote(rel)}/renders && touch {there}/.start && sha256sum < {there}/{shlex.quote(blend)}"], capture_output=True, text=True).stdout.split()[:1] == [hashlib.sha256((ROOT / blend).read_bytes()).hexdigest()]
    send = ["tools/assets.py", "tools/blender", *([] if same else [blend]), f"{rel}/work/shapes.json", f"{rel}/work/scene.json", f"{rel}/work/check.json"]
    pack = io.BytesIO()
    with tarfile.open(fileobj=pack, mode="w") as t:
        for p in send:
            if (ROOT / p).exists():
                t.add(ROOT / p, p, filter=lambda i: None if "__pycache__" in i.name else i)
    subprocess.run(["ssh", host, f"mkdir -p {there} && tar xf - -C {there}"], input=pack.getvalue(), check=True)
    q = " ".join(shlex.quote(a) for a in args)
    final = "--final" if "--final" in args else ""
    sh(["ssh", host, f"cd {there} && python3 tools/assets.py {shlex.quote(rel)} {final} && "
        f".blender/*/blender --background --factory-startup --python-exit-code 3 --python tools/blender/render.py -- {shlex.quote(rel)} {q} 2>&1"])
    back = subprocess.run(["ssh", host, f"cd {there} && find {shlex.quote(rel)}/renders -type f -newer .start -print0 | tar cf - --null -T -"], stdout=subprocess.PIPE, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(back)) as t:
        t.extractall(ROOT, filter="data")


def new(name):
    p = ROOT / "projects" / name
    if Path(name).name != name or p.exists():
        raise SystemExit(f"作れない: {p}（同じ名前があるか、使えない名前）")
    (p / "drawings").mkdir(parents=True)
    print(f"{p}\n次は、drawings/ に図面（PDF・DXF）を入れる")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("step", choices=["new", "model", "render", "all"])
    a.add_argument("project")
    a.add_argument("--local", action="store_true")
    a.add_argument("--preview", action="store_true")
    a, rest = a.parse_known_args()
    if a.step == "new":
        return new(a.project)
    project = Path(a.project).resolve()
    if not (project / "building.yaml").exists() and a.step != "all" or not project.is_dir():
        raise SystemExit(f"{project} に building.yaml が無い。案件のフォルダを指定する")
    if not PY.exists():
        raise SystemExit("準備がまだ。先に python tools/setup.py を実行する")
    if a.step == "all":
        sh([PY, "tools/drawing.py", project])
    if a.step in ("model", "all"):
        model(project)
    if a.step in ("render", "all"):
        render(project, rest, a.local)


if __name__ == "__main__":
    main()
