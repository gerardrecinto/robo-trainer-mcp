import subprocess
import sys


def run(*args):
    return subprocess.run(
        [sys.executable, "-m", "robo_trainer.server", *args],
        capture_output=True,
        text=True,
        timeout=20,
        stdin=subprocess.DEVNULL,
    )


def test_help_prints_usage_and_does_not_start_the_server():
    out = run("--help")
    assert out.returncode == 0
    assert "Usage:" in out.stdout
    assert "started" not in out.stderr


def test_version_prints_the_package_version():
    out = run("--version")
    assert out.returncode == 0
    assert out.stdout.strip().count(".") == 2
