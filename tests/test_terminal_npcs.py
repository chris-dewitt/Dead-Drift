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


def test_toll_payment_is_not_an_id_or_a_form(monkeypatch):
    """'id'/'form' are whole words. Substring matches stole the payment.

    'I paid 1500' contains 'id', and 'information' contains 'form'. That
    check runs before the toll, so a courier trying to pay either got a
    free wave-through (RELEASE, bribe 0 — the run then banks the release
    payout) or burned a turn of patience. Real IDs and forms still count.
    """
    from terminal.npc_logic import make_npc
    from terminal.npcs.base_npc import NPCOutcome

    # Paperwork would release on this roll. Payment must still win.
    monkeypatch.setattr(random, "random", lambda: 0.0)

    paid_lines = [
        "I paid 1500",
        "I did pay the fifteen hundred",
        "I said I'll pay 1500 credits",
        "I need information, I'll pay 1500",
        "I'd like to pay 1500",
    ]
    for line in paid_lines:
        t = make_npc("toll_authority")
        outcome, _ = t.respond(line)
        assert outcome == NPCOutcome.RELEASE, line
        assert t._paid, line
        assert t.bribe_cost() == 1500, line
        assert t._paperwork_turns == 0, line

    for line in ("here is my id", "I have the forms", "here is my identification"):
        t = make_npc("toll_authority")
        outcome, _ = t.respond(line)
        assert outcome == NPCOutcome.RELEASE, line
        assert not t._paid, line
        assert t.bribe_cost() == 0, line
        assert t._paperwork_turns == 1, line


def test_toll_path_progress():
    from terminal.npc_logic import make_npc

    t = make_npc("toll_authority")
    paths = dict((n, (c, m)) for n, c, m in t.get_path_progress())
    assert "PAY 1500+" in paths
    assert "UNION GRIPE" in paths
    assert paths["UNION GRIPE"][1] == 2


def test_corridor_update_smoke():
    import pygame

    pygame.init()
    from delivery.corridor import make_corridor

    c = make_corridor(chapter=1)
    for _ in range(180):
        c.update(1 / 60)
    assert c is not None
