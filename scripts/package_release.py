"""Build matching Windows ZIP and Linux tar installers from committed source bytes."""

import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def source_files():
    listing = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    names = listing.decode().rstrip("\0").split("\0")
    files = {}
    for name in names:
        content = subprocess.check_output(["git", "show", "HEAD:" + name], cwd=ROOT)
        files[name] = content
    version = json.loads(files["plugins/token-mods/.codex-plugin/plugin.json"])["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Release version must be a stable semantic version.")
    manifest_names = set()
    for row in files["SHA256SUMS.txt"].decode().splitlines():
        expected, name = row.split("  ", 1)
        manifest_names.add(name)
        if hashlib.sha256(files[name]).hexdigest() != expected:
            raise ValueError("Source checksum mismatch: " + name)
    if manifest_names != files.keys() - {"SHA256SUMS.txt"}:
        raise ValueError("The source manifest must cover every packaged file.")
    required = {
        "Install-Windows.cmd",
        "install-linux.sh",
        "install.py",
        "deployment.py",
        "install_state.py",
        "plugins/token-mods/skills/SKILL.md",
    }
    if not required.issubset(files):
        raise ValueError("Installer source is incomplete.")
    return version, files


def write_archives(output, version, files):
    output.mkdir(parents=True, exist_ok=True)
    prefix = "Codex-Token-Mods-" + version
    windows = output / (prefix + "-Windows.zip")
    linux = output / (prefix + "-Linux.tar.gz")
    with zipfile.ZipFile(windows, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in sorted(files.items()):
            entry = zipfile.ZipInfo(prefix + "/" + name)
            entry.external_attr = (0o100644 << 16)
            archive.writestr(entry, content, compress_type=zipfile.ZIP_DEFLATED)
    with (
        linux.open("wb") as raw,
        gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w") as archive,
    ):
        for name, content in sorted(files.items()):
            entry = tarfile.TarInfo(prefix + "/" + name)
            entry.size = len(content)
            entry.mode = 0o755 if name.endswith(".sh") else 0o644
            archive.addfile(entry, io.BytesIO(content))
    checksums = output / "SHA256SUMS-release.txt"
    rows = []
    for path in (windows, linux):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append(digest + "  " + path.name)
    checksums.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(json.dumps(dict(version=version, files=len(files), assets=[windows.name, linux.name])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    version, files = source_files()
    write_archives(args.output, version, files)


if __name__ == "__main__":
    main()
