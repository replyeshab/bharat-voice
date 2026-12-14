import subprocess
from pathlib import Path

from app.api.ai import _provider_http_error
from app.services.sarvam import SarvamNotConfigured, SarvamProviderError


def test_missing_sarvam_key_returns_actionable_summary_configuration_error():
    error = _provider_http_error(SarvamNotConfigured("missing key"))

    assert error.status_code == 503
    assert "SARVAM_API_KEY" in error.detail


def test_sarvam_provider_failure_preserves_sanitized_diagnostic():
    detail = "Sarvam rate limit or account quota was reached. Wait and try again or check your plan."
    error = _provider_http_error(SarvamProviderError(detail))

    assert error.status_code == 502
    assert error.detail == detail


def test_render_entrypoint_is_valid_posix_shell():
    entrypoint = Path(__file__).resolve().parents[1] / "entrypoint.sh"

    result = subprocess.run(
        ["sh", "-n", str(entrypoint)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr


def test_render_entrypoint_starts_arq_by_default_but_allows_separate_worker():
    entrypoint = (Path(__file__).resolve().parents[1] / "entrypoint.sh").read_text()

    assert '${RUN_ARQ_WORKER:-true}' in entrypoint
    assert 'arq app.worker.WorkerSettings' in entrypoint
    assert 'RUN_ARQ_WORKER=false' in entrypoint
