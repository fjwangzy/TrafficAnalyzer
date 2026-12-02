import { useEffect, useRef, useState } from 'react'

export function useRecordingConfirmation() {
  const [pending, setPending] = useState(null)
  const decision = useRef(null)
  useEffect(() => () => decision.current?.(false), [])

  async function run(send) {
    try {
      return await send()
    } catch (error) {
      const detail = error.response?.data?.detail
      if (error.response?.status !== 409 || detail?.code !== 'recording_confirmation_required' || !detail.confirmation_token) throw error
      if (decision.current) throw error
      const confirmed = await new Promise((resolve) => {
        decision.current = resolve
        setPending(detail)
      })
      if (!confirmed) return null
      return send(detail.confirmation_token)
    }
  }

  function close(confirmed) {
    decision.current?.(confirmed)
    decision.current = null
    setPending(null)
  }

  return { run, dialog: pending && <RecordingConfirmation detail={pending} onClose={close} /> }
}

function RecordingConfirmation({ detail, onClose }) {
  const dialog = useRef(null)
  useEffect(() => {
    dialog.current.showModal()
  }, [])

  return <dialog className='modal-card' ref={dialog} aria-labelledby='recording-confirmation-title' onCancel={(event) => { event.preventDefault(); onClose(false) }}>
    <header><strong id='recording-confirmation-title'>重新检测此视频？</strong></header>
    <p>上次任务 {detail.previous_mission_id}（{detail.previous_status}）</p>
    {detail.previous_started_at && <p>上次启动时间 {new Date(detail.previous_started_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })}</p>}
    <p>确认后会清空 {detail.previous_mission_ids?.length || 1} 轮已核实为同一视频的旧检测结果。即使新任务启动失败或停止，旧结果也不会恢复。人工复核与证据仍可追溯。</p>
    {detail.unverified_history_count > 0 && <p>另有 {detail.unverified_history_count} 轮历史任务的原视频身份待核实，本次保留。</p>}
    <footer>
      <button className='secondary-button' type='button' autoFocus onClick={() => onClose(false)}>取消</button>
      <button className='danger-button' type='button' onClick={() => onClose(true)}>清空旧结果并重新检测</button>
    </footer>
  </dialog>
}
