"""Install Token Mods and its plain-language/short-command interface together."""
import argparse
from pathlib import Path
import subprocess
import sys

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--uninstall',action='store_true')
    p.add_argument('--no-path',action='store_true')
    p.add_argument('--stdlib-only',action='store_true')
    p.add_argument('--recover',action='store_true')
    p.add_argument('--destination',type=Path,help='Select the stable marketplace root.')
    a=p.parse_args(); root=Path(__file__).parent
    if a.destination: a.destination=a.destination.resolve()
    if a.recover and a.uninstall: p.error('--recover and --uninstall are separate operations.')
    core=core_command(a,root)
    if a.recover:
        subprocess.run(core,check=True); return
    easy=easy_command(a,root)
    for command in ([easy,core] if a.uninstall else [core,easy]): subprocess.run(command,check=True)


def core_command(a,root):
    core=[sys.executable,str(root/'setup_port.py')]
    if a.destination: core+=['--destination',str(a.destination)]
    if a.stdlib_only: core+=['--stdlib-only']
    if a.recover: core+=['--recover']
    if a.uninstall: core+=['--uninstall']
    return core


def easy_command(a,root):
    easy=[sys.executable,str(root/'easy-start/install.py')]
    if a.destination: easy+=['--destination',str(a.destination.parent/'easy-start'),'--marketplace',str(a.destination)]
    if a.no_path: easy+=['--no-path']
    if a.uninstall: easy+=['--uninstall']
    return easy


if __name__=='__main__': main()
