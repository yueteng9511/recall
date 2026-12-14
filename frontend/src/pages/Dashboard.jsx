import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, BookOpen, Brain, RotateCcw } from 'lucide-react'
import { api } from '../api/client'
import { Button, Card, EmptyState, ErrorBanner, LoadingState, PageHeader, ProgressBar } from '../components/ui'
import { MasteryBadge, pct } from '../components/shared'
import { AttemptsChart } from '../components/charts'

export default function Dashboard() {
  const { data, isLoading, error } = useQuery({ queryKey: ['dashboard'], queryFn: () => api.get('/api/dashboard'), refetchOnMount: 'always' })
  if (isLoading) return <LoadingState />
  if (error) return <ErrorBanner error={error} />
  const week = data.last7.reduce((n, d) => n + d.attempts, 0)
  return (
    <>
      <PageHeader title="Dashboard" subtitle={new Date().toLocaleDateString('zh-TW', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' })} />
      {!data.llm_configured && (
        <div className="mb-4 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          尚未設定 LLM API Key：教材分析、出題、簡答評分與 AI Tutor 需要在 backend/.env 設定 GEMINI_API_KEY 或 GROQ_API_KEY 後重新啟動後端。
        </div>
      )}
      {data.courses.length === 0 ? (
        <EmptyState
          icon={BookOpen}
          title="歡迎使用 Recall"
          description="第一步：建立課程並上傳講義（PDF/TXT），AI 會整理知識點、出題，並依你的作答安排複習。"
          action={
            <Link to="/library">
              <Button>建立第一門課程</Button>
            </Link>
          }
        />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 md:grid-cols-3">
            <Card>
              <div className="flex items-center gap-2 text-sm text-slate-500">
                <RotateCcw className="h-4 w-4" /> 今日待複習
              </div>
              <p className="mt-1 text-3xl font-semibold text-slate-900">{data.due_today}</p>
              <p className="text-xs text-slate-500">個知識點</p>
              <Link to="/review" className="mt-3 block">
                <Button className="w-full" disabled={!data.due_today}>
                  {data.due_today ? '開始複習' : '今天沒有到期複習'}
                </Button>
              </Link>
            </Card>
            <Card>
              <div className="flex items-center gap-2 text-sm text-slate-500">
                <Brain className="h-4 w-4" /> 尚未練習的知識點
              </div>
              <p className="mt-1 text-3xl font-semibold text-slate-900">{data.unpracticed}</p>
              <p className="text-xs text-slate-500">個知識點</p>
              <Link to="/practice" className="mt-3 block">
                <Button variant="secondary" className="w-full" disabled={!data.unpracticed}>
                  去練習
                </Button>
              </Link>
            </Card>
            <Card>
              <p className="text-sm text-slate-500">近 7 天作答</p>
              <p className="mt-1 text-3xl font-semibold text-slate-900">{week}</p>
              <p className="text-xs text-slate-500">題</p>
            </Card>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <h3 className="mb-3 font-semibold text-slate-900">課程進度</h3>
              <div className="space-y-4">
                {data.courses.map((c) => (
                  <Link key={c.id} to={`/library/courses/${c.id}`} className="block">
                    <div className="mb-1 flex justify-between text-sm">
                      <span className="font-medium text-slate-800">{c.name}</span>
                      <span className="text-slate-500">
                        {c.assessed_count}/{c.knowledge_point_count} 知識點 · {pct(c.progress)}
                      </span>
                    </div>
                    <ProgressBar value={c.progress} />
                  </Link>
                ))}
              </div>
            </Card>
            <Card>
              <h3 className="mb-3 font-semibold text-slate-900">近 7 天作答量</h3>
              {week ? <AttemptsChart data={data.last7} height={180} /> : <p className="py-10 text-center text-sm text-slate-500">這週還沒有作答紀錄。</p>}
            </Card>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <h3 className="mb-3 font-semibold text-slate-900">目前弱點</h3>
              {data.weak.length === 0 ? (
                <p className="text-sm text-slate-500">還沒有弱點知識點（每個知識點作答 2 次以上才會評估）。</p>
              ) : (
                <div className="divide-y divide-slate-100">
                  {data.weak.map((k) => (
                    <div key={k.id} className="flex items-center justify-between py-2 text-sm">
                      <span className="text-slate-800">{k.name}</span>
                      <MasteryBadge mastery={k.mastery} />
                    </div>
                  ))}
                </div>
              )}
            </Card>
            <Card>
              <h3 className="mb-3 font-semibold text-slate-900">最近完成的測驗</h3>
              {data.recent_sessions.length === 0 ? (
                <p className="text-sm text-slate-500">還沒有完成的測驗。</p>
              ) : (
                <div className="divide-y divide-slate-100">
                  {data.recent_sessions.map((s) => (
                    <Link key={s.id} to={`/practice/sessions/${s.id}/result`} className="flex items-center justify-between py-2 text-sm hover:text-brand-700">
                      <span>
                        {s.course_name} · {s.mode === 'review' ? '複習' : '練習'}
                      </span>
                      <span className="text-slate-500">
                        {pct(s.score)} · {new Date(s.finished_at).toLocaleDateString('zh-TW')}
                      </span>
                    </Link>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
    </>
  )
}
