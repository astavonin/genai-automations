"""Shared test guards.

``resolve_kimi_home`` defaults to the user's real ``~/.kimi-code`` so that
``kimi-flow`` authenticates the same way interactive ``kimi`` does. That default
makes every test which does not pin ``AGENT_FLOW_KIMI_HOME`` operate on real
state: during the change that introduced it, a login test reached the real home
and printed "Logged in to managed:kimi-code." from inside the suite.

Pin the home for every test unconditionally. A test that wants a specific home
sets the variable itself, which overrides this fixture because monkeypatch
applies in call order.
"""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _never_touch_the_real_kimi_home(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path_factory.mktemp("kimi-home-guard")
    monkeypatch.setenv("AGENT_FLOW_KIMI_HOME", str(home))
    # Block the real binary outright. A test that reaches `kimi login` against
    # a tmp home still authenticates for real — this suite opened browser login
    # popups twice before this guard existed. Tests that need to run something
    # point AGENT_FLOW_KIMI_BIN at their own fake, which overrides this.
    monkeypatch.setenv("AGENT_FLOW_KIMI_BIN", str(home / "blocked-by-conftest"))


@pytest.fixture(autouse=True)
def _inotify_headroom_is_not_the_suite_subject(monkeypatch: pytest.MonkeyPatch) -> None:
    """The check reads the host's live limit; a saturated desktop must not fail unrelated tests."""
    from agent_flow.backends.kimi import environment

    monkeypatch.setattr(environment, "require_inotify_headroom", lambda *a, **k: None)


@pytest.fixture
def real_kimi_home_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Opt out of the guard to assert the production default itself."""
    monkeypatch.delenv("AGENT_FLOW_KIMI_HOME", raising=False)
    monkeypatch.setattr(
        Path, "home", staticmethod(lambda: Path("/nonexistent-test-home"))
    )
