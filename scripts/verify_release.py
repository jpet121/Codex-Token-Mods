"""Download a release, install it in an isolated home, and exercise native Codex integration."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import urllib.request
import zipfile

REPOSITORY = "jpet121/Codex-Token-Mods"
SUITES = (
    "test_suite.py", "test_completion.py", "plugins/token-mods/test_flow.py",
    "easy-start/test_easy.py", "test_rebuild.py", "test_cleanup.py", "test_installation.py",
)


def download_source(args, folder):
    platform = {"nt": "Windows.zip", "posix": "Linux.tar.gz"}[os.name]
    asset = f"Codex-Token-Mods-{args.tag[1:]}-{platform}"
    downloads = folder / "downloads"
    downloads.mkdir()
    if args.draft:
        subprocess.run([
            "gh", "release", "download", args.tag, "--repo", REPOSITORY,
            "--pattern", asset, "--pattern", "SHA256SUMS-release.txt",
            "--dir", str(downloads),
        ], check=True)
    else:
        base = f"https://github.com/{REPOSITORY}/releases/download/{args.tag}/"
        for name in (asset, "SHA256SUMS-release.txt"):
            urllib.request.urlretrieve(base + name, downloads / name)
    values = {}
    for row in (downloads / "SHA256SUMS-release.txt").read_text().splitlines():
        digest, name = row.split("  ", 1)
        values[name] = digest
    archive = downloads / asset
    actual = hashlib.sha256(archive.read_bytes()).hexdigest()
    if actual != values[asset]:
        raise ValueError("Downloaded installer checksum mismatch.")
    if os.name == "nt":
        with zipfile.ZipFile(archive) as package:
            package.extractall(folder / "source")
    else:
        with tarfile.open(archive) as package:
            package.extractall(folder / "source", filter="data")
    source = folder / "source" / ("Codex-Token-Mods-" + args.tag[1:])
    return source, dict(name=asset, sha256=actual, public_download=not args.draft)


def installation_context(folder, codex):
    home = folder / "home"
    local = folder / "local-app-data"
    codex_home = folder / "codex-home"
    for path in (home, local, codex_home):
        path.mkdir()
    environment = dict(os.environ)
    for name in ("GH_TOKEN", "GITHUB_TOKEN", "TOKEN_MODS_PLUGIN_DIR", "TOKEN_MODS_MARKETPLACE_DIR", "TOKEN_MODS_WORKER"):
        environment.pop(name, None)
    environment.update(
        HOME=str(home), USERPROFILE=str(home), LOCALAPPDATA=str(local),
        CODEX_HOME=str(codex_home), TOKEN_MODS_DIR=str(folder / "records"),
        TOKEN_MODS_CODEX=str(codex), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
        PATH=str(codex.parent) + os.pathsep + environment.get("PATH", ""),
    )
    base = {
        "nt": local / "CodexTokenMods",
        "posix": home / ".local/share/codex-token-mods",
    }[os.name]
    launcher = {
        "nt": base / "bin/tokenmods.cmd",
        "posix": home / ".local/bin/tokenmods",
    }[os.name]
    return SimpleNamespace(
        folder=folder, env=environment, codex=codex,
        marketplace=base / "marketplace", launcher=launcher,
        skill=codex_home / "skills/token-tools/SKILL.md",
    )


def run_suites(source, context):
    checkout = context.folder / "test-source"
    shutil.copytree(source, checkout, ignore=shutil.ignore_patterns(".git", "__pycache__", ".ruff_cache", "release-dist"))
    reports = []
    for script in (*SUITES, "test_efficiency.py"):
        result = subprocess.run(
            [sys.executable, "-B", script], cwd=checkout, env=context.env,
            capture_output=True, text=True, encoding="utf-8", timeout=900,
        )
        transcript = result.stdout + result.stderr
        name = Path(script).stem + ".log"
        (context.folder / name).write_text(transcript, encoding="utf-8")
        if result.returncode:
            raise RuntimeError(script + " failed:\n" + transcript)
        if "skipped=" in transcript:
            raise RuntimeError(script + " skipped required fixture coverage.")
        matched = re.search(r"Ran (\d+) tests?", transcript)
        if matched is None:
            raise ValueError("Missing actual test count for " + script)
        reports.append(dict(script=script, tests=int(matched[1]), passed=True))
    replay = subprocess.run(
        [sys.executable, "-B", "examples/replay_read.py"], cwd=checkout, env=context.env,
        capture_output=True, text=True, encoding="utf-8", timeout=90,
    )
    (context.folder / "replay.log").write_text(replay.stdout + replay.stderr, encoding="utf-8")
    if replay.returncode:
        raise RuntimeError("Source-recovery replay failed: " + replay.stderr)
    if sum(report["tests"] for report in reports if report["script"] in SUITES) != 70:
        raise ValueError("Expected all 70 preserved tests.")
    if reports[-1]["tests"] != 5:
        raise ValueError("Expected all five compact response tests.")
    return reports


def install_source(source, context):
    commands = {
        "nt": subprocess.list2cmdline([str(source / "Install-Windows.cmd"), "--no-path"]),
        "posix": ["bash", str(source / "install-linux.sh"), "--no-path"],
    }
    result = subprocess.run(
        commands[os.name], shell=os.name == "nt", cwd=source, env=context.env,
        capture_output=True, text=True, encoding="utf-8", timeout=420,
    )
    transcript = result.stdout + result.stderr
    (context.folder / "install.log").write_text(transcript, encoding="utf-8")
    if result.returncode:
        raise RuntimeError("Fresh installer failed:\n" + transcript)
    assert context.launcher.is_file(), "Default native launcher is missing."
    assert context.skill.is_file(), "Control skill is missing."
    selected = json.loads((context.marketplace / ".agents/plugins/marketplace.json").read_text())
    core = (context.marketplace / selected["plugins"][0]["source"]["path"]).resolve()
    configuration = json.loads((core / ".mcp.json").read_text())
    interpreter = Path(configuration["mcpServers"]["token_mods"]["command"])
    assert interpreter.is_file(), "Private runtime is missing."
    status = subprocess.run(
        [str(context.launcher), "--json", "--everywhere"], env=context.env,
        capture_output=True, text=True, encoding="utf-8", timeout=90, check=True,
    )
    value = json.loads(status.stdout)
    assert len(value["enabled"]) == 9
    assert value["automatic_notes"] is False and value["warming"] == "off"
    return core, interpreter, value


def verify_codex(core, context):
    sys.path.insert(0, str(core))
    from companion import Client

    client = Client(interactive=False)
    try:
        skills = client.request("skills/list", dict(cwds=[str(context.folder)], forceReload=True))
        found = []
        for group in skills["data"]:
            assert not group["errors"], group["errors"]
            plugins = filter(lambda skill: skill.get("pluginId") == "token-mods@local-token-tools", group["skills"])
            found.extend(plugins)
        assert len(found) == 1 and found[0]["enabled"]
        expected = (core / "skills/SKILL.md").read_bytes()
        assert Path(found[0]["path"]).read_bytes() == expected
        detail = client.request("plugin/read", dict(
            pluginName="token-mods",
            marketplacePath=str(context.marketplace / ".agents/plugins/marketplace.json"),
        ))
        result = dict(
            discovered=True,
            name=found[0]["name"],
            skill_bytes_match=True,
            plugin_detail_available=bool(detail),
        )
    finally:
        client.close()
    return result


def verify_tools(core, interpreter, context):
    messages = [
        dict(jsonrpc="2.0", id=1, method="initialize", params={}),
        dict(jsonrpc="2.0", id=2, method="tools/list"),
        dict(jsonrpc="2.0", id=3, method="tools/call", params=dict(name="mods_status", arguments={})),
    ]
    process = subprocess.run(
        [str(interpreter), "-B", str(core / "server.py")], env=context.env,
        input="\n".join(map(json.dumps, messages)) + "\n",
        capture_output=True, text=True, encoding="utf-8", timeout=90, check=True,
    )
    responses = list(map(json.loads, process.stdout.splitlines()))
    assert len(responses) == 3 and len(responses[1]["result"]["tools"]) == 12
    assert not responses[2]["result"].get("isError")
    hook = subprocess.run(
        [str(interpreter), "-B", str(core / "mods.py"), "hook"], env=context.env,
        input=json.dumps(dict(hook_event_name="SessionStart", session_id="release-check", cwd=str(context.folder))),
        capture_output=True, text=True, encoding="utf-8", timeout=30, check=True,
    )
    output = json.loads(hook.stdout)["hookSpecificOutput"]["additionalContext"]
    assert str(core / "skills/SKILL.md") in output
    probe = subprocess.run(
        [str(interpreter), "-B", "-c", "from PIL import Image; from pypdf import PdfWriter; assert Image.new('RGB',(2,2)).size==(2,2); assert PdfWriter() is not None"],
        env=context.env, capture_output=True, text=True, encoding="utf-8", timeout=30, check=True,
    )
    return dict(mcp_tools=12, hook_passed=True, private_image_pdf_runtime=True, probe_returncode=probe.returncode)


def verify_uninstall(source, core, context):
    arguments = ["--uninstall", "--no-path"]
    commands = {
        "nt": subprocess.list2cmdline([str(source / "Install-Windows.cmd"), *arguments]),
        "posix": ["bash", str(source / "install-linux.sh"), *arguments],
    }
    result = subprocess.run(
        commands[os.name], shell=os.name == "nt", env=context.env,
        capture_output=True, text=True, encoding="utf-8", timeout=180,
    )
    (context.folder / "uninstall.log").write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        raise RuntimeError("Owned removal failed: " + result.stderr)
    assert not context.launcher.exists()
    assert not context.skill.exists()
    assert core.exists(), "Owned removal deleted retained source versions."
    inventory = subprocess.run(
        [str(context.codex), "plugin", "marketplace", "list", "--json"], env=context.env,
        capture_output=True, text=True, encoding="utf-8", timeout=90, check=True,
    )
    rows = json.loads(inventory.stdout)["marketplaces"]
    assert all(row["name"] != "local-token-tools" for row in rows)
    return dict(
        launcher_removed=True,
        control_skill_removed=True,
        retained_source_preserved=True,
        marketplace_unregistered=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", default="v1.2.0")
    parser.add_argument("--draft", action="store_true")
    parser.add_argument("--suites", action="store_true")
    parser.add_argument("--codex", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"v\d+\.\d+\.\d+", args.tag):
        parser.error("Use a stable version tag, such as v1.2.0.")
    args.work.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="Token Mods release café ", dir=args.work)).resolve()
    source, asset = download_source(args, folder)
    context = installation_context(folder, args.codex.resolve())
    for row in (source / "SHA256SUMS.txt").read_text().splitlines():
        expected, name = row.split("  ", 1)
        assert hashlib.sha256((source / name).read_bytes()).hexdigest() == expected, name
    with patch.dict(os.environ, context.env, clear=True):
        suites = run_suites(source, context) if args.suites else []
        core, interpreter, status = install_source(source, context)
        native = verify_codex(core, context)
        tools = verify_tools(core, interpreter, context)
        removal = verify_uninstall(source, core, context)
    report = dict(
        passed=True, platform=sys.platform, tag=args.tag, asset=asset, suites=suites,
        default_installation=True, codex=native, tools=tools, removal=removal,
        enabled_modules=len(status["enabled"]), paid_model_turns=0,
    )
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
