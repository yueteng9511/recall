import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { RotateCcw } from 'lucide-react'
import { api } from '../api/client'
import { Badge, Button, Card, EmptyState, ErrorBanner, LoadingState, PageHeader } from '../components/ui'
import { MasteryBadge, pages } from '../components/shared'

function FlashCard({ kp }) {
  const [open, setOpen] = useState(false)
  return (
    <button onClick={() => setOpen(!open)} className="text-left">
      <Card className={`h-full transition hover:border-brand-500 ${open ? 'border-brand-500' : ''}`}>
        <div className="flex items-start justify-between gap-2">
          <span className="font-semibold text-slate-900">{kp.name}</span>
          <Badge tone="slate">盒 {kp.box}</Badge>
        </div>
        {open ? (
          <>
            <p className="mt-2 text-sm text-slate-700">{kp.summary}</p>
            <p className="mt-2 border-l-2 border-brand-500 pl-3 text-xs text-slate-500">「{kp.source_quote}」</p>
            <p className="mt-2 text-xs text-slate-400">
              {kp.material_title} · {pages(kp.page_start, kp.page_end)}
            </p>
          </>
        ) : (
          <p className="mt-2 text-sm text-slate-400">先回想這個知識點的內容，再點一下翻面確認。</p>
        )}
        <div className="mt-3">
          <MasteryBadge mastery={kp.mastery} attempts={kp.attempts} />
        </div>
      </Card>
    </button>
  )
}

export default function Review() {
  const nav = useNavigate()
  const { data, isLoading, error } = useQuery({ queryKey: ['review-today'], queryFn: () => api.get('/api/review/today') })
  const start = useMutation({
    mutationFn: (courseId) => api.post('/api/review/start', { course_id: courseId }),
    onSuccess: (s) => nav(`/practice/sessions/${s.id}`, { state: { notice: s.notice } }),
  })
  if (isLoading) return <LoadingState />
  if (error) return <ErrorBanner error={error} />
  return (
    <>
      <PageHeader title="Review" subtitle="依你的作答紀錄排程：答對的知識點間隔拉長（1、2、4、7、15 天），答錯的明天再複習。" />
      {data.total_due === 0 ? (
        <EmptyState
          icon={RotateCcw}
          title="今天沒有到期的複習"
          description="完成練習後，系統會自動安排每個知識點的下次複習日。"
          action={
            <Link to="/practice">
              <Button>去練習</Button>
            </Link>
          }
        />
      ) : (
        <>
          <Card className="mb-6">
            <p className="text-sm text-slate-500">今日待複習</p>
            <p className="mt-1 text-3xl font-semibold text-slate-900">{data.total_due} 個知識點</p>
            <div className="mt-4 flex flex-wrap gap-3">
              {data.by_course.map((c) => (
                <Button key={c.course_id} loading={start.isPending && start.variables === c.course_id} onClick={() => start.mutate(c.course_id)}>
                  開始複習「{c.course_name}」（{c.due}）
                </Button>
              ))}
            </div>
            {start.isPending && <p className="mt-2 text-sm text-slate-500">準備題目中；沒有現成題目的知識點會由 AI 補出題…</p>}
            <ErrorBanner error={start.error} className="mt-3" />
          </Card>
          <h2 className="mb-3 font-semibold text-slate-900">知識點卡片</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {data.knowledge_points.map((k) => (
              <FlashCard key={k.id} kp={k} />
            ))}
          </div>
        </>
      )}
    </>
  )
}
