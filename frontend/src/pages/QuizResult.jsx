import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { CheckCircle2, XCircle } from 'lucide-react'
import { api } from '../api/client'
import { Button, Card, ErrorBanner, LoadingState, PageHeader } from '../components/ui'
import { MasteryBadge, pct } from '../components/shared'

export default function QuizResult() {
  const id = Number(useParams().id)
  // Finishing is idempotent on the backend, so it is safe to call on every visit.
  const { data, isLoading, error } = useQuery({ queryKey: ['finish', id], queryFn: () => api.post(`/api/quiz-sessions/${id}/finish`), staleTime: Infinity })
  if (isLoading) return <LoadingState label="計算成績與安排複習中…" />
  if (error) return <ErrorBanner error={error} />
  return (
    <>
      <PageHeader title="測驗成績" subtitle={`作答 ${data.answered} / ${data.total} 題`} />
      <div className="grid gap-4 md:grid-cols-[240px_1fr]">
        <Card className="text-center">
          <p className="text-sm text-slate-500">得分率</p>
          <p className="mt-2 text-5xl font-semibold text-brand-700">{pct(data.score)}</p>
          <div className="mt-6 flex flex-col gap-2">
            <Link to={`/practice/sessions/${id}`}>
              <Button variant="secondary" className="w-full">
                回顧題目與解析
              </Button>
            </Link>
            <Link to="/practice">
              <Button className="w-full">再練一次</Button>
            </Link>
            <Link to="/analytics">
              <Button variant="ghost" className="w-full">
                查看學習分析
              </Button>
            </Link>
          </div>
        </Card>
        <Card>
          <h3 className="mb-3 font-semibold text-slate-900">各知識點表現與下次複習</h3>
          <div className="divide-y divide-slate-100">
            {data.knowledge_points.map((k) => (
              <div key={k.knowledge_point_id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
                {k.passed ? <CheckCircle2 className="h-5 w-5 text-emerald-500" /> : <XCircle className="h-5 w-5 text-red-500" />}
                <span className="font-medium text-slate-900">{k.name}</span>
                <MasteryBadge mastery={k.mastery} attempts={k.scores.length} />
                <span className="ml-auto text-slate-500">
                  複習盒 {k.box} · 下次複習 {k.due_date}
                </span>
              </div>
            ))}
          </div>
          <p className="mt-3 text-xs text-slate-500">答對的知識點升一盒、間隔拉長（1、2、4、7、15 天）；答錯回到第 1 盒，明天再複習。</p>
        </Card>
      </div>
    </>
  )
}
