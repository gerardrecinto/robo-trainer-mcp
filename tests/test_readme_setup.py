from pathlib import Path


def test_readme_uvx_quick_start_selects_supported_python():
    readme = (Path(__file__).parents[1] / "README.md").read_text()
    assert "uvx --python 3.12 --from git+https://github.com/gerardrecinto/robo-trainer-mcp" in readme
    assert '"args": ["--python", "3.12", "--from", "git+https://github.com/gerardrecinto/robo-trainer-mcp"' in readme
