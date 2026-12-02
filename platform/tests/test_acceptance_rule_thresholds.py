import pytest
from pydantic import ValidationError

from app.schemas.enforcement import RuleCreate, RuleUpdate


@pytest.mark.parametrize('value', [0, -1, float('nan'), float('inf'), True, '40'])
@pytest.mark.parametrize('key', ['max_speed_kmh', 'min_dwell_sec'])
def test_candidate_thresholds_reject_nonfinite_or_nonpositive_values(key, value):
    with pytest.raises(ValidationError):
        RuleCreate(name='观测规则', clue_type='speed_observation', definition={key: value})
    with pytest.raises(ValidationError):
        RuleUpdate(revision=1, definition={key: value})


def test_candidate_thresholds_preserve_positive_values():
    definition = {'mode': 'fact_only', 'max_speed_kmh': 40, 'min_dwell_sec': 30}
    assert RuleCreate(name='观测规则', clue_type='speed_observation', definition=definition).definition == definition
