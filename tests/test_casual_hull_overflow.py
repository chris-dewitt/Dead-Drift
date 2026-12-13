"""Regression: selecting CASUAL difficulty crashed the ship render.

CASUAL starts the run with hull above HULL_MAX (+30 headroom, applied by
the Epic 18 difficulty picker). `PlayerShip.hull_pct` returned the raw
ratio (1.3), and the DELTA-7 frame's damage-glow computed a negative red
channel from `(1.0 - hp)` → `ValueError: invalid color argument` on the
first FLIGHT frame of a casual run.

hull_pct is a display fraction — it must clamp to 0..1 while the raw
hull value keeps its casual headroom.
"""
from __future__ import annotations

import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from config import settings as S


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    pygame.font.init()
    yield


def test_hull_pct_clamps_above_max_and_below_zero():
    from ship.ship import PlayerShip
    ship = PlayerShip()
    ship.hull = S.HULL_MAX + 30          # casual start bonus
    assert ship.hull_pct == 1.0
    ship.hull = -5.0
    assert ship.hull_pct == 0.0
    ship.hull = S.HULL_MAX * 0.5
    assert ship.hull_pct == pytest.approx(0.5)


def test_casual_hull_renders_all_ship_frames():
    """The actual crash path: every ship frame must draw at hull 130."""
    from ship.ship import PlayerShip
    from renderer.vector_renderer import VectorRenderer

    surface = pygame.Surface((S.SCREEN_W, S.SCREEN_H))
    r = VectorRenderer(surface)
    ship = PlayerShip()
    ship.hull = S.HULL_MAX + 30
    for frame in ("SCRAP DELTA-7", "REINFORCED JUNK MK2", "RUSTBUCKET"):
        r._draw_ship(ship, t=1.0, frame_name=frame)


def test_difficulty_hull_delta_still_exceeds_max():
    """The casual headroom itself is intentional — only the fraction clamps."""
    from ship.ship import PlayerShip
    ship = PlayerShip()
    ship.apply_difficulty_hull(30)
    assert ship.hull == S.HULL_MAX + 30
    assert ship.hull_cap == S.HULL_MAX + 30
    assert ship.hull_pct == 1.0


def test_repair_does_not_strip_casual_headroom():
    """A fuel canister calls ship.repair(12). That used to snap CASUAL's
    230 hull down to HULL_MAX because the heal was `min(HULL_MAX, hull + 12)`."""
    from ship.ship import PlayerShip
    ship = PlayerShip()
    ship.apply_difficulty_hull(30)
    ship.repair(12.0)
    assert ship.hull == S.HULL_MAX + 30
    # Below the ceiling the same patch still heals, and can reach it.
    ship.hull = S.HULL_MAX
    ship.repair(12.0)
    assert ship.hull == S.HULL_MAX + 12
    ship.hull = S.HULL_MAX - 10
    ship.repair(50.0)
    assert ship.hull == S.HULL_MAX + 30


def test_irons_repairs_still_reach_standard_max():
    from ship.ship import PlayerShip
    ship = PlayerShip()
    ship.apply_difficulty_hull(-20)
    assert ship.hull == S.HULL_MAX - 20
    assert ship.hull_cap == S.HULL_MAX
    ship.repair(100.0)
    assert ship.hull == S.HULL_MAX


def test_canister_grab_does_not_strip_casual_hull():
    from roguelite.run_manager import RunManager
    from ship.ship import PlayerShip
    rm = RunManager.__new__(RunManager)
    ship = PlayerShip()
    ship.apply_difficulty_hull(30)
    rm._ship = ship
    rm._on_canister_grab()
    assert ship.hull == S.HULL_MAX + 30


def test_shop_hull_items_respect_casual_ceiling():
    from roguelite.shop import _POOL_ALL
    from ship.ship import PlayerShip
    ship = PlayerShip()
    ship.apply_difficulty_hull(30)
    patch = next(item for item in _POOL_ALL if item.tag == "hull_patch")
    drone = next(item for item in _POOL_ALL if item.tag == "repair_drone")
    patch.apply(ship, None)
    assert ship.hull == S.HULL_MAX + 30
    ship.hull = S.HULL_MAX - 10
    drone.apply(ship, None)
    assert ship.hull == S.HULL_MAX + 30


def test_respawn_after_death_keeps_casual_ceiling():
    from roguelite.run_manager import RunManager
    from ship.ship import PlayerShip
    rm = RunManager.__new__(RunManager)
    rm._restart_current_sector = lambda _ship: None
    rm._shower_rocks = []
    rm._sector_index = 0
    rm._sector = None
    ship = PlayerShip()
    ship.apply_difficulty_hull(30)
    ship.hull = 0.0
    ship._destroyed = True
    rm.respawn_after_death(ship)
    assert ship._destroyed is False
    assert ship.hull == S.HULL_MAX + 30
