import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { expect, test } from 'vitest'

import { LoginPage } from '@/pages/login-page'

function renderLogin() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

test('登录表单在提交前显示必填校验', async () => {
  const user = userEvent.setup()
  renderLogin()
  await user.click(screen.getByRole('button', { name: /^登录$/ }))
  expect(await screen.findByText('请输入用户名')).toBeInTheDocument()
  expect(screen.getByText('请输入密码')).toBeInTheDocument()
})

test('键盘可以在登录字段间移动', async () => {
  const user = userEvent.setup()
  renderLogin()
  const username = screen.getByLabelText('用户名')
  const password = screen.getByLabelText('密码')
  username.focus()
  await user.tab()
  expect(password).toHaveFocus()
})
