"""Try selective recall in two temporary projects. No model, account or network."""

import tempfile
from pathlib import Path

from zhixing_habitat import Habitat, HabitatError


def main():
    with tempfile.TemporaryDirectory() as temp:
        first, second = Path(temp) / "studio", Path(temp) / "other"
        for folder in (first, second):
            folder.mkdir()
            Habitat.init(folder)
            with Habitat(folder) as editor:
                editor.put(
                    "hold", "Approval", "Keep publication on hold.", source="owner", kind="caution"
                )
                note = folder / "policy.md"
                note.write_text("Revision one", encoding="utf-8")
                editor.put(
                    "resume",
                    "Resume work",
                    "Check the receipt first.",
                    source="policy",
                    tags=["续办"],
                    watch=note.name,
                )

        # Simulate a new client without copying a transcript. In real use the
        # agent compares the user's purpose with these titles before choosing.
        with Habitat(first) as fresh:
            print("Cautions:", fresh.recall("@brief")["cards"])
            titles = fresh.recall("@topics")["topics"]
            ref = next(t["ref"] for t in titles if "续办" in t.get("tags", []))
            print("One card:", fresh.recall(ref)["cards"])

        with Habitat(second) as peer:
            require_rejection(peer, ref, "different project")

        (first / "policy.md").write_text("Revision two", encoding="utf-8")
        with Habitat(first) as fresh:
            require_rejection(fresh, ref, "changed source")


def require_rejection(client, ref, reason):
    try:
        client.recall(ref)
    except HabitatError as error:
        print(f"Refused ({reason}): {error}")
    else:
        raise RuntimeError(f"reference unexpectedly accepted: {reason}")


if __name__ == "__main__":
    main()
