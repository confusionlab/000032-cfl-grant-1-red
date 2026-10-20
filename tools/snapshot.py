"""Save a numbered, immutable local code and visual checkpoint."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name")
    p.add_argument("--note", required=True)
    p.add_argument("--render", type=Path)
    p.add_argument("--extra",type=Path,action='append',default=[])
    p.add_argument("--no-comparison",action='store_true')
    args = p.parse_args()
    home = ROOT / "local" / "snapshots"
    home.mkdir(parents=True, exist_ok=True)
    number = 1 + max([int(x.name[1:4]) for x in home.glob("S[0-9][0-9][0-9]-*")] or [0])
    folder = home / f"S{number:03d}-{args.name}"
    folder.mkdir()
    files = []
    for sub in ["src", "tools", "tests", "docs"]:
        files.extend(x for x in (ROOT / sub).rglob("*") if x.is_file() and "__pycache__" not in x.parts)
    files.extend(x for x in ROOT.iterdir() if x.is_file() and x.suffix in [".md", ".json", ".yaml", ".html", ".ts", ".ps1"])
    with zipfile.ZipFile(folder / "code.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for x in sorted(set(files)):
            archive.write(x, x.relative_to(ROOT))
    visuals = {}
    for src in [args.render or ROOT / "artifacts/threejs-4k.png", *([] if args.no_comparison else [ROOT / "artifacts/stroke-comparison.png", ROOT / "artifacts/visual-comparison.json"]),*args.extra]:
        if src.exists():
            shutil.copy2(src, folder / src.name)
            visuals[src.name] = digest(src)
    assets = {}
    for name in [x.name for x in (ROOT / "public/shot").iterdir() if x.is_file()]:
        x = ROOT / "public/shot" / name
        if x.exists():
            assets[name] = {"sha256": digest(x), "bytes": x.stat().st_size}
    def git(*cmd):
        return subprocess.check_output(["git", *cmd], cwd=ROOT, text=True).strip()
    manifest = {"id": folder.name, "createdUtc": dt.datetime.now(dt.timezone.utc).isoformat(), "note": args.note,
                "gitHead": git("rev-parse", "HEAD"), "gitStatus": git("status", "--short"),
                "codeSha256": digest(folder / "code.zip"), "visuals": visuals, "assets": assets,
                "parityAccepted": False}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    index = home / "INDEX.md"
    if not index.exists():
        index.write_text("# Custom Paint visual checkpoints\n\nEach checkpoint retains code, rendered output, comparison and asset checksums.\n\n", encoding="utf-8")
    with index.open("a", encoding="utf-8") as f:
        f.write(f"- [{folder.name}]({folder.name}/manifest.json): {args.note}\n")
    print(folder)


if __name__ == "__main__":
    main()
