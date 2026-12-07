from penguin.config import Settings


def test_defaults_start_with_nothing_configured(tmp_path, monkeypatch):
    monkeypatch.delenv("PENGUIN_API_TOKEN", raising=False)
    monkeypatch.setenv("PENGUIN_HOME", str(tmp_path))
    settings = Settings()
    settings.ensure_directories()
    assert settings.home == tmp_path
    assert settings.docs_path.is_dir()
    assert settings.host == "127.0.0.1"
    assert 0 < settings.port < 65536


def test_public_view_never_exposes_the_token(tmp_path, monkeypatch):
    monkeypatch.setenv("PENGUIN_HOME", str(tmp_path))
    monkeypatch.setenv("PENGUIN_API_TOKEN", "secret-token-value")
    settings = Settings()
    settings.ensure_directories()
    token = settings.api_token()
    view = settings.public_view()
    assert token == "secret-token-value"
    assert "secret-token-value" not in str(view)
    assert "token" not in " ".join(view.keys())


def test_a_generated_token_is_reused_and_kept_private(tmp_path, monkeypatch):
    monkeypatch.setenv("PENGUIN_HOME", str(tmp_path))
    monkeypatch.delenv("PENGUIN_API_TOKEN", raising=False)
    settings = Settings()
    settings.ensure_directories()
    first = settings.api_token()
    second = settings.api_token()
    assert first == second
    assert len(first) >= 32
    mode = settings.token_path.stat().st_mode & 0o777
    assert mode == 0o600
