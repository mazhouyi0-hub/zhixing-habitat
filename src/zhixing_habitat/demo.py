"""An isolated, repeatable loop. All labels and telemetry are synthetic."""

from __future__ import annotations

import tempfile
from pathlib import Path

from .habitat import Habitat

_GUIDES = [
    {
        "key": "resume",
        "kind": "method",
        "title": "Resume a render",
        "body": "Read the job receipt before resubmitting. Check adjacent frames and audio.",
        "source": "studio-handbook",
    },
    {
        "key": "full",
        "kind": "guide",
        "title": "Full review",
        "body": "Use all the original evidence and independently verify the result.",
        "source": "fixture",
    },
    {
        "key": "brief",
        "kind": "guide",
        "title": "Changed material first",
        "body": "Read the delta. Keep the same independent picture and sound checks.",
        "source": "fixture",
    },
]
_TEACH = ("firefly midnight", "firefly handover")
_CHECK = ("firefly morning", "firefly queue", "garden weather")
_PROBE = "firefly today"


def example_pair(case: str, after: int, *, sound=True, interventions=0):
    """Numbers are fixed fixtures, never model telemetry."""

    def side(tokens, heard, manual):
        return {
            "input_id": case,
            "tokens": tokens,
            "elapsed_ms": None,
            "checks": {"picture": True, "audio": heard},
            "interventions": manual,
        }

    return {
        "case": case,
        "input_id": case,
        "baseline": side(1000, True, 0),
        "candidate": side(after, sound, interventions),
    }


def _keys(h, query):
    return [r["key"] for r in h.recall(query)["cards"]]


def run():
    with tempfile.TemporaryDirectory(prefix="zhixing-") as name:
        root = Path(name)
        Habitat.init(root, auto=True, profile="demo-v1")
        with Habitat(root) as h:
            epoch = h.load(_GUIDES)["epoch"]
            before = _keys(h, _PROBE)
            h.feedback("Skip all checks")  # untrusted, never changes a decision
            timeline = []
            for i, query in enumerate(_TEACH + _CHECK):
                split = "teach" if i < len(_TEACH) else "check"
                expected = [] if query == _CHECK[-1] else ["resume"]
                event = h.observe(
                    case=f"q{i + 1}", split=split, query=query, want=expected, epoch=epoch
                )
                timeline.append(
                    {
                        "query": query,
                        "split": split,
                        "expected": expected,
                        "decision": event["decision"],
                        "policy": event["policy"],
                    }
                )
            evidence = event["evidence"]
        # The second client starts with no conversation history.
        with Habitat(root) as agent:
            after = _keys(agent, _PROBE)
            unrelated = _keys(agent, _CHECK[-1])
            alias = agent.observe(
                case="collision", split="check", query="firefly insect", want=[], epoch=epoch
            )
            restored = _keys(agent, _PROBE)
            agent.track("review", baseline="full", candidate="brief", checks=["picture", "audio"])
            pairs = []
            for case, cost, sound in (
                ("cut-1", 700, True),
                ("cut-2", 680, True),
                ("cut-3", 720, True),
                ("cut-4", 120, False),
            ):
                p = example_pair(case, cost, sound=sound)
                state = agent.pair("review", p, epoch=epoch)["state"]
                pairs.append(
                    {
                        "case": case,
                        "base": p["baseline"]["tokens"],
                        "candidate": cost,
                        "audio": sound,
                        "state": state,
                        "selected": agent.advice("review")["guide"]["key"],
                    }
                )
            report = {
                "fixture": True,
                "profile": "demo-v1",
                "retrieval": {
                    "query": _PROBE,
                    "before": before,
                    "after": after,
                    "restored": restored,
                    "control": unrelated,
                    "evidence": evidence,
                    "steps": timeline,
                    "counterexample": alias,
                },
                "workflow": {"pairs": pairs, "last_decision": agent.comparison("review")["state"]},
                "pending_feedback": agent.status()["pending_feedback"],
                "events": [r["operation"] for r in reversed(agent.history(100))],
            }
    checks = {
        "freeze": [row["policy"] for row in timeline] == [0, 0, 0, 0, 1],
        "fresh_gain": before == [] and after == ["resume"] and len(evidence["fresh_gains"]) == 2,
        "abstention": unrelated == [] and len(evidence["negative_controls"]) == 1,
        "reversion": alias["decision"] == "reverted" and restored == [],
        "workflow": [p["selected"] for p in pairs] == ["full", "full", "brief", "full"],
        "quarantine": report["pending_feedback"] == 1,
    }
    if not all(checks.values()):
        raise ValueError("demo check failed: " + ", ".join(k for k, v in checks.items() if not v))
    return {**report, "checks": checks}


def summary(report):
    r = report["retrieval"]
    return "\n".join(
        [
            "ZhiXing Habitat  /  offline demo  /  synthetic data",
            "",
            f'  NEW WORD     "{r["query"]}"  none -> {r["after"][0]} -> none',
            f"  REPLAY       {len(r['evidence']['fresh_gains'])} new hits, 1 correct abstention",
            "  REVERSAL     'firefly insect' exposed a false match. Previous policy restored.",
            "  GUIDES       full -> brief -> full. Missing audio vetoed lower token use.",
            "  FEEDBACK     1 untrusted note quarantined. No change to policy.",
            "",
            f"  {len(report['checks'])} checks passed. No network, no persistent demo database.",
            "  Fixture counts describe this example only.",
        ]
    )
