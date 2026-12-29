"""Life support is baseline kit and must come back intact on a new run.

Repo-barge torch hits subtract 25 integrity. Four hits on slot 0 leave
life support at 0% / offline. `apply_draft()` only reinstalls the chosen
thruster, so a reset that skipped slot 0 carried a dead dampener into
the next run: salvage thrust then overheated in ~13s and force dropped
to 0. Shop stock cannot repair modules.
"""
from __future__ import annotations

import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from ship.ship import PlayerShip


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    yield


def test_reset_restores_torched_life_support():
    ship = PlayerShip()
    ls = ship.chain.slots[0]
    for _ in range(4):
        ls.on_unbolt()
    ship.chain._rebalance()
    assert ls.integrity == pytest.approx(0.0)
    assert not ls.is_functional()

    ship.reset()

    restored = ship.chain.slots[0]
    assert restored is ship._life_sup
    assert restored.integrity == pytest.approx(100.0)
    assert restored.is_functional()
    ship.chain._rebalance()
    assert restored.active
    assert ship.chain._total_heat_absorption() == pytest.approx(18.0)


def test_reset_reinstalls_life_support_after_checkpoint_replace():
    """Checkpoint restore puts a fresh LifeSupport in slot 0, not ship._life_sup."""
    from ship.modules.life_support import LifeSupport

    ship = PlayerShip()
    restored = LifeSupport()
    restored.integrity = 25.0
    ship.chain.install(restored, 0)
    assert ship.chain.slots[0] is restored

    ship.reset()

    ls = ship.chain.slots[0]
    assert ls is ship._life_sup
    assert ls.integrity == pytest.approx(100.0)
    assert ls.is_functional()
