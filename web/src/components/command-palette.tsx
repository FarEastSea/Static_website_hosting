import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { cn } from '@/lib/utils'
import { Activity, Archive, FileUp, Home, Search, Settings, Users, Webhook } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router'

const commands = [
  { label: '前往概览', path: '/', icon: Home },
  { label: '查看站点', path: '/sites', icon: Webhook },
  { label: '发布新站点', path: '/publish', icon: FileUp },
  { label: '打开回收站', path: '/recycle', icon: Archive },
  { label: '成员管理', path: '/users', icon: Users },
  { label: '查看审计日志', path: '/audit', icon: Activity },
  { label: '个人设置', path: '/profile', icon: Settings },
]

export function CommandPalette({
  open,
  onOpenChange,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const [query, setQuery] = useState('')
  const [activeIndex, setActiveIndex] = useState(0)
  const navigate = useNavigate()
  const filtered = useMemo(
    () => commands.filter((command) => command.label.toLowerCase().includes(query.toLowerCase())),
    [query],
  )
  function choose(path: string) {
    navigate(path)
    onOpenChange(false)
  }
  return (
    <Dialog
      open={open}
      onOpenChange={(value) => {
        if (!value) setQuery('')
        if (!value) setActiveIndex(0)
        onOpenChange(value)
      }}
    >
      <DialogContent className="top-[22%] max-w-xl p-2">
        <DialogTitle className="sr-only">命令面板</DialogTitle>
        <div className="relative">
          <Search className="absolute left-3 top-2.5 size-4 text-zinc-500" />
          <Input
            autoFocus
            aria-label="搜索命令"
            className="border-0 bg-transparent pl-9 shadow-none"
            placeholder="搜索页面或操作…"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value)
              setActiveIndex(0)
            }}
            onKeyDown={(event) => {
              if (event.key === 'ArrowDown') {
                event.preventDefault()
                setActiveIndex((value) => Math.min(value + 1, filtered.length - 1))
              }
              if (event.key === 'ArrowUp') {
                event.preventDefault()
                setActiveIndex((value) => Math.max(value - 1, 0))
              }
              if (event.key === 'Enter' && filtered[activeIndex]) {
                event.preventDefault()
                choose(filtered[activeIndex].path)
              }
            }}
          />
        </div>
        <div className="mt-1 max-h-72 overflow-auto border-t border-zinc-800 p-1">
          {filtered.map((command, index) => (
            <button
              key={command.path}
              className={cn(
                'flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm text-zinc-300 hover:bg-zinc-800 hover:text-white',
                index === activeIndex && 'bg-zinc-800 text-white',
              )}
              onClick={() => choose(command.path)}
              onMouseEnter={() => setActiveIndex(index)}
            >
              <command.icon className="size-4 text-zinc-500" />
              {command.label}
            </button>
          ))}
          {!filtered.length && (
            <p className="p-6 text-center text-sm text-zinc-500">没有匹配的命令</p>
          )}
        </div>
        <div className="flex items-center justify-between border-t border-zinc-800 px-3 pt-2 text-[11px] text-zinc-600">
          <span>↑↓ 选择 · Enter 打开</span>
          <span>Esc 关闭</span>
        </div>
      </DialogContent>
    </Dialog>
  )
}
