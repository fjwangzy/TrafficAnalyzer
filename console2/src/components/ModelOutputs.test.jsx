import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { EnforcementOutput, LaneChangeOutput } from './ModelOutputs'

describe('模型验收输出', () => {
  it('shows lane direction and before/after lane identifiers', () => {
    render(<LaneChangeOutput event={{ evidence: { direction: 'left', from_lane: 'L1', to_lane: 'L2', lane_match_quality: 'verified' } }} />)
    expect(screen.getByText('向左换道')).toBeInTheDocument()
    expect(screen.getByText('L1')).toBeInTheDocument()
    expect(screen.getByText('L2')).toBeInTheDocument()
  })
  it('keeps unobserved lanes unavailable', () => {
    render(<LaneChangeOutput event={{ evidence: { direction: 'right', from_lane: null, to_lane: null } }} />)
    expect(screen.getByText('向右换道')).toBeInTheDocument()
    expect(screen.getAllByText('未匹配')).toHaveLength(2)
  })
  it('shows trajectory-only lane outputs with confidence and support', () => {
    render(<LaneChangeOutput event={{ evidence: { direction: 'right', from_lane: 'TL-ENU-0002', to_lane: 'TL-ENU-0001', lane_match_quality: 'inferred', lane_source: 'trajectory_inference', lane_inference_confidence: .9, lane_inference: { before: { support_tracks: 3 }, after: { support_tracks: 3 } } } }} />)
    expect(screen.getByText('向右换道')).toBeInTheDocument()
    expect(screen.getByText('TL-ENU-0002')).toBeInTheDocument()
    expect(screen.getByText('TL-ENU-0001')).toBeInTheDocument()
    expect(screen.getByText('90%')).toBeInTheDocument()
    expect(screen.getByText('3 / 3')).toBeInTheDocument()
    expect(screen.getByText('轨迹推断（局部车道编号）')).toBeInTheDocument()
    expect(screen.queryByText('未匹配')).not.toBeInTheDocument()
  })

  it('keeps no-event state distinct from unavailable lane data', () => {
    render(<LaneChangeOutput event={{}} />)
    expect(screen.getByText('未检出换道')).toBeInTheDocument()
    expect(screen.getAllByText('无换道结果')).toHaveLength(2)
    expect(screen.queryByText('未匹配')).not.toBeInTheDocument()
  })

  it('shows position, trajectory coordinates, alert level and actual linkage', () => {
    render(<EnforcementOutput clue={{ id: 'E1', position: { coordinate_system: 'ENU', coordinates: [2, 3], location_name: '小清河北路' }, trajectory: { coordinate_system: 'ENU', points: [{ coordinates: [2, 3], source_timestamp_sec: 4 }] }, alert_level: 'critical', platform_linkage: { status: 'blocked', reason: '对接待配置', source_event_id: 'S1' } }} />)
    expect(screen.getByText('小清河北路')).toBeInTheDocument()
    expect(screen.getByText('ENU · 2.000000, 3.000000')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: '执法轨迹' })).toBeInTheDocument()
    expect(screen.getByText('严重')).toBeInTheDocument()
    expect(screen.getByText('对接待配置')).toBeInTheDocument()
    expect(screen.getByText('暂无回执')).toBeInTheDocument()
  })
})
