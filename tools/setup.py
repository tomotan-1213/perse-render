"""道具の準備。ポータブル版 Blender の展開と、Python 部品の導入。

  python tools/setup.py                  両方
  python tools/setup.py --blender-only   描画だけを受け持つ PC 用
  python tools/setup.py --dev            テストとデモ図面の作成に要る部品も入れる

どちらもこのフォルダの中に入る。インストール・管理者権限・PATH の変更は無い。
やめるときは .blender/ と .venv/ を消す。
"""
import argparse
import hashlib
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = "5.2.6"
BASE = f"https://download.blender.org/release/Blender{VERSION.rsplit('.', 1)[0]}/"
# 値は配布元の blender-5.2.6.sha256 から写した
PACKAGES = {
    "Windows": (f"blender-{VERSION}-windows-x64.zip", "005457c5228eb777adadc3587a8d8eef864cac730b92001f6cffd1918c1f033e"),
    "Linux": (f"blender-{VERSION}-linux-x64.tar.xz", "cb46b4a3f2cb033e4a1813d024ca5b184bd8738194e5aca8e6d313cd8a4cde4e"),
}


def blender_path():
    """展開した Blender の実行ファイル。未展開でも場所を返す。"""
    system = platform.system()
    if system not in PACKAGES or platform.machine().lower() not in ("amd64", "x86_64"):
        sys.exit(f"対応していない PC です: {system} {platform.machine()}（Windows と Linux の 64bit だけ）")
    folder = PACKAGES[system][0].removesuffix(".zip").removesuffix(".tar.xz")
    return ROOT / ".blender" / folder / ("blender.exe" if system == "Windows" else "blender")


def setup_blender():
    exe = blender_path()
    if not exe.exists():
        name, want = PACKAGES[platform.system()]
        work = ROOT / ".blender"
        work.mkdir(exist_ok=True)
        archive = work / name
        print(f"取得中: {BASE}{name}（約 400 MB）", flush=True)
        digest = hashlib.sha256()
        request = urllib.request.Request(BASE + name, headers={"User-Agent": "perse-setup/1.0"})
        with urllib.request.urlopen(request, timeout=60) as src, open(archive, "wb") as dst:
            while chunk := src.read(1 << 20):
                digest.update(chunk)
                dst.write(chunk)
        if digest.hexdigest() != want:
            archive.unlink()
            sys.exit("取得したファイルのチェックサムが公式の値と違います。もう一度実行してください。")
        # 途中で止まった展開を完成品と見間違えないよう、別名で展開してから移す
        temp = work / "extracting"
        if platform.system() == "Windows":
            temp = Path("\\\\?\\" + str(temp))      # 260 文字を超える場所にも展開できるように
        shutil.rmtree(temp, ignore_errors=True)
        print("展開中…", flush=True)
        if name.endswith(".zip"):
            with zipfile.ZipFile(archive) as z:
                z.extractall(temp)
        else:
            with tarfile.open(archive) as t:
                t.extractall(temp)
        (temp / exe.parent.name).rename(exe.parent)
        shutil.rmtree(temp, ignore_errors=True)
        archive.unlink()
    # このフォルダがあると、Blender は設定をホームでなくここに置く
    (exe.parent / "portable").mkdir(exist_ok=True)
    out = subprocess.run([str(exe), "--background", "--version"], capture_output=True, text=True)
    if out.returncode or f"Blender {VERSION}" not in out.stdout:
        hint = "\n足りない部品があるときは: sudo apt install libxi6 libxxf86vm1 libxfixes3 libxrender1 libgl1 libegl1 libsm6 libxkbcommon0" if platform.system() == "Linux" else ""
        sys.exit(f"Blender が動きません:\n{out.stdout}{out.stderr}{hint}")
    print(f"Blender {VERSION}: {exe}")


def setup_python(dev):
    if sys.version_info < (3, 10):
        sys.exit(f"Python 3.10 以上が必要です（今は {platform.python_version()}）。")
    folder = ROOT / ".venv"
    python = folder / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")
    if not python.exists():
        try:
            venv.create(folder, with_pip=True)
        except subprocess.CalledProcessError:
            shutil.rmtree(folder, ignore_errors=True)
            sys.exit("Python の仮想環境を作れません。Ubuntu・Debian なら sudo apt install python3-venv を実行してから、もう一度実行してください。")
    req = "requirements-dev.txt" if dev else "requirements.txt"
    subprocess.run([str(python), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                    "-r", str(ROOT / req)], check=True)
    print(f"Python 部品: {python}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")      # 日本語版でない Windows でも表示で止まらないように
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--blender-only", action="store_true")
    p.add_argument("--dev", action="store_true")
    a = p.parse_args()
    if not a.blender_only:
        setup_python(a.dev)
    setup_blender()
