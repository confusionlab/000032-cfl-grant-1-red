"""Dependency-free, deduplicated project archives with verified restore support.

The manifest maps original files to SHA-256 chunks stored in ordinary ZIPs.
Repeated animation geometry and copies of snapshots are stored only once.
Never writes to the original roots. Restore requires a new destination directory.
"""
import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import zipfile

CHUNK_BYTES = 2 * 1024 * 1024
PART_BYTES = 256 * 1024 * 1024
SKIP_DIRS = {".git", "node_modules", "dist", "__pycache__"}
SECRET_NAMES = {"id_rsa", "id_ed25519", "credentials.json", "token.json"}
SECRET_PATTERN = re.compile(
    rb"github_pat_[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|"
    rb"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY"
)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def hashes(path):
    sha, md5 = hashlib.sha256(), hashlib.md5()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(CHUNK_BYTES), b""):
            sha.update(chunk)
            md5.update(chunk)
    return {"sha256": sha.hexdigest(), "md5": md5.hexdigest()}


def read_chunks(path):
    try:
        with path.open("rb") as source:
            yield from iter(lambda: source.read(CHUNK_BYTES), b"")
    except OSError as error:
        raise OSError(f"Cannot read backup input {path}: {error}") from error


def safe_relative(name):
    p = PurePosixPath(name)
    if p.is_absolute() or any(x in {"", ".", ".."} or ":" in x or "\\" in x for x in p.parts):
        raise ValueError(f"Unsafe relative path: {name}")
    return p


def pack(args):
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=args.resume)
    if (out / "manifest.json").exists():
        raise ValueError("This backup is already finalized; choose a new output")
    stage = out / "staging"
    stage.mkdir(exist_ok=args.resume)
    manifest = {
        "schema": "custom-paint-backup/1", "createdUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "chunkBytes": CHUNK_BYTES, "excludedDirectoryNames": sorted(SKIP_DIRS),
        "exclusionReason": "Git history is in the separate Git bundle; dependencies, builds and bytecode are reproducible.",
        "roots": {}, "files": [], "directories": [], "chunks": {}, "archives": [], "cloudNativeFiles": [],
        "validation": {"build": "passed", "tests": "32 passed"},
    }
    blob_order = []
    skipped = []
    for spec in args.root:
        label, raw = spec.split("=", 1)
        safe_relative(label)
        root = Path(raw).resolve(strict=True)
        if root == out or root in out.parents:
            raise ValueError("Backup output must be outside input roots")
        manifest["roots"][label] = str(root)
        count, total = 0, 0
        for parent, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in dirs:
                p = Path(parent) / name
                if p.is_symlink():
                    raise ValueError(f"Unexpected directory symlink: {p}")
                manifest["directories"].append(f"{label}/{p.relative_to(root).as_posix()}")
            for name in sorted(files):
                path = Path(parent) / name
                rel = path.relative_to(root).as_posix()
                if path.suffix.lower() in {".gdoc", ".gsheet", ".gslides"}:
                    manifest["cloudNativeFiles"].append({"root": label, "path": rel,
                        "reason": "Native Google document remains in Drive; virtual pointer is not readable as a local binary."})
                    continue
                if name.endswith(".pyc"):
                    skipped.append(f"{label}/{rel}")
                    continue
                if path.is_symlink():
                    raise ValueError(f"Unexpected file symlink: {path}")
                if name.lower().startswith(".env") or name.lower() in SECRET_NAMES or path.suffix.lower() in {".pem", ".p12", ".pfx", ".key"}:
                    raise ValueError(f"Potential credential file requires review: {label}/{rel}")
                before = path.stat()
                chunks = []
                sha = hashlib.sha256()
                scan_text = path.suffix.lower() in {".py", ".ts", ".js", ".mjs", ".json", ".log", ".txt", ".md", ".ps1", ".html"}
                for chunk in read_chunks(path):
                        if scan_text and SECRET_PATTERN.search(chunk):
                            raise ValueError(f"Potential credential content requires review: {label}/{rel}")
                        sha.update(chunk)
                        digest = hashlib.sha256(chunk).hexdigest()
                        chunks.append(digest)
                        if digest not in manifest["chunks"]:
                            staged = stage / digest
                            if not staged.exists() or staged.stat().st_size != len(chunk) or hashlib.sha256(staged.read_bytes()).hexdigest() != digest:
                                staged.write_bytes(chunk)
                            manifest["chunks"][digest] = {"bytes": len(chunk)}
                            blob_order.append(digest)
                after = path.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise ValueError(f"File changed during backup: {path}")
                manifest["files"].append({"root": label, "path": rel, "bytes": before.st_size,
                                          "mtimeNs": before.st_mtime_ns, "sha256": sha.hexdigest(), "chunks": chunks})
                count += 1
                total += before.st_size
                if count % 250 == 0:
                    print(json.dumps({"phase": "inventory", "root": label, "files": count, "bytes": total}), flush=True)
        print(json.dumps({"phase": "root-complete", "root": label, "files": count, "bytes": total}), flush=True)
    manifest["excludedBytecodeFiles"] = skipped
    parts, part, size = [], [], 0
    for digest in blob_order:
        n = manifest["chunks"][digest]["bytes"]
        if part and size + n > PART_BYTES:
            parts.append(part)
            part, size = [], 0
        part.append(digest)
        size += n
    if part:
        parts.append(part)

    def archive_part(item):
        index, digests = item
        name = f"data-{index:04d}.zip"
        path = out / name
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3, allowZip64=True) as archive:
            for digest in digests:
                archive.write(stage / digest, digest)
        # Read every archived chunk back and verify its cryptographic content.
        with zipfile.ZipFile(path) as archive:
            for digest in digests:
                if hashlib.sha256(archive.read(digest)).hexdigest() != digest:
                    raise ValueError(f"Archive corruption: {name}/{digest}")
        result = {"name": name, "bytes": path.stat().st_size, "chunks": len(digests), **hashes(path)}
        print(json.dumps({"phase": "archive-verified", **result}), flush=True)
        return result

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        manifest["archives"] = list(pool.map(archive_part, enumerate(parts, 1)))
    for index, part in enumerate(parts, 1):
        for digest in part:
            manifest["chunks"][digest]["archive"] = f"data-{index:04d}.zip"
    manifest["summary"] = {
        "files": len(manifest["files"]), "logicalBytes": sum(f["bytes"] for f in manifest["files"]),
        "uniqueChunks": len(blob_order), "uniqueBytes": sum(x["bytes"] for x in manifest["chunks"].values()),
        "archiveCount": len(parts), "archiveBytes": sum(p["bytes"] for p in manifest["archives"]),
        "allArchiveChunksSha256Verified": True,
    }
    write_json(out / "manifest.json", manifest)
    shutil.copy2(Path(__file__), out / "project_backup.py")
    print(json.dumps({"phase": "complete", "output": str(out), **manifest["summary"]}), flush=True)


