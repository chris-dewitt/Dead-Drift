"""Basic tests for NLP parser and terminal NPC logic (no pygame display required)."""
from __future__ import annotations

import os
import random

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")


@pytest.fixture(autouse=True)
def _fixed_rng(monkeypatch: pytest.MonkeyPatch):
    """Deterministic toll RNG in tests."""
    monkeypatch.setattr(random, "random", lambda: 0.99)  # favour non-random releases off
    monkeypatch.setattr(random, "choice", lambda seq: seq[0])


def test_extract_credit_skips_local_404():
    from terminal.nlp_parser import extract_credit_amount

    assert extract_credit_amount("local 404 stole my quota") is None
    assert extract_credit_amount("pay 1500 credits") == 1500


def test_gary_sympathy_two_turns():
    from terminal.npc_logic import make_npc
    from terminal.npcs.base_npc import NPCOutcome

    g = make_npc("gary")
    o1, _ = g.respond("please my family is starving")
    assert o1 == NPCOutcome.CONTINUE
    assert g._sympathy_turns == 1
    o2, _ = g.respond("I am desperate, sorry about this")
    assert o2 == NPCOutcome.RELEASE
    assert g._sympathy_turns >= 2


def test_gary_bribe_minimum_on_persistent_path():
    from terminal.npc_logic import make_npc
    from terminal.npcs.base_npc import NPCOutcome

    g = make_npc("gary")
    g.disposition = 3
    g._bribe_attempts = 2
    o, _ = g.respond("I could pay something maybe")
    g._bribe_attempts = 3
    g.disposition = 3
    o, _ = g.respond("fine take some credits")
    if o == NPCOutcome.RELEASE:
        assert g.bribe_cost() >= 3000


def test_toll_pay_requires_amount_not_bare_pay():
    from terminal.nlp_parser import NLPParser
    from terminal.npc_logic import make_npc
    from terminal.npcs.base_npc import NPCOutcome

    t = make_npc("toll_authority")
    p = NLPParser()
    # Bare "pay" without amount should NOT auto-release
    o, _ = t.respond("I want to pay")
    assert o == NPCOutcome.CONTINUE
    assert not t._paid

    t2 = make_npc("toll_authority")
    o2, _ = t2.respond("I will pay fifteen hundred credits")
    assert o2 == NPCOutcome.RELEASE
    assert t2.bribe_cost() == 1500


def test_toll_path_progress():
    from terminal.npc_logic import make_npc

    t = make_npc("toll_authority")
    paths = dict((n, (c, m)) for n, c, m in t.get_path_progress())
    assert "PAY 1500+" in paths
    assert "UNION GRIPE" in paths
    assert paths["UNION GRIPE"][1] == 2


def test_toll_ordinary_complaint_does_not_call_a_barge():
    """Bare hostile tokens used to substring-match ordinary English.
    'kill' inside *killing* / *skill*, and 'die' inside *died* / *diet*,
    IMPOUNDed the courier and flagged a repo barge."""
    from terminal.npc_logic import make_npc
    from terminal.npcs.base_npc import NPCOutcome

    for line in (
        "the paperwork is killing me",
        "this wait is killing me",
        "I don't have the skill for this",
        "I almost died getting here",
        "I'm on a diet of ration bars",
    ):
        t = make_npc("toll_authority")
        out, _ = t.respond(line)
        assert out == NPCOutcome.CONTINUE, line
        assert t.barge_called is False, line
        assert t._current_path != "HOSTILE", line


def test_toll_real_threat_still_calls_a_barge():
    from terminal.npc_logic import make_npc
    from terminal.npcs.base_npc import NPCOutcome

    t = make_npc("toll_authority")
    out, _ = t.respond("I'll shoot the gate")
    assert out == NPCOutcome.IMPOUND
    assert t.barge_called is True
    assert t._current_path == "HOSTILE"

    t2 = make_npc("toll_authority")
    out2, _ = t2.respond("kill the transponder")
    assert out2 == NPCOutcome.IMPOUND
    assert t2.barge_called is True


def test_corridor_update_smoke():
    import pygame

    pygame.init()
    from delivery.corridor import make_corridor

    c = make_corridor(chapter=1)
    for _ in range(180):
        c.update(1 / 60)
    assert c is not None
