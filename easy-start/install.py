"""Install the easy interface beside Token Mods; preserve existing plugin files and trust."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace

SOURCE=Path(__file__).resolve().parent


def user_path(value=None):
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,'Environment') as key:
        try: current,kind=winreg.QueryValueEx(key,'Path')
        except FileNotFoundError: current,kind='',winreg.REG_EXPAND_SZ
        if value is not None: winreg.SetValueEx(key,'Path',0,kind,value)
    return current


def path_parts(value):
    return [os.path.normcase(os.path.normpath(os.path.expandvars(p))) for p in value.split(';') if p]


def parse_args(argv):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--uninstall',action='store_true')
    p.add_argument('--destination',type=Path)
    p.add_argument('--marketplace',type=Path,help='Use this registered marketplace root for the launcher.')
    p.add_argument('--skills-home',type=Path)
    p.add_argument('--no-path',action='store_true',help='Install the launcher without adding its folder to user PATH.')
    a=p.parse_args(argv)
    return a


def marketplace_core(marketplace,manifest):
    data=json.loads(manifest.read_text(encoding='utf-8'))
    item=next(x for x in data['plugins'] if x['name']=='token-mods')
    source=item['source']; relative=source['path'] if isinstance(source,dict) else source
    core=(marketplace/relative).resolve()
    if not core.is_relative_to(marketplace.resolve()): raise SystemExit('Plugin source escapes this marketplace.')
    return core


def check_layout(dest,core):
    if os.name=='nt' and dest.name!='easy-start': raise SystemExit('Choose an installation directory named easy-start so the portable launcher can find it.')
    if dest==core or core in dest.parents: raise SystemExit('The easy interface must stay outside the existing hook plugin.')


def install_paths(a):
    base=Path(os.environ.get('LOCALAPPDATA',Path.home()/'.local/share'))/'CodexTokenMods'
    dest=(a.destination or base/'easy-start').resolve()
    skills=(a.skills_home or Path(os.environ.get('CODEX_HOME',Path.home()/'.codex'))/'skills').resolve()
    skill=skills/'token-tools'; bin_dir=dest.parent/'bin'; launcher=bin_dir/('tokenmods.cmd' if os.name=='nt' else 'tokenmods')
    marketplace=(a.marketplace or dest.parent/'marketplace').resolve()
    core=marketplace/'plugins/token-mods'
    manifest=marketplace/'.agents/plugins/marketplace.json'
    if manifest.exists(): core=marketplace_core(marketplace,manifest)

    check_layout(dest,core)
    return SimpleNamespace(a=a,dest=dest,skill=skill,bin_dir=bin_dir,launcher=launcher,marketplace=marketplace,core=core,state=dest/'installation.json')


def installation_record(c):
    saved=json.loads(c.state.read_text(encoding='utf-8')) if c.state.exists() else None
    if saved and saved.get('owner')!='token-mods-easy-start': raise SystemExit('This destination belongs to something else.')
    if saved and set(saved['files'])!={str(c.dest/'tokenmods.py'),str(c.skill/'SKILL.md'),str(c.launcher)}: raise SystemExit('The installation record does not match these owned destinations.')
    return saved


def remove_path(c,saved):
    if saved.get('path_added') and os.name=='nt' and not c.a.no_path:
        current=user_path(); normalized=os.path.normcase(os.path.normpath(str(c.bin_dir)))
        user_path(';'.join(part for part in current.split(';') if not part or os.path.normcase(os.path.normpath(os.path.expandvars(part)))!=normalized))


def uninstall(c,saved):
    if not saved: raise SystemExit('No owned easy-interface installation found here.')
    remove_owned_files(saved)
    remove_path(c,saved)
    c.state.unlink()
    for folder in (c.skill,c.bin_dir,c.dest):
        try: folder.rmdir()
        except OSError: pass
    print('Removed the easy interface. Token Mods, hooks and recorded chats remain installed.')

def check_destinations(c,saved):
    if not (c.core/'tools_api.py').is_file() and not c.a.destination: raise SystemExit('Install the main Codex Token Mods package first.')
    if not saved:
        for target,label in ((c.dest/'tokenmods.py','interface file'),(c.skill,'token-tools skill'),(c.launcher,'tokenmods launcher')):
            if target.exists(): raise SystemExit('An existing '+label+' is present; refusing to replace it.')



def remove_owned_files(saved):
    for file,digest in saved['files'].items():
        target=Path(file)
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest()==digest: target.unlink()


def preserve_edit(c,target,saved):
    if target.exists() and saved and hashlib.sha256(target.read_bytes()).hexdigest()!=saved['files'].get(str(target)):
        backup=c.dest/(target.name+'.before-'+hashlib.sha256(target.read_bytes()).hexdigest()[:10]); shutil.copy2(target,backup)


def copy_interface(c,saved):
    c.dest.mkdir(parents=True,exist_ok=True); c.skill.mkdir(parents=True,exist_ok=True); c.bin_dir.mkdir(parents=True,exist_ok=True)
    files={}
    for source,target in ((SOURCE/'tokenmods.py',c.dest/'tokenmods.py'),(SOURCE/'skill/SKILL.md',c.skill/'SKILL.md')):
        preserve_edit(c,target,saved)
        shutil.copy2(source,target); files[str(target)]=hashlib.sha256(target.read_bytes()).hexdigest()
    preserve_edit(c,c.launcher,saved)
    return files


def write_launcher(c):
    interpreter=sys.executable
    runtime_config=c.core/'.mcp.json'
    if runtime_config.exists():
        interpreter=json.loads(runtime_config.read_text(encoding='utf-8'))['mcpServers']['token_mods']['command']
    if os.name=='nt':
        command='@echo off\r\nrem token-mods-easy-start\r\nsetlocal\r\nset "PYTHONUTF8=1"\r\n'
        command+='set "TOKEN_MODS_MARKETPLACE_DIR='+str(c.marketplace)+'"\r\n'
        command+='"'+interpreter+'" "%~dp0..\\easy-start\\tokenmods.py" %*\r\n'
        c.launcher.write_text(command,encoding='utf-8',newline='')
    else:
        import shlex
        command='#!/bin/sh\nexport TOKEN_MODS_MARKETPLACE_DIR='+shlex.quote(str(c.marketplace))+'\nexec '+shlex.quote(interpreter)+' '+shlex.quote(str(c.dest/'tokenmods.py'))+' "$@"\n'
        c.launcher.write_text(command,encoding='utf-8'); c.launcher.chmod(0o755)


def add_path(c,saved):
    added=bool(saved and saved.get('path_added'))
    if os.name=='nt' and not c.a.no_path:
        current=user_path()
        if os.path.normcase(os.path.normpath(str(c.bin_dir))) not in path_parts(current):
            user_path(current+(';' if current and not current.endswith(';') else '')+str(c.bin_dir)); added=True
            try:
                import ctypes
                result=ctypes.c_size_t()
                ctypes.windll.user32.SendMessageTimeoutW(0xffff,0x1a,0,'Environment',2,1000,ctypes.byref(result))
            except (AttributeError,OSError): pass
    return added


def main(argv=None):
    c=install_paths(parse_args(argv)); saved=installation_record(c)
    if c.a.uninstall: uninstall(c,saved); return
    check_destinations(c,saved)
    files=copy_interface(c,saved); write_launcher(c)
    files[str(c.launcher)]=hashlib.sha256(c.launcher.read_bytes()).hexdigest()
    added=add_path(c,saved)
    c.state.write_text(json.dumps(dict(owner='token-mods-easy-start',files=files,path_added=added),indent=2),encoding='utf-8')
    print('Installed. Open a fresh Codex chat and ask normally: "Token Mods, give me a handoff."')
    print('In a new terminal: tokenmods | tokenmods handoff | tokenmods full | tokenmods pause | tokenmods resume')
    print('Existing hook commands and approval/sandbox settings were not changed.')


if __name__=='__main__': main()