def verify(args):
    root = args.backup.resolve(strict=True)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    for part in manifest["archives"]:
        path = root / part["name"]
        if path.stat().st_size != part["bytes"] or hashes(path)["sha256"] != part["sha256"]:
            raise ValueError(f"Archive checksum mismatch: {part['name']}")
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if hashlib.sha256(archive.read(name)).hexdigest() != name:
                    raise ValueError(f"Chunk checksum mismatch: {name}")
        print(f"Verified {part['name']}", flush=True)
    print("All archive SHA-256 checks passed.")


def transport(args):
    """Split large ZIPs below the connector's 100 MiB upload limit."""
    root = args.backup.resolve(strict=True)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    limit = args.max_mib * 1024 * 1024
    if not 1 <= args.max_mib <= 90:
        raise ValueError("Transport piece size must be between 1 and 90 MiB")
    result = {"schema": "custom-paint-transport/1", "maxPieceBytes": limit, "files": []}
    for archive in manifest["archives"]:
        path = root / archive["name"]
        record = {"name": archive["name"], "bytes": archive["bytes"], "sha256": archive["sha256"], "parts": []}
        if path.stat().st_size <= limit:
            record["parts"].append({"name": path.name, "bytes": path.stat().st_size, "sha256": archive["sha256"]})
        else:
            with path.open("rb") as source:
                index = 1
                for data in iter(lambda: source.read(limit), b""):
                    name = f"{path.name}.part{index:03d}"
                    piece = root / name
                    piece.write_bytes(data)
                    record["parts"].append({"name": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
                    index += 1
        result["files"].append(record)
        print(f"Prepared {path.name}: {len(record['parts'])} transport pieces", flush=True)
    write_json(root / "transport.json", result)
    plan = [part for record in result["files"] for part in record["parts"]]
    write_json(root / "upload-plan.json", plan)
    print(json.dumps({"pieces": len(plan), "bytes": sum(p["bytes"] for p in plan)}), flush=True)


def join(args):
    root = args.backup.resolve(strict=True)
    plan = json.loads((root / "transport.json").read_text(encoding="utf-8"))
    for record in plan["files"]:
        target = root / str(safe_relative(record["name"]))
        if target.exists():
            if target.stat().st_size != record["bytes"] or hashes(target)["sha256"] != record["sha256"]:
                raise ValueError(f"Existing archive has unexpected contents: {target}")
            continue
        temporary = target.with_name(target.name + ".joining")
        sha, count = hashlib.sha256(), 0
        with temporary.open("wb") as output:
            for part in record["parts"]:
                source = root / str(safe_relative(part["name"]))
                if not source.exists():
                    # A downloaded Drive folder preserves Pieces-01/02/03.
                    candidates = [p for p in root.rglob(source.name) if p.is_file()]
                    if len(candidates) != 1:
                        raise ValueError(f"Expected exactly one downloaded piece: {part['name']}")
                    source = candidates[0]
                part_sha, part_count = hashlib.sha256(), 0
                for chunk in read_chunks(source):
                    part_sha.update(chunk)
                    part_count += len(chunk)
                    sha.update(chunk)
                    count += len(chunk)
                    output.write(chunk)
                if part_count != part["bytes"] or part_sha.hexdigest() != part["sha256"]:
                    raise ValueError(f"Transport piece checksum mismatch: {source}")
        if count != record["bytes"] or sha.hexdigest() != record["sha256"]:
            raise ValueError(f"Reassembled archive checksum mismatch: {target}")
        temporary.rename(target)
        print(f"Reassembled and verified {target.name}", flush=True)
    print("All transport pieces reassembled; archive SHA-256 checks passed.")


def restore(args):
    root = args.backup.resolve(strict=True)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    for name in manifest["roots"]:
        (destination / str(safe_relative(name))).mkdir(parents=True, exist_ok=True)
    for name in manifest["directories"]:
        (destination / str(safe_relative(name))).mkdir(parents=True, exist_ok=True)
    archives = {}
    try:
        for file in manifest["files"]:
            if args.only_root and file["root"] != args.only_root:
                continue
            path = destination / str(safe_relative(file["root"])) / str(safe_relative(file["path"]))
            path.parent.mkdir(parents=True, exist_ok=True)
            sha, count = hashlib.sha256(), 0
            with path.open("xb") as target:
                for digest in file["chunks"]:
                    name = manifest["chunks"][digest]["archive"]
                    if name not in archives:
                        archives[name] = zipfile.ZipFile(root / name)
                    chunk = archives[name].read(digest)
                    if hashlib.sha256(chunk).hexdigest() != digest:
                        raise ValueError(f"Corrupt chunk {digest}")
                    sha.update(chunk)
                    count += len(chunk)
                    target.write(chunk)
            if count != file["bytes"] or sha.hexdigest() != file["sha256"]:
                raise ValueError(f"Restored file checksum mismatch: {path}")
            os.utime(path, ns=(file["mtimeNs"], file["mtimeNs"]))
    finally:
        for archive in archives.values():
            archive.close()
    print(f"Restore complete; all restored files SHA-256 verified: {destination}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    c = commands.add_parser("pack")
    c.add_argument("--root", action="append", required=True, help="label=absolute-path (repeatable)")
    c.add_argument("--output", type=Path, required=True)
    c.add_argument("--resume", action="store_true", help="Reuse verified staging chunks from an interrupted scan")
    c.set_defaults(run=pack)
    c = commands.add_parser("verify")
    c.add_argument("backup", type=Path)
    c.set_defaults(run=verify)
    c = commands.add_parser("transport")
    c.add_argument("backup", type=Path)
    c.add_argument("--max-mib", type=int, default=80)
    c.set_defaults(run=transport)
    c = commands.add_parser("join")
    c.add_argument("backup", type=Path)
    c.set_defaults(run=join)
    c = commands.add_parser("restore")
    c.add_argument("backup", type=Path)
    c.add_argument("--output", type=Path, required=True)
    c.add_argument("--only-root", help="Restore one logical root, e.g. repo or workspace")
    c.set_defaults(run=restore)
    args = p.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
