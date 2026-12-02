"""Small, source-faithful output projections shared by detection adapters."""
import math


def coordinate_pair(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    try:
        pair = [float(v) for v in value]
    except (TypeError, ValueError):
        return None
    return pair if all(math.isfinite(v) for v in pair) else None


def lane_transition(fact, observations):
    """Select boundary observations; never substitute a distant verified lane."""
    rows = sorted(observations, key=lambda row: row['timestamp'])
    before = [row for row in rows if row['timestamp'] <= fact['start_time_sec'] + .001]
    after = [row for row in rows if row['timestamp'] >= fact['end_time_sec'] - .001]
    left, right = (before[-1] if before else None), (after[0] if after else None)
    def lane(row):
        return row.get('lane_id') if row and row.get('quality') == 'verified' else None
    source, target = lane(left), lane(right)
    return {'direction': fact['direction'], 'from_lane': source, 'to_lane': target,
            'lane_match_quality': 'verified' if source is not None and target is not None else 'unavailable',
            'lane_match_reason': None if source is not None and target is not None else 'verified_lane_observation_missing'}


def complete_lane_change_outputs(events, tracks):
    """Decorate after this frame's map matching without changing detection."""
    for event in events:
        if event.get("lane_source") == "trajectory_inference":
            continue
        track = tracks.get(event["track_id"])
        if track is None:
            continue
        quality = [row for row in getattr(track, "point_quality_lineage", [])
                   if row.get("timestamp_sec") is not None]
        observations = [
            {"timestamp": row["timestamp_sec"], "lane_id": row.get("matched_lane_key"),
             "quality": row.get("road_match_quality")}
            for row in quality
        ] if quality else [
            {"timestamp": timestamp, "lane_id": lane, "quality": "verified"}
            for lane, timestamp in getattr(track, "lane_history", [])
        ]
        event.update(lane_transition(event, observations))


def enforcement_spatial_output(track, timestamp, location_name=None, limit=128):
    candidates = [('GCJ02', getattr(track, 'trajectory_gcj02', None)),
                  ('ENU', getattr(track, 'trajectory_enu_m', None)),
                  ('pixel', getattr(track, 'ground_contact_points_px', None))]
    for system, coordinates in candidates:
        if coordinates and coordinate_pair(coordinates[-1]) is not None:
            break
    else:
        position = coordinate_pair(getattr(track, 'current_position_enu_m', None))
        if position is None:
            return {'position': None, 'trajectory': None}
        system, coordinates = 'ENU', [position]
    times = getattr(track, 'trajectory_timestamps_sec', None) or []
    aligned = len(times) == len(coordinates)
    points = [{'coordinates': coordinate_pair(value),
               'source_timestamp_sec': float(times[index]) if aligned else None}
              for index, value in enumerate(coordinates) if index >= len(coordinates) - limit]
    return {'position': {'coordinate_system': system, 'coordinates': coordinate_pair(coordinates[-1]),
                         'source_timestamp_sec': timestamp, 'location_name': location_name},
            'trajectory': {'coordinate_system': system, 'points': points,
                           'truncated': len(coordinates) > limit}}
