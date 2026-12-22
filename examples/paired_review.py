"""A trusted caller supplies same-input evidence. Synthetic outcomes only."""

import tempfile
from pathlib import Path

from zhixing_habitat import Habitat

with tempfile.TemporaryDirectory() as folder:
    project = Path(folder)
    Habitat.init(project, auto=True, profile="example-v1")
    with Habitat(project) as h:
        for key, instructions in [
            ("full", "Read all current records and verify picture and sound."),
            ("brief", "Start with updated records. Keep picture and sound checks."),
        ]:
            h.put(key, key.title(), instructions, source="playbook", kind="guide")
        epoch = h.track(
            "review",
            baseline="full",
            candidate="brief",
            checks=["picture", "sound"],
            metric="tokens",
        )["epoch"]

        for number, measured in enumerate([700, 730, 690, 110], 1):
            frozen = f"cut-{number}-v1"

            def result(tokens, sound, input_id=frozen):
                # In production these values must come from an independent evaluator.
                return {
                    "input_id": input_id,
                    "tokens": tokens,
                    "elapsed_ms": None,
                    "interventions": 0,
                    "checks": {"picture": True, "sound": sound},
                }

            decision = h.pair(
                "review",
                {
                    "case": f"trial-{number}",
                    "input_id": frozen,
                    "baseline": result(1000, True),
                    "candidate": result(measured, number != 4),
                },
                epoch=epoch,
            )
            guide = h.advice("review")["guide"]["key"]
            print(f"{frozen}: {decision['state']}, recommend {guide}")

        if h.advice("review")["choice"] != "baseline":
            raise RuntimeError("quality veto failed")
