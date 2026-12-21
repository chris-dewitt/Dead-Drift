"""Terminal V2 Phase J.1 — economy regression tests.

The terminal used to lie about money. These pin the honest behaviour:
dual-ledger charges, the 5k/2.5k payout retune, the insufficient-funds
counter-offer, and the hull/stim wiring.
"""
from __future__ import annotations

import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import random
import pygame
import pytest

from terminal.economy import (
    TerminalEconomy, EXPLOIT_PAYOUT, RELEASE_PAYOUT,
    EFFECT_REPAIR_25, EFFECT_REPAIR_45, EFFECT_STIM,
)
from terminal.npcs.base_npc import NPCOutcome


@pytest.fixture(autouse=True)
def _pygame():
    pygame.init()
    pygame.font.init()
    yield


def _econ(credits=9000):
    state = {"cr": credits, "debt": 0, "hull": 0.0, "harm": 5.0}
    econ = TerminalEconomy(
        get_credits=lambda: state["cr"],
        deduct_credits=lambda a: state.__setitem__("cr", state["cr"] - a),
        add_debt=lambda a, l: state.__setitem__("debt", state["debt"] + a),
        repair=lambda a: state.__setitem__("hull", state["hull"] + a),
        grant_harmonica=lambda: state.__setitem__("harm", state["harm"] + 5.0),
    )
    return econ, state


# ── payout constants (retune) ───────────────────────────────────────────────

def test_locked_payout_values():
    assert EXPLOIT_PAYOUT == 5000
    assert RELEASE_PAYOUT == 2500


def test_run_manager_uses_retuned_payouts_not_9000():
    src = open("roguelite/run_manager.py").read()
    assert "bonus = EXPLOIT_PAYOUT" in src
    assert "bonus = RELEASE_PAYOUT" in src
    assert "bonus = 9000" not in src


def test_outcome_banner_drops_the_9000_hardcode():
    src = open("terminal/terminal.py").read()
    assert "9,000 CR" not in src
    assert "TRANSACTION REROUTED" in src


# ── econ adapter ────────────────────────────────────────────────────────────

def test_dual_ledger_charge_moves_both_numbers():
    econ, state = _econ(3000)
    assert econ.charge(2000, dual_ledger=True, label="X") is True
    assert state["cr"] == 1000
    assert state["debt"] == 2000


def test_single_ledger_charge_leaves_debt_untouched():
    econ, state = _econ(3000)
    assert econ.charge(700, dual_ledger=False) is True
    assert state["cr"] == 2300
    assert state["debt"] == 0


def test_insufficient_charge_touches_nothing():
    econ, state = _econ(500)
    assert econ.charge(2000) is False
    assert state["cr"] == 500 and state["debt"] == 0


def test_effects_apply():
    econ, state = _econ()
    econ.apply_effect(EFFECT_REPAIR_25); assert state["hull"] == 25
    econ.apply_effect(EFFECT_REPAIR_45); assert state["hull"] == 70
    econ.apply_effect(EFFECT_STIM);      assert state["harm"] == 10.0
    econ.apply_effect(None);             assert state["hull"] == 70  # no-op


# ── Kress intel / contraband ────────────────────────────────────────────────

def _kress(credits):
    from terminal.npcs.kress import Kress
    return Kress(run_context={"credits": credits, "sector_index": 1})


def test_kress_priced_intel_stages_dual_ledger():
    k = _kress(9000)
    # deterministically pick a priced intel line
    menu = k._intel_menu(1)
    priced = next(l for l in menu if l[1] > 0)
    out, line = k._sell(priced[0], priced[1], effect=None, path="INTEL")
    assert out == NPCOutcome.RELEASE
    txn = k.take_pending_transaction()
    assert txn["amount"] == priced[1]
    assert txn["dual_ledger"] is True
    assert txn["label"] == "KRESS INTEL"


def test_kress_free_tip_charges_nothing():
    k = _kress(9000)
    menu = k._intel_menu(1)
    free = next(l for l in menu if l[1] == 0)
    out, line = k._sell(free[0], free[1], effect=None, path="INTEL")
    assert out == NPCOutcome.RELEASE
    assert k.take_pending_transaction() is None


def test_kress_broke_gives_counter_offer_not_free_intel():
    k = _kress(100)
    out, line = k._sell("x", 8000, effect=EFFECT_REPAIR_25, path="CONTRABAND")
    assert out == NPCOutcome.CONTINUE          # no silent success
    assert k._pending_txn is None              # no charge
    assert "100" in line and "8,000" in line   # counter-offer quotes both


def test_kress_contraband_hull_wires_repair_25():
    k = _kress(20000)
    hull_entry = next(e for e in k._CONTRABAND_MENU if e[2] == EFFECT_REPAIR_25)
    out, _ = k._sell(hull_entry[0], hull_entry[1], effect=hull_entry[2],
                     path="CONTRABAND")
    assert out == NPCOutcome.RELEASE
    assert k.take_pending_transaction()["effect"] == EFFECT_REPAIR_25


def test_kress_contraband_stims_wire_harmonica_charge():
    k = _kress(20000)
    stim_entry = next(e for e in k._CONTRABAND_MENU if e[2] == EFFECT_STIM)
    out, _ = k._sell(stim_entry[0], stim_entry[1], effect=stim_entry[2],
                     path="CONTRABAND")
    assert k.take_pending_transaction()["effect"] == EFFECT_STIM


def test_kress_volkov_name_still_exploits():
    """Designed path: naming Volkov is a 5k lore EXPLOIT."""
    k = _kress(0)
    out, line = k.respond("volkov sent me")
    assert out == NPCOutcome.EXPLOIT
    assert k._current_path == "VOLKOV"
    assert k._mentioned_volkov is True
    assert "volkov" in line.lower()


