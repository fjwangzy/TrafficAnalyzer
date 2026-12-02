"""Offline event matching; never changes production conflict decisions."""


def compare_conflict_events(reference, candidate, window_frames=5):
    """Match same unordered vehicle pair and formal prediction family nearby.

    Entries contain processed_frame and event. Scenario subtypes and numeric
    TTC/PET are reported, not used as an exact identity test. Matching is
    one-to-one, so duplicates cannot hide a missing positive.
    """
    if type(window_frames) is not int or window_frames < 0:
        raise ValueError("window_frames must be a nonnegative integer")

    def key(row):
        event = row["event"]
        return (
            tuple(sorted((str(event["motor_id"]), str(event["non_motor_id"])))),
            event.get("prediction_type", "path_intersection"),
        )

    edges = []
    for row in reference:
        possible = [
            index
            for index, other in enumerate(candidate)
            if key(row) == key(other)
            and abs(row["processed_frame"] - other["processed_frame"]) <= window_frames
        ]
        edges.append(
            sorted(
                possible,
                key=lambda i: abs(
                    row["processed_frame"] - candidate[i]["processed_frame"]
                ),
            )
        )
    owners = {}

    def assign(index, visited):
        for target in edges[index]:
            if target in visited:
                continue
            visited.add(target)
            if target not in owners or assign(owners[target], visited):
                owners[target] = index
                return True
        return False

    for index in range(len(reference)):
        assign(index, set())
    matched = set(owners.values())
    pairs = []
    rank = {"warning": 1, "critical": 2}
    for target, source in sorted(owners.items(), key=lambda item: item[1]):
        before, after = reference[source], candidate[target]
        pairs.append(
            {
                "reference_index": source,
                "candidate_index": target,
                "frame_delta": after["processed_frame"] - before["processed_frame"],
                "scenario_changed": before["event"].get("conflict_scene")
                != after["event"].get("conflict_scene"),
                "severity_lowered": rank.get(after["event"].get("severity"), 0)
                < rank.get(before["event"].get("severity"), 0),
            }
        )
    missed = [i for i in range(len(reference)) if i not in matched]
    extra = [i for i in range(len(candidate)) if i not in owners]
    return {
        "status": "not_evaluated"
        if not reference
        else ("failed" if missed else "passed"),
        "window_processed_frames": window_frames,
        "reference_count": len(reference),
        "candidate_count": len(candidate),
        "matches": pairs,
        "missed": missed,
        "extra": extra,
        "severity_lowered": sum(pair["severity_lowered"] for pair in pairs),
    }
