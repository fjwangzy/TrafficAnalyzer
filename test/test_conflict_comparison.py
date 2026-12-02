from utils_local.conflict_comparison import compare_conflict_events


def item(frame, pair=(1, 2), scene="right_turn", severity="critical"):
    return {
        "processed_frame": frame,
        "event": {
            "motor_id": pair[0],
            "non_motor_id": pair[1],
            "prediction_type": "path_intersection",
            "conflict_scene": scene,
            "severity": severity,
        },
    }


def test_similar_same_pair_with_shifted_time_and_scene_matches():
    result = compare_conflict_events([item(10)], [item(14, (2, 1), "general_crossing")])
    assert result["status"] == "passed"
    assert result["matches"][0]["frame_delta"] == 4
    assert result["matches"][0]["scenario_changed"]


def test_wrong_pair_and_outside_window_do_not_match():
    result = compare_conflict_events([item(10)], [item(10, (1, 3)), item(16)])
    assert result["status"] == "failed"
    assert result["missed"] == [0]


def test_maximum_matching_avoids_greedy_loss_and_reports_duplicates():
    result = compare_conflict_events([item(5), item(0)], [item(4), item(9), item(30)])
    assert result["status"] == "passed"
    assert result["extra"] == [2]


def test_severity_change_is_reported_separately_from_positive_match():
    result = compare_conflict_events([item(10)], [item(11, severity="warning")])
    assert result["status"] == "passed" and result["severity_lowered"] == 1
    assert compare_conflict_events([], [])["status"] == "not_evaluated"
