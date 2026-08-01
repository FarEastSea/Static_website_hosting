import { CircleAlert, RotateCcw } from 'lucide-react'

import { Button } from './ui/button'

export function ErrorView({ message, retry }: { message?: string; retry?: () => void }) {
  return (
    <div className="flex min-h-64 flex-col items-center justify-center text-center">
      <CircleAlert className="mb-3 size-7 text-red-400" />
      <h2 className="font-medium">加载失败</h2>
      <p className="mt-1 text-sm text-zinc-500">{message ?? '请稍后重试'}</p>
      {retry && (
        <Button variant="outline" className="mt-4" onClick={retry}>
          <RotateCcw />
          重新加载
        </Button>
      )}
    </div>
  )
}
