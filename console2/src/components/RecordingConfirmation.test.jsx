import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { useRecordingConfirmation } from './RecordingConfirmation'

function StartRecording({ send }) {
  const confirmation = useRecordingConfirmation()
  return <>
    <button type='button' onClick={() => confirmation.run(send)}>启动</button>
    {confirmation.dialog}
  </>
}

describe('offline recording confirmation', () => {
  it('leaves a cancelled attempt untouched and retries only on explicit confirmation', async () => {
    const prototype = HTMLDialogElement.prototype
    const original = Object.getOwnPropertyDescriptor(prototype, 'showModal')
    Object.defineProperty(prototype, 'showModal', {
      configurable: true,
      value() { this.setAttribute('open', '') },
    })
    const send = vi.fn((token) => token
      ? Promise.resolve({ id: 'MSN-NEW' })
      : Promise.reject({ response: { status: 409, data: { detail: {
        code: 'recording_confirmation_required',
        confirmation_token: 'test-token',
        previous_mission_id: 'MSN-OLD',
        previous_status: 'completed',
        previous_mission_ids: ['MSN-OLD', 'MSN-OLDER'],
        unverified_history_count: 3,
      } } } }))
    try {
      render(<StartRecording send={send} />)
      fireEvent.click(screen.getByRole('button', { name: '启动' }))
      expect(await screen.findByRole('dialog')).toBeInTheDocument()
      expect(screen.getByRole('dialog')).toHaveTextContent('清空 2 轮已核实为同一视频')
      expect(screen.getByRole('dialog')).toHaveTextContent('3 轮历史任务的原视频身份待核实')
      fireEvent.click(screen.getByRole('button', { name: '取消' }))
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
      expect(send).toHaveBeenCalledTimes(1)

      fireEvent.click(screen.getByRole('button', { name: '启动' }))
      fireEvent.click(await screen.findByRole('button', { name: '清空旧结果并重新检测' }))
      await waitFor(() => expect(send).toHaveBeenLastCalledWith('test-token'))
      expect(send).toHaveBeenCalledTimes(3)
    } finally {
      if (original) Object.defineProperty(prototype, 'showModal', original)
      else delete prototype.showModal
    }
  })
})
