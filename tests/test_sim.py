from shadowdesk.config import load_config
from shadowdesk.report import build_report
from shadowdesk.sim import run_sim
from shadowdesk.verify import verify_run


def test_sim_is_deterministic(desk, tmp_path):
    cfg = load_config(desk, "crypto-momentum")
    a = run_sim(cfg, tmp_path / "a")
    b = run_sim(cfg, tmp_path / "b")
    assert a.head == b.head and a.records == b.records
    assert a.fills > 0


def test_rerunning_recorded_decisions_gives_the_same_book(desk, tmp_path):
    cfg = load_config(desk, "crypto-momentum")
    a = run_sim(cfg, tmp_path / "a")
    r = run_sim(cfg, tmp_path / "r", decisions=tmp_path / "a" / "journal.jsonl")
    assert round(r.final_equity, 6) == round(a.final_equity, 6)
    assert r.fills == a.fills


def test_sim_journal_verifies_and_report_is_labelled_synthetic(desk, tmp_path):
    cfg = load_config(desk, "equity-trend")
    run_sim(cfg, tmp_path / "e")
    assert verify_run(tmp_path / "e")["ok"]
    rep = build_report(tmp_path / "e")
    assert rep["data"]["synthetic"] is True
    assert any("Not investment advice" in c for c in rep["caveats"])


def test_existing_run_is_kept_never_deleted(desk, tmp_path):
    cfg = load_config(desk, "crypto-momentum")
    run_sim(cfg, tmp_path / "x")
    run_sim(cfg, tmp_path / "x", replace=True)
    assert (tmp_path / "x.superseded-1" / "journal.jsonl").is_file()
