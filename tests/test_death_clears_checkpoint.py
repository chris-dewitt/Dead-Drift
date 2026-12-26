"""Death must drop the mid-run checkpoint so RESUME cannot undo a clone."""

from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from config import settings as S
from core.state_manager import GameState


@pytest.fixture
def game_env(tmp_path, monkeypatch):
    saves = tmp_path / "saves"
    monkeypatch.setattr(S, "SAVES_DIR", str(saves))
    monkeypatch.setattr(S, "MANIFEST_FILE", str(saves / "manifest.json"))
    monkeypatch.setattr(S, "RUN_HISTORY_FILE", str(tmp_path / "run_history.json"))
    monkeypatch.setattr(S, "BAX_VOCAB_FILE", str(tmp_path / "bax_vocabulary.json"))
    pygame.init()
    pygame.font.init()
    from core.game import Game

    game = Game()
    game.save_mgr.create_fresh_save(1)
    game._bind_meta_from_active_slot()
    game.run_mgr.start_run(game.ship)
    game.run_mgr.apply_draft(game.ship)
    game.states.transition(GameState.FLIGHT)
    return game


def test_death_deletes_checkpoint_and_blocks_resume(game_env):
    game = game_env
    game.ship.hull = 77.0
    game._save_run_checkpoint()
    assert game.save_mgr.has_run_checkpoint()

    debt_before = game.meta.debt
    clones_before = game.meta.clone_count
    game.ship.take_damage(999.0, source="debug")

    assert game.ship._destroyed is True
    assert game.meta.clone_count == clones_before + 1
    assert game.meta.debt > debt_before
    assert not game.save_mgr.has_run_checkpoint()

    rows = game._main_menu_rows()
    labels = [label for label, _enabled, _action in rows]
    assert "RESUME RUN" not in labels
    assert rows[0][2] == "continue"
