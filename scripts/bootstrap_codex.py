"""Install a checksum-verified native Codex CLI into an isolated verification directory."""

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import urllib.request

VERSION = "0.177.4"
PACKAGES = {
    "nt": ("x86_64-pc-windows-msvc", "16e5d6075f1df947e1df994eef322f18b5fadba095ea61ad60b70d4553c8526a"),
    "posix": ("x86_64-unknown-linux-musl", "5723c51c71532ed4b14f842a1378b1662ec893164613f639aa61a6bdb13248e9"),
}


def bootstrap(destination):
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    target, expected = PACKAGES[os.name]
    name = f"codex-package-{target}.tar.gz"
    url = f"https://github.com/openai/codex/releases/download/rust-v{VERSION}/{name}"
    archive = destination / name
    urllib.request.urlretrieve(url, archive)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != expected:
        raise ValueError("Codex verification-runtime checksum mismatch.")
    with tarfile.open(archive) as package:
        package.extractall(destination, filter="data")
    command = destination / "bin" / {"nt": "codex.exe", "posix": "codex"}[os.name]
    result = subprocess.run(
        [str(command), "--version"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.stdout.strip() != "codex-cli " + VERSION:
        raise ValueError("Unexpected Codex verification-runtime version.")
    print(str(command))
    return command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    bootstrap(parser.parse_args().destination)


if __name__ == "__main__":
    main()
