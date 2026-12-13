from __future__ import annotations
import math
import pygame
from physics.body import RigidBody2D, Vec2
from ship.loadout import SignalChain
from ship.modules.thruster import Thruster
from ship.modules.life_support import LifeSupport
from ship.gun import Gun
from config import settings as S
from core.event_bus import bus, EVT_HULL_DAMAGE, EVT_HULL_CRITICAL, EVT_SHIP_DESTROYED


class PlayerShip:
    """
    The rust-bucket.  Owns the physics body, signal chain, gun, and cargo slot.
    Input is sampled directly from pygame key state each frame.
    """

    def __init__(self):
        self.body       = RigidBody2D(S.SCREEN_W / 2, S.SCREEN_H / 2, mass=S.SHIP_MASS)
        self.hull       = S.HULL_MAX
        # Heal ceiling. CASUAL raises it (+30); IRONS only lowers the
        # starting hull and leaves this at HULL_MAX so repairs can recover.
        self.hull_cap   = S.HULL_MAX
        self.fuel       = S.FUEL_MAX
        self.chain      = SignalChain()
        self.gun        = Gun()
        self.cargo      = None
        self._destroyed = False
        self._thrusting = False   # set each frame; used for post-integrate RCS

        self._thruster       = Thruster(tier="salvage")
        self._life_sup       = LifeSupport()
        self.controls_inverted = False
        self._external_thrust_scale = 1.0
        self.last_damage_source = "unknown"
        self._iframe_t       = 0.0   # mercy window after taking hull damage
        # Epic 11.1c — harmonica heal session: while True, rotation is
        # locked and the ship slowly recovers hull. Set/cleared by
        # `RunManager`. Player can still use thrust to cancel.
        self.harm_session_active = False
        self.chain.install(self._life_sup, 0)
        self.chain.install(self._thruster, 1)

    # ------------------------------------------------------------------
    def update(self, dt: float):
        if self._destroyed:
            return

        if self._iframe_t > 0:
            self._iframe_t = max(0.0, self._iframe_t - dt)

        self._read_input(dt)
        self.chain.update(dt)
        self.body.integrate(dt)

        # Post-integrate RCS: rotates velocity vector toward facing.
        # Happens AFTER the velocity cap so the redirect is never undone.
        if self._thrusting:
            self.body.redirect_velocity(
                self.body.facing_vector(), S.STEER_RCS_DEG, dt
            )

        self.gun.update(dt)
        self._wrap_screen()

    def _read_input(self, dt: float):
        from mobile.virtual_input import get_analog, get_pressed
        keys = get_pressed()
        ax, ay = get_analog()
        self._thrusting = False
        inv = self.controls_inverted
        thrust_scale = self._external_thrust_scale

        left  = keys[pygame.K_LEFT]  or keys[pygame.K_a]
        right = keys[pygame.K_RIGHT] or keys[pygame.K_d]
        fwd   = keys[pygame.K_UP]    or keys[pygame.K_w]
        rev   = keys[pygame.K_DOWN]  or keys[pygame.K_s]

        rot_keys = (-1.0 if left else 0.0) + (1.0 if right else 0.0)
        fwd_amt = 1.0 if fwd else 0.0
        rev_amt = 1.0 if rev else 0.0
        rot_analog = ax
        thrust_analog = ay
        if inv:
            rot_keys = -rot_keys
            fwd_amt, rev_amt = rev_amt, fwd_amt
            rot_analog = -rot_analog
            thrust_analog = -thrust_analog

        rot = max(-1.0, min(1.0, rot_keys + rot_analog))
        fwd_amt = max(fwd_amt, max(0.0, thrust_analog))
        rev_amt = max(rev_amt, max(0.0, -thrust_analog))

        # Epic 11.1c: rotation locked during a harmonica session so the
        # ship drifts straight while Bax plays. Thrust still cancels the
        # session via the cancel-on-input check below in RunManager.
        if not self.harm_session_active and abs(rot) > 0.02:
            self.body.rotate(S.ROTATION_SPEED * dt * rot)

        thrusters = self.chain.get_active("propulsion")
        if fwd_amt > 0.02:
            self._thrusting = True
            fuel_scale = max(0.3, self.fuel / S.FUEL_MAX)
            self.fuel = max(0.0, self.fuel - S.FUEL_DRAIN_FWD * dt * fwd_amt)
            for t in thrusters:
                if hasattr(t, "mark_firing"):
                    t.mark_firing()
                self.body.apply_thrust(t.force * thrust_scale * fuel_scale * fwd_amt)

        if rev_amt > 0.02:
            fuel_scale = max(0.3, self.fuel / S.FUEL_MAX)
            self.fuel = max(0.0, self.fuel - S.FUEL_DRAIN_REV * dt * rev_amt)
            for t in thrusters:
                if hasattr(t, "mark_firing"):
                    t.mark_firing()
                self.body.apply_thrust(-t.force * 0.6 * thrust_scale * fuel_scale * rev_amt)

        if keys[pygame.K_SPACE]:
            rad = math.radians(self.body.angle)
            nose = Vec2(self.body.pos.x + math.cos(rad) * 22,
                        self.body.pos.y + math.sin(rad) * 22)
            self.gun.fire(nose, self.body.angle)
        self._external_thrust_scale = 1.0

    def apply_thrust_scale(self, scale: float):
        self._external_thrust_scale = min(
            self._external_thrust_scale,
            max(0.0, scale),
        )

    def _wrap_screen(self):
        pos = self.body.pos
        if pos.x < 0:            pos.x = S.SCREEN_W
        elif pos.x > S.SCREEN_W: pos.x = 0
        if pos.y < 0:            pos.y = S.SCREEN_H
        elif pos.y > S.SCREEN_H: pos.y = 0

    # Impact damage sources gated by the mercy window. Excludes intentional
    # damage paths (barge torch, ESC abort, cargo effects) so design-driven
    # damage still lands during iframes.
    _IMPACT_SOURCES = frozenset({
        "debris", "debris_shower", "satellite", "mine",
        "dead_station", "wreck", "shower",
    })

    # ------------------------------------------------------------------
    def take_damage(self, amount: float, source: str = "unknown"):
        if source in self._IMPACT_SOURCES and self._iframe_t > 0:
            return   # mercy window — protected from chain-collisions
        # Aliveness C.1 — faster impacts hurt more; rewards speed control.
        if source in self._IMPACT_SOURCES:
            speed = self.body.speed()
            if speed > S.COLLISION_SPEED_BASE:
                excess = speed - S.COLLISION_SPEED_BASE
                amount *= 1.0 + excess * S.COLLISION_SPEED_SCALE
        self.hull = max(0.0, self.hull - amount)
        self.last_damage_source = source
        self._iframe_t = S.HIT_IFRAME_T
        bus.emit(EVT_HULL_DAMAGE, amount=amount, source=source)
        if self.cargo is not None:
            self.cargo.take_damage(amount * 0.4)
        if self.hull <= S.HUD_SCRAMBLE_HP:
            bus.emit(EVT_HULL_CRITICAL, hp=self.hull)
        if self.hull <= 0.0 and not self._destroyed:
            self._destroyed = True
            bus.emit(EVT_SHIP_DESTROYED, source=source)

    def apply_difficulty_hull(self, delta: int) -> None:
        """Apply a difficulty start delta and the matching heal ceiling.

        A positive delta (CASUAL) raises the ceiling so later heals can
        reach the bonus. A negative delta (IRONS) only lowers the starting
        hull — the ceiling stays at HULL_MAX.
        """
        self.hull_cap = S.HULL_MAX + max(0, delta)
        if delta != 0:
            self.hull = max(1.0, min(S.HULL_MAX + delta, self.hull + delta))

    def sync_hull_cap(self, meta) -> None:
        """Restore the heal ceiling from the save's difficulty. Does not
        touch the current hull — checkpoint resume must not re-apply the
        start bonus on top of a mid-run value."""
        delta = 0
        getter = getattr(meta, "hull_start_delta", None)
        if callable(getter):
            try:
                delta = int(getter() or 0)
            except (TypeError, ValueError):
                delta = 0
        self.hull_cap = S.HULL_MAX + max(0, delta)

    def repair(self, amount: float):
        # Never lower hull. `min(cap, hull + amount)` used to do exactly
        # that when CASUAL left hull above HULL_MAX: a fuel canister's
        # +12 "patch" snapped 230 down to 200.
        cap = getattr(self, "hull_cap", S.HULL_MAX)
        self.hull = min(max(self.hull, cap), self.hull + amount)

    # ------------------------------------------------------------------
    @property
    def hull_pct(self) -> float:
        # Clamped: CASUAL difficulty starts hull above HULL_MAX (+30
        # headroom), but every consumer (renderer colour lerps, damage
        # scars, audio tiers, HUD bars) expects a 0..1 fraction —
        # unclamped this produced negative colour channels and crashed
        # the DELTA-7 ship draw the moment a casual run rendered.
        return max(0.0, min(1.0, self.hull / S.HULL_MAX))

    @property
    def pos(self) -> Vec2:
        return self.body.pos

    @property
    def angle(self) -> float:
        return self.body.angle

    @property
    def velocity(self) -> Vec2:
        return self.body.vel

    @property
    def is_alive(self) -> bool:
        return not self._destroyed

    @property
    def iframe_active(self) -> bool:
        return self._iframe_t > 0.0

    @property
    def iframe_t(self) -> float:
        return self._iframe_t

    def reset(self):
        self.body              = RigidBody2D(S.SCREEN_W / 2, S.SCREEN_H / 2, mass=S.SHIP_MASS)
        self.hull              = S.HULL_MAX
        self.hull_cap          = S.HULL_MAX
        self.fuel              = S.FUEL_MAX
        self._destroyed        = False
        self._thrusting        = False
        self.controls_inverted = False
        self._external_thrust_scale = 1.0
        self.cargo             = None
        self.gun               = Gun()
        self._iframe_t         = 0.0
        # Clear upgrade slots (2–5) so shop purchases don't persist across deaths.
        # Slots 0 (LifeSupport) and 1 (Thruster) are baseline issue — re-set by apply_draft.
        for slot in range(2, self.chain.MAX_SLOTS):
            self.chain.remove(slot)
