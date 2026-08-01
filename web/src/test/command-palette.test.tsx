import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, test, vi } from 'vitest'

import { CommandPalette } from '@/components/command-palette'

test('命令面板可搜索并通过键盘关闭', async () => {
  const user = userEvent.setup()
  const onOpenChange = vi.fn()
  render(
    <MemoryRouter>
      <CommandPalette open onOpenChange={onOpenChange} />
    </MemoryRouter>,
  )
  await user.type(screen.getByLabelText('搜索命令'), '回收')
  expect(screen.getByRole('button', { name: /打开回收站/ })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /前往概览/ })).not.toBeInTheDocument()
  await user.keyboard('{Escape}')
  expect(onOpenChange).toHaveBeenCalledWith(false)
})
