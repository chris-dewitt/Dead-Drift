"""A stalled frame must not explode the soft speed cap.

Cruise thrust sits a little over MAX_VELOCITY, and a slingshot leaves the
ship near 1.5× cap. `RigidBody2D.integrate` used to scale velocity by
`(1 - excess * dt * drag_k)`. Once that term passes 1 — about 165ms at
slingshot speed, or about half a second at cruise — the sign flips and
every later 16ms frame multiplies speed until it is inf. The flight
renderer then crashes on `int(ship.pos)`.

Drag may shed the extra speed, including stopping the ship on a very
long frame. It must not reverse it or grow it.
"""
from __future__ import annotations

import math

import pytest

from config import settings as S
from physics.body import RigidBody2D, Vec2


def _step_over_cap(speed: float, dt: float) -> float:
    """The pre-clamp formula, for the 60fps feel assertion."""
    excess = (speed - S.MAX_VELOCITY) / S.MAX_VELOCITY
    drag_k = 10.0 * (1.0 + excess * 3.0)
    return speed * (1.0 - excess * dt * drag_k)


def test_sixty_fps_over_cap_drag_is_unchanged():
    """The tuned recovery at 2× and at post-slingshot 1.5× stays put."""
    for speed in (S.MAX_VELOCITY * 1.1, S.MAX_VELOCITY * 1.5, S.MAX_VELOCITY * 2.0):
        body = RigidBody2D()
        body.vel = Vec2(speed, 0.0)
        body.integrate(1.0 / S.FPS)
        expected = _step_over_cap(speed, 1.0 / S.FPS)
        assert expected > 0.0
        assert body.vel.x == pytest.approx(expected)
        assert body.vel.y == pytest.approx(0.0)


def test_slingshot_stall_does_not_explode():
    """165ms+ at post-slingshot speed used to run away to infinity."""
    body = RigidBody2D()
    body.vel = Vec2(S.MAX_VELOCITY * 1.5, 0.0)
    body.apply_thrust(S.THRUSTER_FORCE)
    body.integrate(0.2)

    assert math.isfinite(body.vel.x)
    assert abs(body.vel.x) <= S.MAX_VELOCITY * 1.5 + 1.0

    for _ in range(12):
        body.apply_thrust(S.THRUSTER_FORCE)
        body.integrate(1.0 / S.FPS)
        assert math.isfinite(body.vel.x)
        assert math.isfinite(body.pos.x)
        assert abs(body.vel.x) < S.MAX_VELOCITY * 2


def test_cruise_stall_does_not_explode_or_crash_int_cast():
    """Half a second while holding thrust is a normal alt-tab / hitch."""
    body = RigidBody2D(S.SCREEN_W / 2, S.SCREEN_H / 2)
    body.vel = Vec2(291.5, 0.0)
    body.apply_thrust(S.THRUSTER_FORCE)
    body.integrate(0.5)

    assert math.isfinite(body.vel.x)
    assert abs(body.vel.x) <= 291.5 + 1.0

    for _ in range(8):
        body.apply_thrust(S.THRUSTER_FORCE)
        body.integrate(1.0 / S.FPS)
        # Same wrap the ship uses, then the renderer's int() cast.
        if body.pos.x < 0 or body.pos.x > S.SCREEN_W:
            body.pos.x = 0.0 if body.pos.x > S.SCREEN_W else S.SCREEN_W
        int(body.pos.x)
        int(body.pos.y)
        assert math.isfinite(body.vel.x)
        assert abs(body.vel.x) < S.MAX_VELOCITY * 2
