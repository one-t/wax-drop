from importlib.metadata import version

from click.testing import CliRunner

from auto_dj import __version__, cli


def test_version_option_prints_package_version(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_DJ_HOME", str(tmp_path / "home"))
    result = CliRunner().invoke(cli.main, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == f"auto-dj, version {__version__}"


def test_package_metadata_uses_the_same_version():
    assert version("auto-dj") == __version__
