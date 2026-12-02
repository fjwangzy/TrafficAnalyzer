import pytest
from pydantic import ValidationError

from app.models.enforcement import EnforcementClue
from app.models.survey import AiEvent
from app.schemas.enforcement import ClueOutputDetails
from app.services.enforcement_service import EnforcementService


def test_output_details_survive_serialization_and_project_actual_linkage():
    details = ClueOutputDetails(position={'coordinate_system': 'ENU', 'coordinates': [2, 3]},
        trajectory={'coordinate_system': 'ENU', 'points': [{'coordinates': [2, 3]}]}, alert_level='critical')
    payload = details.model_dump(mode='json')
    payload['platform_linkage'] = {'status': 'delivered'}
    event = AiEvent(id='E1', source_event_id='S1', payload=payload, delivery_status='blocked')
    clue = EnforcementClue(event_id='E1', track_id='T1')
    result = EnforcementService._clue(event, clue)
    assert result['position']['coordinates'] == [2, 3]
    assert result['trajectory']['points'][0]['coordinates'] == [2, 3]
    assert result['alert_level'] == 'critical'
    assert result['platform_linkage']['status'] == 'blocked'
    assert result['platform_linkage']['external_event_id'] is None


@pytest.mark.parametrize('position', [
    {'coordinate_system': 'WGS-maybe', 'coordinates': [2, 3]},
    {'coordinate_system': 'ENU', 'coordinates': [float('nan'), 3]},
    {'coordinate_system': 'ENU', 'coordinates': [1, 2, 3]},
])
def test_invalid_model_coordinates_are_rejected(position):
    with pytest.raises(ValidationError):
        ClueOutputDetails(position=position)


def test_unbounded_trajectory_is_rejected():
    with pytest.raises(ValidationError):
        ClueOutputDetails(trajectory={'coordinate_system': 'ENU', 'points': [{'coordinates': [1, 2]}] * 129})


def test_kafka_fact_persists_output_fields_and_returns_server_linkage():
    from app.services.metric_store import MessageEnvelope, PostgresMetricStoreAdapter
    now = '2026-11-13T00:00:00Z'
    data = {'source_event_id': 'output-wire-1', 'track_id': '7', 'vehicle_class': 'truck',
            'clue_type': 'speed_observation', 'position': {'coordinate_system': 'ENU', 'coordinates': [2, 3]},
            'trajectory': {'coordinate_system': 'ENU', 'points': [{'coordinates': [2, 3], 'source_timestamp_sec': 3}]},
            'alert_level': 'warning', 'platform_linkage': {'status': 'delivered'}}
    payload = {'message_id': 'output-wire-1', 'msg_type': 'uav_enforcement_clue',
               'schema_version': 'uav_enforcement_clue/v1', 'source_system': 'uav_traffic_analyzer_ai',
               'occurred_at': now, 'produced_at': now, 'quality_status': 'unverified', 'data': data}
    envelope = MessageEnvelope(payload, 'uav_enforcement_clues', 0, 123)
    class Session:
        def __init__(self):
            self.rows = []
        def add(self, row):
            self.rows.append(row)
    session = Session()
    adapter = PostgresMetricStoreAdapter(lambda: None)
    adapter._add_enforcement_clue(session, envelope, adapter._normalize(envelope))
    event = next(row for row in session.rows if isinstance(row, AiEvent))
    clue = next(row for row in session.rows if isinstance(row, EnforcementClue))
    output = EnforcementService._clue(event, clue)
    assert output['position'] == data['position']
    assert output['trajectory'] == data['trajectory']
    assert output['alert_level'] == 'warning'
    assert output['platform_linkage']['status'] == 'blocked'


def test_legacy_output_has_explicit_unknown_fields():
    event = AiEvent(id='legacy', source_event_id='legacy', payload={}, delivery_status='blocked')
    result = EnforcementService._clue(event, EnforcementClue(event_id='legacy', track_id='7'))
    assert result['position'] is None
    assert result['trajectory'] is None
    assert result['alert_level'] is None
