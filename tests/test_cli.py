from talk_tools import get_version
from talk_tools.cli import main


def test_get_version_returns_string():
    assert isinstance(get_version(), str)


def test_cli_version_flag_shows_version(capsys):
    exit_code = main(["--version"])
    assert exit_code == 0
    captured = capsys.readouterr()
    assert get_version() in captured.out
