"""Tests for the Windows/WSL platform switch (platform_config + the run
settings in paths_config). Pure functions; no WSL or Word needed."""
import json

import click
import pytest

from study_notes_runner import cli, paths_config, platform_config as pc


@pytest.mark.parametrize("win, wsl", [
    (r"G:\My Drive\x\y", "/mnt/g/My Drive/x/y"),
    ("G:/My Drive/x", "/mnt/g/My Drive/x"),
    ("C:\\", "/mnt/c"),
    (r"g:\a\b\\", "/mnt/g/a/b"),
])
def test_to_wsl_path(win, wsl):
    assert pc.to_wsl_path(win) == wsl


def test_to_wsl_path_passes_posix_through():
    assert pc.to_wsl_path("/home/anoop/x") == "/home/anoop/x"


def test_to_wsl_path_rejects_unc():
    with pytest.raises(ValueError):
        pc.to_wsl_path(r"\\server\share\x")


@pytest.mark.parametrize("wsl, win", [
    ("/mnt/g/My Drive/x/y", r"G:\My Drive\x\y"),
    ("/mnt/c", "C:\\"),
    ("/mnt/c/", "C:\\"),
])
def test_to_windows_path(wsl, win):
    assert pc.to_windows_path(wsl) == win


def test_to_windows_path_passes_windows_through():
    assert pc.to_windows_path(r"G:\x") == r"G:\x"


def test_to_windows_path_rejects_linux_only_path():
    with pytest.raises(ValueError):
        pc.to_windows_path("/home/anoop/x")


def test_round_trip():
    p = r"G:\My Drive\000-Education\AI-Chapter-Notes"
    assert pc.to_windows_path(pc.to_wsl_path(p)) == p


def test_to_native_path_follows_current_platform(monkeypatch):
    monkeypatch.setattr(pc, "current_platform", lambda: "windows")
    assert pc.to_native_path("/mnt/g/a") == r"G:\a"
    monkeypatch.setattr(pc, "current_platform", lambda: "wsl")
    assert pc.to_native_path(r"G:\a") == "/mnt/g/a"


def test_resolve_settings_defaults(monkeypatch):
    monkeypatch.setattr(pc, "default_platform", lambda: "windows")
    s = paths_config.resolve_settings({})
    assert s == {"PLATFORM": "windows", "WSL_USER": "",
                 "WSL_RUNNER": "study-notes-runner", "CLAUDE_MODEL": "claude-opus-5-5"}


def test_resolve_settings_saved_and_override(monkeypatch):
    saved = {"PLATFORM": "wsl", "WSL_USER": "anoop", "CLAUDE_MODEL": "m"}
    assert paths_config.resolve_settings(saved)["PLATFORM"] == "wsl"
    s = paths_config.resolve_settings(saved, platform_override="windows")
    assert s["PLATFORM"] == "windows" and s["WSL_USER"] == "anoop" and s["CLAUDE_MODEL"] == "m"


def test_resolve_settings_rejects_bad_platform():
    with pytest.raises(click.UsageError):
        paths_config.resolve_settings({"PLATFORM": "mac"})


def test_saved_paths_exported_in_native_form(tmp_path, monkeypatch):
    cfg = tmp_path / "paths.json"
    cfg.write_text(json.dumps({"TRANSCRIPT_SRC": "/mnt/g/T", "COLLECTED_SRC": r"G:\C",
                               "TARGET_ROOT": "/mnt/g/R", "CLAUDE_MODEL": "m1"}), encoding="utf-8")
    monkeypatch.setattr(paths_config, "CONFIG_FILE", cfg)
    monkeypatch.setattr(pc, "current_platform", lambda: "windows")
    monkeypatch.setattr(pc, "default_platform", lambda: "windows")
    for v in ("TRANSCRIPT_SRC", "COLLECTED_SRC", "TARGET_ROOT", "CLAUDE_MODEL"):
        monkeypatch.delenv(v, raising=False)
    s = paths_config.ensure_source_target_paths()
    import os
    assert os.environ["TRANSCRIPT_SRC"] == r"G:\T"
    assert os.environ["COLLECTED_SRC"] == r"G:\C"
    assert os.environ["TARGET_ROOT"] == r"G:\R"
    assert os.environ["CLAUDE_MODEL"] == "m1"
    assert s["PLATFORM"] == "windows"


