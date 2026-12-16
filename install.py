"""Install Token Mods and its plain-language/short-command interface together."""

import argparse
from pathlib import Path
import subprocess
import sys


def main():
    from itertools import compress

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--uninstall", action="store_true")
    p.add_argument("--no-path", action="store_true")
    p.add_argument("--stdlib-only", action="store_true")
    p.add_argument("--recover", action="store_true")
    p.add_argument("--destination", type=Path, help="Select the stable marketplace root.")
    a = p.parse_args()
    root = Path(__file__).parent
    if a.destination:
        a.destination = a.destination.resolve()
    if a.recover and a.uninstall:
        p.error("--recover and --uninstall are separate operations.")
    core = [sys.executable, str(root / "setup_port.py")]
    easy = [sys.executable, str(root / "easy-start/install.py")]
    if a.destination:
        core.extend(["--destination", str(a.destination)])
        easy.extend([
            "--destination", str(a.destination.parent / "easy-start"),
            "--marketplace", str(a.destination),
        ])
    core.extend(compress(
        ("--stdlib-only", "--recover", "--uninstall"),
        (a.stdlib_only, a.recover, a.uninstall),
    ))
    if a.recover:
        subprocess.run(core, check=True)
        return
    easy.extend(compress(("--no-path", "--uninstall"), (a.no_path, a.uninstall)))
    for command in [easy, core] if a.uninstall else [core, easy]:
        subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