def test_kress_old_debt_phrase_still_exploits():
    k = _kress(0)
    out, _ = k.respond("I know about the old debt")
    assert out == NPCOutcome.EXPLOIT
    assert k._mentioned_volkov is True


def test_kress_owe_substring_does_not_farm_volkov_exploit():
    """'owe' used to live inside however/powered/tower and pay 5,000 cr."""
    for phrase in (
        "however you can help",
        "powered up and ready",
        "tower of debt",
        "I owe too much already",
        "what's the tab",
        "I need a favor",
        "check the ledger",
    ):
        k = _kress(0)
        out, line = k.respond(phrase)
        assert out != NPCOutcome.EXPLOIT, phrase
        assert k._mentioned_volkov is False, phrase
        assert "rock through window" not in line.lower(), phrase


def test_kress_favor_hint_then_volkov_still_exploits():
    k = _kress(0)
    out1, _ = k.respond("I need a favor")
    assert out1 == NPCOutcome.CONTINUE
    assert k._mentioned_volkov is False
    out2, _ = k.respond("volkov")
    assert out2 == NPCOutcome.EXPLOIT
    assert k._mentioned_volkov is True


# ── Mira paid repair (run-credits-only) ─────────────────────────────────────

def _mira(credits):
    from terminal.npcs.mira_voss import MiraVoss
    return MiraVoss(run_context={"credits": credits})


def test_mira_pay_charges_700_run_credits_only():
    m = _mira(5000)
    out, _ = m.respond("here's 700 credits for a patch")
    assert out == NPCOutcome.RELEASE
    txn = m.take_pending_transaction()
    assert txn["amount"] == 700
    assert txn["dual_ledger"] is False   # off-books medic, no meta debt


def test_mira_broke_offer_gets_counter_not_free_patch():
    m = _mira(300)
    out, line = m.respond("i'll give you 700 credits")
    assert out == NPCOutcome.CONTINUE
    assert m._pending_txn is None
    assert "300" in line


# ── Terminal integration ────────────────────────────────────────────────────

def test_terminal_applies_transaction_and_prints_ledger(monkeypatch):
    from terminal.terminal import Terminal
    econ, state = _econ(9000)
    k = _kress(9000)
    term = Terminal(k, econ=econ)
    term.activate()

    # force the stim contraband entry
    stim = next(e for e in k._CONTRABAND_MENU if e[2] == EFFECT_STIM)
    real_choice = random.choice

    def pick(seq):
        if seq and isinstance(seq[0], tuple) and len(seq[0]) == 3:
            return stim
        return real_choice(seq)
    monkeypatch.setattr(random, "choice", pick)

    term._input = "sell me stims"
    term._submit()

    assert state["cr"] == 6000        # −3000
    assert state["debt"] == 3000      # +3000 (dual ledger)
    assert state["harm"] == 10.0      # +1 harmonica charge
    ledger = [t for spk, t in term._history if spk == "LEDGER"]
    assert ledger and "3,000 cr" in ledger[0] and "harmonica" in ledger[0]


def test_terminal_without_econ_never_crashes():
    from terminal.terminal import Terminal
    k = _kress(9000)
    k.stage_transaction(2000, dual_ledger=True, label="X")
    term = Terminal(k, econ=None)      # no adapter injected
    term._apply_pending_transaction()  # must be a safe no-op


# ── run wallet vs per-sector tally ──────────────────────────────────────────

def _run_after_first_sector(tmp_path):
    """Clear sector 1 the real way so `_sector_credits` is wiped to 0."""
    from roguelite.meta_progression import MetaProgression
    from roguelite.run_manager import RunManager
    from ship.ship import PlayerShip

    meta = MetaProgression(save_path=tmp_path / "meta.json")
    ship = PlayerShip()
    rm = RunManager(meta)
    rm.start_run(ship)
    rm.apply_draft(ship)
    rm._on_slingshot(speed=300)
    rm._advance_sector()
    if rm._shop_pending:
        rm._load_next_sector()
    return rm, ship, meta


def test_priced_terminals_see_run_wallet_after_sector_advance(tmp_path):
    """HUD recovered credits must still buy Kress/Mira after a jump.

    `_advance_sector` zeros `_sector_credits` (the flash-card tally). Terminals
    used to treat that tally as the wallet, so Kress said 'You have 0 on you'
    while the HUD still showed thousands recovered.
    """
    rm, _ship, _meta = _run_after_first_sector(tmp_path)
    assert rm._run_debt_reduced >= 5000
    assert rm._sector_credits == 0

    ctx = rm._build_run_context()
    assert ctx["credits"] == rm._run_debt_reduced
    assert rm._make_terminal_economy().credits() == rm._run_debt_reduced

    k = _kress(ctx["credits"])
    stim = next(e for e in k._CONTRABAND_MENU if e[2] == EFFECT_STIM)
    out, _line = k._sell(stim[0], stim[1], effect=stim[2], path="CONTRABAND")
    assert out == NPCOutcome.RELEASE
    assert k.take_pending_transaction()["amount"] == stim[1]

    m = _mira(ctx["credits"])
    out, _line = m.respond("here's 700 credits for a patch")
    assert out == NPCOutcome.RELEASE
    assert m.take_pending_transaction()["amount"] == 700


def test_terminal_charge_spends_run_wallet_when_sector_tally_is_zero(tmp_path):
    rm, _ship, meta = _run_after_first_sector(tmp_path)
    before_run = rm._run_debt_reduced
    before_debt = meta.debt
    econ = rm._make_terminal_economy()
    assert econ.charge(700, dual_ledger=False, label="MIRA REPAIR") is True
    assert rm._run_debt_reduced == before_run - 700
    assert meta.debt == before_debt

