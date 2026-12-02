import { DataTable, InfoRow, Panel, StatusBadge } from './Common'

const levels = { info: '一般', warning: '预警', critical: '严重' }
const linkageLabels = {
  blocked: '待提交', pending_ingest: '待平台接收', not_queued: '尚未联动',
  pending: '待联动', generated: '待联动', delivering: '联动中', retrying: '联动重试中',
  delivered: '已投递', failed: '联动失败', delivery_failed: '联动失败', dead_letter: '联动失败（死信）',
}
const coordinateAxes = { GCJ02: '经度、纬度', ENU: '东向、北向（米）', pixel: 'X、Y（像素）' }
const directions = { left: '向左换道', right: '向右换道' }
const hasCoordinates = (pair) => Array.isArray(pair) && pair.length === 2 && pair.every(Number.isFinite)
const coordinateText = (pair) => hasCoordinates(pair) ? pair.map((value) => value.toFixed(6)).join(', ') : '缺失'
const positionCoordinates = (position) => hasCoordinates(position?.coordinates)
  ? `${position.coordinate_system} · ${coordinateText(position.coordinates)}`
  : '无有效坐标'
const trajectorySummary = (trajectory) => trajectory?.points?.length
  ? `${trajectory.coordinate_system} · ${trajectory.points.length} 点`
  : '暂无轨迹'
const linkageStatus = (clue) => clue.platform_linkage?.status ?? clue.delivery_status
const linkageBadge = (status) => status === 'blocked' ? 'pending' : status

export const enforcementOutputColumns = [
  { key: 'position', label: '位置', render: (position) => position?.location_name || positionCoordinates(position) },
  { key: 'trajectory', label: '轨迹坐标', render: trajectorySummary },
  { key: 'alert_level', label: '告警等级', render: (level) => (
    levels[level] ? <StatusBadge value={level}>{levels[level]}</StatusBadge> : '未分级'
  ) },
  { key: 'platform_linkage', label: '平台联动', render: (_, clue) => {
    const status = linkageStatus(clue)
    return status ? <StatusBadge value={linkageBadge(status)}>{linkageLabels[status] || status}</StatusBadge> : '未提供'
  } },
]

export function LaneChangeOutput({ event }) {
  const fact = { ...event, ...event.evidence }
  const hasResult = Boolean(fact.direction || fact.from_lane != null || fact.to_lane != null)
  const missingLane = !hasResult ? '无换道结果' : fact.lane_source === 'trajectory_inference' ? '待推断' : '未匹配'
  return <div aria-label='换道模型输出'><h4>换道识别结果</h4>
    <InfoRow label='换道方向' value={directions[fact.direction] || '未检出换道'} />
    <InfoRow label='换道前车道' value={fact.from_lane ?? missingLane} />
    <InfoRow label='换道后车道' value={fact.to_lane ?? missingLane} />
    {fact.lane_source === 'trajectory_inference' && <InfoRow label='推断置信度' value={Number.isFinite(fact.lane_inference_confidence) ? `${Math.round(fact.lane_inference_confidence * 100)}%` : '待评估'} />}
    {fact.lane_inference && <InfoRow label='支持轨迹（前 / 后）' value={`${fact.lane_inference.before?.support_tracks ?? '—'} / ${fact.lane_inference.after?.support_tracks ?? '—'}`} />}
    <InfoRow label='车道匹配质量' value={!hasResult ? '待识别换道过程' : fact.lane_match_quality === 'inferred' ? '轨迹推断（局部车道编号）' : fact.lane_match_quality === 'verified' ? '可信匹配' : fact.lane_source === 'trajectory_inference' ? '待积累稳定轨迹' : '缺少可信车道观测'} />
  </div>
}

function EnforcementTrajectoryPreview({ points, coordinateSystem }) {
  const segments = []
  let current = []
  for (const point of points) {
    if (hasCoordinates(point.coordinates)) current.push(point.coordinates)
    else if (current.length) { segments.push(current); current = [] }
  }
  if (current.length) segments.push(current)
  const all = segments.flat()
  if (!all.length) return null

  const xs = all.map(([x]) => x)
  const ys = all.map(([, y]) => y)
  const minX = Math.min(...xs)
  const minY = Math.min(...ys)
  const width = Math.max(...xs) - minX
  const height = Math.max(...ys) - minY
  const scale = Math.min(280 / (width || 1), 140 / (height || 1))
  const plotX = (x) => (300 - width * scale) / 2 + (x - minX) * scale
  const plotY = (y) => 80 + (y - minY - height / 2) * scale * (coordinateSystem === 'pixel' ? 1 : -1)
  return <svg className='enforcement-trajectory-preview' role='img' aria-label='执法轨迹' viewBox='0 0 300 160'>
    {segments.map((segment, index) => {
      const [endX, endY] = segment.at(-1)
      return <g key={index}>
        <polyline fill='none' stroke='currentColor' strokeWidth='2' points={segment.map(([x, y]) => `${plotX(x)},${plotY(y)}`).join(' ')} />
        <circle cx={plotX(endX)} cy={plotY(endY)} r='3' fill='currentColor' />
      </g>
    })}
  </svg>
}

export function EnforcementOutput({ clue }) {
  const { position, trajectory, alert_level: alertLevel, platform_linkage: linkage } = clue
  const status = linkageStatus(clue)
  const points = trajectory?.points || []
  return <>
    <div className='enforcement-output-facts'>
      <Panel title='检测输出'>
        <InfoRow label='位置' value={position?.location_name || '未提供位置名称'} />
        <InfoRow label='位置坐标' value={positionCoordinates(position)} />
        {position?.source_timestamp_sec != null && <InfoRow label='位置源时间' value={`${position.source_timestamp_sec} 秒`} />}
        <InfoRow label='告警等级' value={levels[alertLevel] || '未分级'} badge={levels[alertLevel] && alertLevel} />
      </Panel>
      <Panel title='平台联动信息'>
        <InfoRow label='联动状态' value={linkageLabels[status] || status || '未提供'} badge={linkageBadge(status)} />
        <InfoRow label='目标平台' value={linkage?.target_system || '未配置'} />
        <InfoRow label='来源事件' value={linkage?.source_event_id || clue.source_event_id || '—'} />
        <InfoRow label='平台事件' value={linkage?.event_id || clue.id || '—'} />
        <InfoRow label='外部回执' value={linkage?.external_event_id || '暂无回执'} />
        {linkage?.reason && <InfoRow label='联动说明' value={linkage.reason} />}
      </Panel>
    </div>
    <Panel title='轨迹坐标' className='enforcement-trajectory'>
      {points.length ? <>
        <details>
          <summary>查看逐点坐标 · {trajectorySummary(trajectory)}{trajectory.truncated ? ' · 快照已截断' : ''}</summary>
          <DataTable
            rows={points.map((point, index) => ({ ...point, id: index + 1 }))}
            columns={[
              { key: 'id', label: '点序' },
              { key: 'source_timestamp_sec', label: '源时间（秒）', render: (time) => time ?? '—' },
              { key: 'coordinates', label: coordinateAxes[trajectory.coordinate_system] || '坐标', render: coordinateText },
            ]}
          />
        </details>
        <EnforcementTrajectoryPreview points={points} coordinateSystem={trajectory.coordinate_system} />
      </> : <p className='muted'>尚无轨迹坐标</p>}
    </Panel>
  </>
}
