import yaml

from shadowdesk.knowledge import KnowledgeBase
from shadowdesk.team import Team, check_approval, request_fingerprint


def test_solo_mode_needs_explicit_solo(desk):
    team = Team.load(desk.parent / "team.yaml")
    assert team.single_user
    me = team.actor(None)
    assert not check_approval(team, proposer=me, approver=me).ok
    res = check_approval(team, proposer=me, approver=me, solo=True)
    assert res.ok and res.solo


def test_segregation_of_duties_and_single_use(tmp_path):
    p = tmp_path / "team.yaml"
    p.write_text(yaml.safe_dump({"people": {"alice": ["researcher"], "bob": ["approver"]}}))
    team = Team.load(p)
    alice, bob = team.actor("alice"), team.actor("bob")
    assert not check_approval(team, proposer=bob, approver=bob, solo=True).ok
    assert not check_approval(team, proposer=bob, approver=alice).ok  # no approver role
    fp = request_fingerprint("promote to paper", {"id": "c", "sha256": "x"}, {"stage": "paper"})
    assert check_approval(team, proposer=alice, approver=bob, fingerprint=fp).ok
    again = check_approval(team, proposer=alice, approver=bob, fingerprint=fp, used=frozenset({fp}))
    assert not again.ok and "SINGLE_USE" in again.reason
    other = request_fingerprint("promote to paper", {"id": "c", "sha256": "y"}, {"stage": "paper"})
    assert other != fp


def test_knowledge_items_validate_and_cite_hashes(desk):
    kb = KnowledgeBase(desk.parent / "knowledge")
    assert kb.check() == {}
    cites = kb.cite(["strategy-crypto-momentum", "mandate-default"])
    assert all(len(c["sha256"]) == 64 for c in cites)
    (desk.parent / "mandate.yaml").write_text("changed: true\n")
    assert "mandate-default" in kb.check()
