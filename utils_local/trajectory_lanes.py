"""Local, trajectory-only lane bands. IDs are model-local, never road-map IDs."""
from __future__ import annotations

import math

import numpy as np

VERSION = 'trajectory-lanes/v1'


class TrajectoryLaneModel:
    def __init__(self, config=None, *, scope='local', state=None):
        cfg = config or {}
        self.enabled = cfg.get('enabled', True)
        if type(self.enabled) is not bool:
            raise ValueError('trajectory lane inference enabled must be boolean')
        self.window = float(cfg.get('stable_window_sec', 2.0))
        self.merge_m = float(cfg.get('merge_distance_m', 1.0))
        self.merge_px = float(cfg.get('merge_distance_px', 6.0))
        self.angle = float(cfg.get('max_heading_difference_deg', 15.0))
        self.max_lanes = int(cfg.get('max_lanes', 128))
        if (not all(math.isfinite(v) and v > 0 for v in (self.window, self.merge_m, self.merge_px, self.angle))
                or not 2 <= self.max_lanes <= 512 or self.angle > 30):
            raise ValueError('invalid trajectory lane inference configuration')
        self.scope = str(scope)
        self.lanes = []
        self.revision = 0
        self.dirty = False
        if state is not None:
            if state.get('version') != VERSION or state.get('scope') != self.scope or state.get('parameters') != self.parameters():
                raise ValueError('trajectory lane model version/scope/parameters mismatch')
            self.lanes = state['lanes']
            self.revision = int(state.get('revision', 0))
            if self.revision < 0:
                raise ValueError('invalid lane model revision')
            if not isinstance(self.lanes, list) or len(self.lanes) > self.max_lanes:
                raise ValueError('invalid trajectory lane model state')
            for lane in self.lanes:
                if (not lane.get('id') or lane.get('space') not in {'ENU', 'hover_pixels'}
                        or not 1 <= len(lane.get('supports', {})) <= 64
                        or not np.isfinite(np.asarray([lane['center'], lane['axis']], dtype=float)).all()):
                    raise ValueError('invalid trajectory lane model lane')

    def parameters(self):
        return {'enabled': self.enabled, 'stable_window_sec': self.window, 'merge_distance_m': self.merge_m,
                'merge_distance_px': self.merge_px, 'max_heading_difference_deg': self.angle, 'max_lanes': self.max_lanes}

    def state(self):
        return {'version': VERSION, 'scope': self.scope, 'parameters': self.parameters(), 'revision': self.revision, 'lanes': self.lanes}

    def _fit(self, rows, space):
        if len(rows) < 3:
            return None
        span = rows[-1][2] - rows[0][2]
        edge_interval = min(float(np.median(np.diff([row[2] for row in rows]))), self.window / 4)
        if span < self.window - edge_interval - .001:
            return None
        pts = np.asarray([row[:2] for row in rows], dtype=float)
        vector = pts[-1] - pts[0]
        distance = float(np.linalg.norm(vector))
        if distance < (1.0 if space == 'ENU' else 8.0):
            return None
        axis = vector / distance
        normal = np.array([-axis[1], axis[0]])
        center = pts.mean(axis=0)
        residual = float(np.sqrt(np.mean(((pts - center) @ normal) ** 2)))
        tolerance = .4 if space == 'ENU' else 2.5
        if residual > tolerance:
            return None
        stations = (pts - center) @ axis
        return {'center': center.tolist(), 'axis': axis.tolist(),
                'extent': [float(stations.min()), float(stations.max())],
                'fit_score': round((1 - .5 * residual / tolerance) * min(1, span / self.window), 6)}

    def _assign(self, fit, space, support, reference):
        center, axis = np.asarray(fit['center']), np.asarray(fit['axis'])
        threshold = self.merge_m if space == 'ENU' else self.merge_px
        candidates = []
        for lane in self.lanes:
            if lane['space'] != space or lane.get('reference', 'mission_enu' if space == 'ENU' else None) != reference:
                continue
            direction = np.asarray(lane['axis'])
            cosine = float(np.dot(axis, direction))
            if cosine < math.cos(math.radians(self.angle)):
                continue
            delta = center - np.asarray(lane['center'])
            lateral = abs(float(delta @ np.array([-direction[1], direction[0]])))
            longitudinal = abs(float(delta @ direction))
            reach = max(abs(v) for v in fit['extent']) + max(abs(v) for v in lane['extent'])
            if lateral <= threshold and longitudinal <= reach + (20 if space == 'ENU' else 120):
                candidates.append((lateral, lane))
        if candidates:
            lane = min(candidates, key=lambda item: item[0])[1]
        else:
            if len(self.lanes) >= self.max_lanes:
                return None
            lane = {**fit, 'id': f'TL-{space}-{len(self.lanes) + 1:04d}', 'space': space, 'reference': reference, 'supports': {}}
            self.lanes.append(lane)
        # One track identity contributes at most one vote per band. Bounded support memory.
        if support in lane['supports'] or len(lane['supports']) < 64:
            lane['supports'][support] = fit['center']
            lane['center'] = np.median(list(lane['supports'].values()), axis=0).tolist()
        count = len(lane['supports'])
        confidence = min(.95, (.65 + .25 * min(count / 3, 1)) * fit['fit_score'])
        return {'id': lane['id'], 'confidence': round(confidence, 3), 'support_tracks': count,
                'center': lane['center'], 'axis': lane['axis']}

    def infer(self, observations, fact, *, space='ENU', support='track', reference=None):
        unavailable = {'from_lane': None, 'to_lane': None, 'lane_source': 'trajectory_inference',
                       'lane_match_quality': 'unavailable', 'lane_match_reason': 'insufficient_stable_trajectory',
                       'lane_inference_confidence': None, 'lane_model_version': VERSION, 'lane_model_id': self.scope}
        if not self.enabled:
            return unavailable
        rows = [tuple(float(v) for v in row) for row in observations]
        if not rows or any(not all(math.isfinite(v) for v in row) for row in rows):
            return unavailable
        if any(b[2] <= a[2] for a, b in zip(rows, rows[1:])):
            return unavailable
        before = [row for row in rows if row[2] <= rows[0][2] + self.window + .001]
        after = [row for row in rows if row[2] >= rows[-1][2] - self.window - .001]
        if before[-1][2] > fact['start_time_sec'] + .001:
            return unavailable
        fits = [self._fit(before, space), self._fit(after, space)]
        if any(fit is None for fit in fits):
            return unavailable
        if float(np.dot(fits[0]['axis'], fits[1]['axis'])) < math.cos(math.radians(20)):
            return unavailable
        # Do not allocate half a transition when model capacity is exhausted.
        reference = 'mission_enu' if space == 'ENU' else str(reference or ('track:' + str(support)))
        old = [dict(lane, supports=dict(lane['supports'])) for lane in self.lanes]
        left, right = [self._assign(fit, space, str(support), reference) for fit in fits]
        if left is None or right is None or left['id'] == right['id']:
            self.lanes = old
            return {**unavailable, 'lane_match_reason': 'ambiguous_or_capacity_limited'}
        if self.lanes != old:
            self.revision += 1
            self.dirty = True
        return {**unavailable, 'lane_model_revision': self.revision, 'from_lane': left['id'], 'to_lane': right['id'],
                'lane_match_quality': 'inferred', 'lane_match_reason': None,
                'lane_inference_confidence': min(left['confidence'], right['confidence']),
                'lane_inference': {'coordinate_system': space, 'coordinate_reference': reference, 'before': left, 'after': right}}
