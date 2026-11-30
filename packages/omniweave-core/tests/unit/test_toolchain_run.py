"""`toolchain.run()`'s refusals before a child starts: the node ladder and the bundle. D810.

Every case here is decided before a process is spawned, so the tier is T1. What a child says over
`omniweave-target/1` is `tests/conform/test_toolchain_process.py`'s, which spawns node.

D1041 adds the reap half, which belongs here for the same reason: `_kill_group` is given a stand-in
for the child rather than a child, so the one thing it is asked about -- what it does when the
kernel refuses the signal -- is decided without spawning anything. The case it was written for was
found by a conform test on macOS, where it could only be found by accident.
"""

from __future__ import annotations

import hashlib
import io
import os
import signal
import sys
import tarfile
from pathlib import Path
from typing import Any, cast

import pytest
from omniweave_core import toolchain
from omniweave_core.clock import SystemClock
from omniweave_core.errors import CapabilityMissing, TargetError
from omniweave_core.toolchain import (
    ENV_ALLOWLIST,
    GRACE_NS,
    ToolchainContext,
    ToolchainSpec,
    install_dir,
    parse_manifest,
    resolve_node,
    run,
)

PLATFORM = "win-x64"


def _tarball(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as bundle:
        for name, body in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(body)
            bundle.addfile(info, io.BytesIO(body))
    return buffer.getvalue()


def _spec(data: bytes, node_range: str = ">=18") -> ToolchainSpec:
    manifest = parse_manifest(
        "schema = 1\n\n[[toolchain]]\n"
        'name = "deck"\nversion = "0.4.2"\nentry = "dist/render.mjs"\n'
        f'node_range = "{node_range}"\n'
        f'bundle_sha256 = "sha256:{hashlib.sha256(data).hexdigest()}"\n'
        'bundle_url = "https://example.invalid/deck.tar.gz"\n\n'
        "[[node]]\n"
        'version = "20.18.1"\nplatform = "win-x64"\n'
        f'sha256 = "sha256:{"1" * 64}"\nurl = "https://example.invalid/node.zip"\n\n'
        "[[node]]\n"
        'version = "16.20.2"\nplatform = "win-x64"\n'
        f'sha256 = "sha256:{"2" * 64}"\nurl = "https://example.invalid/node16.zip"\n',
        source="toolchains.toml",
    )
    spec = manifest.toolchain("deck")
    assert spec is not None
    return spec


def _ctx(tmp_path: Path, **env: str) -> ToolchainContext:
    manifest_nodes = parse_manifest(
        "schema = 1\n\n[[node]]\n"
        'version = "22.1.0"\nplatform = "linux-x64"\n'
        f'sha256 = "sha256:{"3" * 64}"\nurl = "https://example.invalid/node22.tar.xz"\n\n'
        "[[node]]\n"
        'version = "16.20.2"\nplatform = "win-x64"\n'
        f'sha256 = "sha256:{"2" * 64}"\nurl = "https://example.invalid/node16.zip"\n\n'
        "[[node]]\n"
        'version = "20.18.1"\nplatform = "win-x64"\n'
        f'sha256 = "sha256:{"1" * 64}"\nurl = "https://example.invalid/node.zip"\n',
        source="toolchains.toml",
    ).nodes
    return ToolchainContext(
        home=tmp_path / "home",
        env={"PATH": str(tmp_path / "empty"), **env},
        nodes=manifest_nodes,
        platform=PLATFORM,
        scratch=tmp_path / "scratch",
        clock=SystemClock(),
    )


def _installed(ctx: ToolchainContext, spec: ToolchainSpec, data: bytes) -> Path:
    where = install_dir(spec, ctx.home)
    where.mkdir(parents=True)
    (where / "bundle.tar.gz").write_bytes(data)
    return where


def _runtime(ctx: ToolchainContext, version: str, platform: str = PLATFORM) -> Path:
    node = ctx.home / "node" / f"{version}-{platform}" / "bin" / "node.exe"
    node.parent.mkdir(parents=True)
    node.write_bytes(b"not a real node")
    return node


BUNDLE = _tarball({"dist/render.mjs": b"// the app\n", "package.json": b"{}"})


def test_the_digest_is_in_the_install_path(tmp_path: Path) -> None:
    spec = _spec(BUNDLE)
    digest = spec.bundle_sha256.removeprefix("sha256:")
    assert install_dir(spec, tmp_path) == tmp_path / "toolchains" / f"deck@0.4.2-{digest}"


# ---------------------------------------------------------------------------------------------
# Ruling 2: the node ladder
# ---------------------------------------------------------------------------------------------


def test_omniweave_node_is_taken_as_named(tmp_path: Path) -> None:
    named = tmp_path / "custom" / "node.exe"
    named.parent.mkdir()
    named.write_bytes(b"")
    ctx = _ctx(tmp_path, OMNIWEAVE_NODE=str(named))
    _runtime(ctx, "20.18.1")
    assert resolve_node(_spec(BUNDLE), ctx) == named, "before any installed runtime"


def test_omniweave_node_naming_nothing_is_refused_by_name(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path, OMNIWEAVE_NODE=str(tmp_path / "gone.exe"))
    with pytest.raises(CapabilityMissing, match=r"gone.exe, which is not a file") as caught:
        resolve_node(_spec(BUNDLE), ctx)
    assert caught.value.code() == "OW_TARGET_TOOLCHAIN_MISSING"


def test_an_installed_runtime_the_range_accepts_is_the_second_rung(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    _runtime(ctx, "16.20.2")
    _runtime(ctx, "22.1.0", platform="linux-x64")
    wanted = _runtime(ctx, "20.18.1")
    assert resolve_node(_spec(BUNDLE), ctx) == wanted, "16 is out of range, 22 another platform"


def test_no_rung_is_capability_missing_naming_the_install(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    _runtime(ctx, "16.20.2")
    with pytest.raises(CapabilityMissing, match="no node satisfies deck's node_range") as caught:
        resolve_node(_spec(BUNDLE), ctx)
    assert (caught.value.code(), caught.value.fix, caught.value.missing) == (
        "OW_TARGET_TOOLCHAIN_MISSING",
        "ow targets install deck",
        ("node",),
    )
    assert caught.value.EXIT == 64


# ---------------------------------------------------------------------------------------------
# Ruling 3: the bundle, verified on every invocation
# ---------------------------------------------------------------------------------------------


def _ready(tmp_path: Path) -> ToolchainContext:
    """A context whose node rung resolves to a file that is not a program: the refusals below
    all come before any spawn, or the spawn would fail as `OW_TARGET_TOOLCHAIN_FAILED`."""
    ctx = _ctx(tmp_path)
    _runtime(ctx, "20.18.1")
    return ctx


def test_a_bundle_not_installed_is_capability_missing(tmp_path: Path) -> None:
    with pytest.raises(CapabilityMissing, match=r"deck@0\.4\.2 is not installed") as caught:
        run(_spec(BUNDLE), tmp_path, timeout_s=5, ctx=_ready(tmp_path))
    assert caught.value.missing == ("toolchain:deck",)


def test_a_bundle_that_fails_its_digest_is_never_run(tmp_path: Path) -> None:
    ctx = _ready(tmp_path)
    spec = _spec(BUNDLE)
    _installed(ctx, spec, BUNDLE + b"tampered")
    with pytest.raises(TargetError, match="fails its digest") as caught:
        run(spec, tmp_path, timeout_s=5, ctx=ctx)
    assert caught.value.code() == "OW_TARGET_TOOLCHAIN_DIGEST"
    assert "nothing is fetched" in str(caught.value)
    assert not (ctx.scratch / "deck@0.4.2").exists(), "no entry written from unverified bytes"


def test_a_bundle_without_its_entry_is_refused(tmp_path: Path) -> None:
    ctx = _ready(tmp_path)
    other = _tarball({"dist/other.mjs": b""})
    spec = _spec(other)
    _installed(ctx, spec, other)
    with pytest.raises(TargetError, match=r"holds no file dist/render\.mjs") as caught:
        run(spec, tmp_path, timeout_s=5, ctx=ctx)
    assert caught.value.code() == "OW_TARGET_TOOLCHAIN_FAILED"


def test_the_verified_entry_is_written_out_and_a_non_program_will_not_start(
    tmp_path: Path,
) -> None:
    ctx = _ready(tmp_path)
    spec = _spec(BUNDLE)
    _installed(ctx, spec, BUNDLE)
    with pytest.raises(TargetError, match="would not start") as caught:
        run(spec, tmp_path, timeout_s=5, ctx=ctx)
    assert caught.value.code() == "OW_TARGET_TOOLCHAIN_FAILED"
    entry = ctx.scratch / "deck@0.4.2" / "dist" / "render.mjs"
    assert entry.read_bytes() == b"// the app\n", "the bytes just verified, not an extracted copy"


def test_a_bundle_too_large_to_verify_is_refused_unread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = _ready(tmp_path)
    spec = _spec(BUNDLE)
    _installed(ctx, spec, BUNDLE)
    monkeypatch.setattr(toolchain, "BUNDLE_MAX_BYTES", 10)
    with pytest.raises(TargetError, match="is over 10 bytes") as caught:
        run(spec, tmp_path, timeout_s=5, ctx=ctx)
    assert caught.value.code() == "OW_TARGET_TOOLCHAIN_DIGEST"


def test_an_entry_that_is_not_a_file_is_refused(tmp_path: Path) -> None:
    ctx = _ready(tmp_path)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as bundle:
        folder = tarfile.TarInfo("dist/render.mjs")
        folder.type = tarfile.DIRTYPE
        bundle.addfile(folder)
    data = buffer.getvalue()
    spec = _spec(data)
    _installed(ctx, spec, data)
    with pytest.raises(TargetError, match=r"dist/render\.mjs is not a file"):
        run(spec, tmp_path, timeout_s=5, ctx=ctx)


def test_an_unknown_verb_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="verb 'render'"):
        run(_spec(BUNDLE), tmp_path, timeout_s=5, ctx=_ready(tmp_path), verb="render")


def test_the_allowlist_names_the_os_and_the_temp_directory_only() -> None:
    assert ENV_ALLOWLIST == ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR")


# ==================================================================================================
# D1041: the reap must not be able to lose the failure that called it. `_kill_group` is the POSIX
# half of ruling 7 and does not exist on win32, where a job object does the same work, so these two
# skip there and the Linux and macOS cells are what run them.
# ==================================================================================================

#  TID251 bans `import subprocess` outside S2/S4, and this needs one class from it to drive the
#  grace-window arm. Reaching it through the module under test is not a dodge: `toolchain` is one of
#  the two modules the ban names, and the exception this raises is then literally the one its own
#  `proc.wait()` would raise.
TimeoutExpired = toolchain.subprocess.TimeoutExpired

REFUSALS = (
    pytest.param(PermissionError(1, "Operation not permitted"), id="EPERM"),
    pytest.param(ProcessLookupError(3, "No such process"), id="ESRCH"),
)


class _Exited:
    """A `Popen` whose child is already gone, recording the wait instead of performing one."""

    pid = 424_242

    def __init__(self) -> None:
        self.waited: list[float | None] = []

    def wait(self, timeout: float | None = None) -> int:
        self.waited.append(timeout)
        return 64


class _Stubborn(_Exited):
    """A `Popen` whose child outlives the grace window, so the SIGKILL arm is reached."""

    pid = 424_243

    def wait(self, timeout: float | None = None) -> int:
        self.waited.append(timeout)
        raise TimeoutExpired(cmd="node", timeout=timeout or 0.0)


@pytest.mark.skipif(sys.platform == "win32", reason="win32 reaps through a job object, not a group")
@pytest.mark.parametrize("refusal", REFUSALS)
def test_a_group_signal_the_kernel_refuses_still_reaps_the_child(
    refusal: OSError, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D1041. The EPERM arm is the one run 46399910486 measured; ESRCH is the behaviour it joins.

    What this asserts is not that the refusal is ignored but that the reap CONTINUES past it: the
    `wait()` after the signal is the call that collects the child, and skipping it is what left
    four `Popen` objects to be collected by the garbage collector and turned into unraisable
    warnings in a different package's test an hour of CI later.
    """
    sent: list[int] = []

    def _refuse(_pgid: int, sig: int) -> None:
        sent.append(sig)
        raise refusal

    monkeypatch.setattr(os, "killpg", _refuse)
    proc = _Exited()
    toolchain._kill_group(cast("Any", proc))
    assert sent == [signal.SIGTERM], sent
    assert proc.waited == [GRACE_NS / 1e9], (
        "the refusal must not skip the wait that collects the child"
    )


@pytest.mark.skipif(sys.platform == "win32", reason="win32 reaps through a job object, not a group")
@pytest.mark.parametrize("refusal", REFUSALS)
def test_the_sigkill_arm_survives_a_refused_group_signal_too(
    refusal: OSError, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both suppressions, not just the first. A child that outlives the grace window reaches the
    second `killpg`, and a refusal there would propagate out of a reap that had already decided
    this child was not going to exit on its own -- the one moment the caller least wants a new
    exception standing in for the old one.
    """
    sent: list[int] = []

    def _refuse(_pgid: int, sig: int) -> None:
        sent.append(sig)
        raise refusal

    monkeypatch.setattr(os, "killpg", _refuse)
    proc = _Stubborn()
    toolchain._kill_group(cast("Any", proc))
    assert sent == [signal.SIGTERM, signal.SIGKILL], sent
