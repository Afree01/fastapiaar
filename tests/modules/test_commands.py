from typer.testing import CliRunner

from app.core.cli import create_cli
from app.modules.user import commands as user_commands

from .helpers import login

runner = CliRunner()


def test_user_create_admin(client, session_factory, monkeypatch):
    monkeypatch.setattr(user_commands, "SessionLocal", session_factory)

    result = runner.invoke(
        create_cli(),
        ["user:create", "--admin"],
        input="Admin\nadmin@example.com\nrahasia123\nrahasia123\n",
    )

    assert result.exit_code == 0, result.output
    assert "role: admin" in result.output
    me = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {login(client, 'admin@example.com')['access_token']}"},
    )
    assert me.json()["role"] == "admin"


def test_user_create_shows_translated_validation_errors(session_factory, monkeypatch):
    monkeypatch.setattr(user_commands, "SessionLocal", session_factory)

    result = runner.invoke(
        create_cli(),
        ["user:create", "--name", "A", "--email", "salah", "--password", "pendek"],
    )

    assert result.exit_code == 1
    assert "email: Alamat email tidak valid" in result.output
    assert "password: Minimal 8 karakter" in result.output


def test_key_generate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("APP_NAME=Test\nSECRET_KEY=\n")
    cli = create_cli()

    assert runner.invoke(cli, ["key:generate"]).exit_code == 0
    first = (tmp_path / ".env").read_text()
    assert "APP_NAME=Test" in first
    key_line = next(line for line in first.splitlines() if line.startswith("SECRET_KEY="))
    assert len(key_line) > 60

    refused = runner.invoke(cli, ["key:generate"])
    assert refused.exit_code == 1
    assert (tmp_path / ".env").read_text() == first

    assert runner.invoke(cli, ["key:generate", "--force"]).exit_code == 0
    assert (tmp_path / ".env").read_text() != first