def test_explicit_claude_model_env_wins(tmp_path, monkeypatch):
    cfg = tmp_path / "paths.json"
    cfg.write_text(json.dumps({"TRANSCRIPT_SRC": "/mnt/g/T", "COLLECTED_SRC": "/mnt/g/C",
                               "TARGET_ROOT": "/mnt/g/R", "CLAUDE_MODEL": "saved"}), encoding="utf-8")
    monkeypatch.setattr(paths_config, "CONFIG_FILE", cfg)
    monkeypatch.setattr(pc, "current_platform", lambda: "wsl")
    for v in ("TRANSCRIPT_SRC", "COLLECTED_SRC", "TARGET_ROOT"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("CLAUDE_MODEL", "explicit")
    paths_config.ensure_source_target_paths()
    import os
    assert os.environ["CLAUDE_MODEL"] == "explicit"
    assert os.environ["TARGET_ROOT"] == "/mnt/g/R"


def test_run_via_wsl_translates_paths_and_forwards_flags(monkeypatch):
    seen = {}

    def fake_run_in_wsl(args, env_vars, wsl_user, wsl_runner):
        seen.update(args=args, env=env_vars, user=wsl_user, runner=wsl_runner)
        return 7

    monkeypatch.setattr(pc, "run_in_wsl", fake_run_in_wsl)
    monkeypatch.setenv("TARGET_ROOT", r"G:\My Drive\R")
    monkeypatch.setenv("TRANSCRIPT_SRC", r"G:\T")
    monkeypatch.setenv("COLLECTED_SRC", r"G:\C")
    monkeypatch.setenv("CLAUDE_MODEL", "claude-opus-5-5")
    settings = {"PLATFORM": "wsl", "WSL_USER": "anoop",
                "WSL_RUNNER": "/home/anoop/.venv/bin/study-notes-runner", "CLAUDE_MODEL": "x"}
    rc = cli._run_via_wsl(settings, r"G:\My Drive\R\Ch1", "off", "llm-full",
                          False, True, False, False, False)
    assert rc == 7
    assert seen["args"][:2] == ["--platform", "wsl"]
    assert seen["args"][seen["args"].index("--target-dir") + 1] == "/mnt/g/My Drive/R/Ch1"
    assert "--dry-run" in seen["args"] and "--reconfigure" not in seen["args"]
    assert seen["env"]["TARGET_ROOT"] == "/mnt/g/My Drive/R"
    assert seen["env"]["CLAUDE_MODEL"] == "claude-opus-5-5"
    assert seen["user"] == "anoop"


def test_run_in_wsl_builds_command_and_wslenv(monkeypatch):
    captured = {}

    class R:
        returncode = 0

    def fake_run(cmd, env):
        captured.update(cmd=cmd, env=env)
        return R()

    monkeypatch.setattr(pc.shutil, "which", lambda n: "wsl.exe")
    monkeypatch.setattr(pc.subprocess, "run", fake_run)
    monkeypatch.delenv("WSLENV", raising=False)
    assert pc.run_in_wsl(["--target-dir", "/mnt/g/My Drive/x"], {"TARGET_ROOT": "/mnt/g/R"},
                         "anoop", "study-notes-runner") == 0
    assert captured["cmd"][:5] == ["wsl.exe", "-u", "anoop", "-e", "bash"]
    assert captured["cmd"][-1] == "study-notes-runner --target-dir '/mnt/g/My Drive/x'"
    assert captured["env"]["WSLENV"] == "TARGET_ROOT"
