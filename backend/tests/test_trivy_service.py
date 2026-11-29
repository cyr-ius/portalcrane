"""Tests of the Trivy invocation in app.services.trivy_service."""

import asyncio
from pathlib import Path
from typing import Any

import pytest

from app.services import trivy_service


@pytest.fixture
def trivy_commands(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    """Record the Trivy commands instead of running them."""
    commands: list[tuple[str, ...]] = []

    class FakeProcess:
        returncode = 0

        async def communicate(self) -> tuple[bytes, bytes]:
            return b"{}", b""

    async def fake_exec(*cmd: str, **_: Any) -> FakeProcess:
        commands.append(cmd)
        return FakeProcess()

    monkeypatch.setattr(trivy_service.asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr(trivy_service, "resolve_trivy_server_url", lambda: "http://trivy")
    return commands


@pytest.fixture
def oci_dir(tmp_path: Path) -> Path:
    """Return a directory that looks like an OCI layout."""
    (tmp_path / "index.json").write_text("{}")
    return tmp_path


@pytest.mark.parametrize("reference", ["{dir}", "oci:{dir}:latest"])
def test_request_reference_is_never_read_as_a_local_directory(
    trivy_commands: list[tuple[str, ...]], oci_dir: Path, reference: str
) -> None:
    """A user-supplied reference naming a server directory stays an image reference."""
    image = reference.format(dir=oci_dir)

    asyncio.run(trivy_service.trivy_raw_scan(image))

    assert "--input" not in trivy_commands[0]
    assert trivy_commands[0][-1] == image


def test_internal_caller_scans_its_oci_layout(
    trivy_commands: list[tuple[str, ...]], oci_dir: Path
) -> None:
    """Staging jobs and transfers scan the directory they created."""
    asyncio.run(trivy_service.trivy_raw_scan(str(oci_dir), local_layout=True))

    assert trivy_commands[0][-2:] == ("--input", str(oci_dir))


def test_option_like_reference_is_refused(trivy_commands: list[tuple[str, ...]]) -> None:
    """A reference starting with '-' would be parsed by Trivy as an option."""
    with pytest.raises(ValueError):
        asyncio.run(trivy_service.trivy_raw_scan("--config=/etc/passwd:1"))

    assert trivy_commands == []
