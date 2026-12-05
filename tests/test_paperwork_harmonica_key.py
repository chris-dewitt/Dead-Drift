"""Chapter 3 paperwork must be able to demand H.

Flight used to treat every H as the harmonica heal and return before
RunManager.handle_key, which is where SentientPaperwork files a form.
A popup that rolled H could not be filed. Four seconds later the miss
penalty hit the hull, and the next form arrived on the shortened timer.
"""
from __future__ import annotations

import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from types import SimpleNamespace

import pygame

from cargo.paperwork import SentientPaperwork
from core.game import Game
from core.state_manager import GameState
from roguelite.run_manager import RunManager


class _States:
    def __init__(self, state):
        self.state = state


class _Run:
    def __init__(self, ship):
        self._ship = ship
        self.harmonica_starts = 0

    def handle_key(self, event):
        return RunManager.handle_key(self, event)

    def start_harmonica_session(self):
        self.harmonica_starts += 1
        return True


def _game(cargo, *, popup_key):
    pygame.init()
    cargo.popup_active = True
    cargo.popup_key = popup_key
    cargo.popup_key_name = pygame.key.name(popup_key).upper()
    cargo.popup_timer = 4.0
    cargo._forms_filed = 0
    ship = SimpleNamespace(cargo=cargo)
    run = _Run(ship)
    game = SimpleNamespace(
        states=_States(GameState.FLIGHT),
        _PAUSEABLE=Game._PAUSEABLE,
        ship=ship,
        run_mgr=run,
    )
    return game, cargo, run


def _press(game, key):
    Game._route_keydown(game, pygame.event.Event(pygame.KEYDOWN, {"key": key}))


def test_h_files_the_form_and_does_not_start_harmonica():
    game, cargo, run = _game(SentientPaperwork(), popup_key=pygame.K_h)
    _press(game, pygame.K_h)
    assert cargo.popup_active is False
    assert cargo._forms_filed == 1
    assert run.harmonica_starts == 0


def test_h_still_starts_harmonica_when_the_form_wants_another_key():
    game, cargo, run = _game(SentientPaperwork(), popup_key=pygame.K_f)
    _press(game, pygame.K_h)
    assert cargo.popup_active is True
    assert cargo._forms_filed == 0
    assert run.harmonica_starts == 1


def test_f_and_g_still_file_through_the_run_manager():
    for key in (pygame.K_f, pygame.K_g):
        game, cargo, run = _game(SentientPaperwork(), popup_key=key)
        _press(game, key)
        assert cargo.popup_active is False
        assert cargo._forms_filed == 1
        assert run.harmonica_starts == 0
