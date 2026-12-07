from app.agents.merge import gate, merge_conflicts


def _conflict(severity, key, message="矛盾"):
    return {
        "severity": severity,
        "type": "rule",
        "message": message,
        "evidence": {},
        "dedup_key": key,
    }


def test_merge_dedups_keeps_highest():
    merged = merge_conflicts(
        [_conflict("low", "k1")],
        [_conflict("high", "k1")],
        [_conflict("mid", "k2")],
    )
    by_key = {c["dedup_key"]: c for c in merged}
    assert len(merged) == 2
    assert by_key["k1"]["severity"] == "high"
    assert merged[0]["severity"] == "high"  # 严重度降序


def test_gate_release():
    assert gate([]) == "release"
    assert gate([_conflict("low", "k1")]) == "release"


def test_gate_review():
    assert gate([_conflict("mid", "k1")]) == "review"


def test_gate_degrade():
    assert gate([_conflict("mid", "k1"), _conflict("high", "k2")]) == "degrade"