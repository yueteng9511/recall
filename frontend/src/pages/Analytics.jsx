import { Link } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { BarChart3, Lightbulb } from 'lucide-react'
import { api } from '../api/client'
import { Button, Card, EmptyState, ErrorBanner, LoadingState, PageHeader } from '../components/ui'
import { CourseSelect, LEVELS, MasteryBadge, pct, useCourseSelection, useCourses } from '../components/shared'
import { AccuracyChart, AttemptsChart, MasteryChart } from '../components/charts'

function Stat({ label, value, hint }) {
  return (
    <Card>
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-slate-900">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-400">{hint}</p>}
    </Card>
  )
}

function Advice({ courseId }) {
  const advice = useMutation({ mutationFn: () => api.post(`/api/courses/${courseId}/analytics/advice`) })
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-3">
        <Lightbulb className="h-5 w-5 text-amber-500" />
        <h3 className="font-semibold text-slate-900">AI 學習建議</h3>
        <Button variant="secondary" className="ml-auto" loading={advice.isPending} onClick={() => advice.mutate()}>
          {advice.data ? '重新產生' : '產生建議'}
        </Button>
      </div>
      <p className="mt-1 text-xs text-slate-500">建議只根據下方由作答紀錄算出的掌握度與錯題撰寫，AI 不會更動任何分數。</p>
      <ErrorBanner error={advice.error} className="mt-3" />
      {advice.data && (
        <div className="mt-4 space-y-3">
          <p className="text-xs text-slate-500">依據：{advice.data.based_on}</p>
          {advice.data.items.map((i) => (
            <div key={i.knowledge_point_id} className="rounded-lg bg-slate-50 p-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-slate-900">{i.title}</span>
                <span className="text-xs text-slate-500">{i.knowledge_point_name}</span>
                <MasteryBadge mastery={i.mastery} />
              </div>
              <p className="mt-1 text-sm text-slate-700">{i.advice}</p>
            </div>
          ))}
          {advice.data.uncertain && <p className="text-xs text-amber-700">AI 註記：{advice.data.uncertain}</p>}
        </div>
      )}
    </Card>
  )
}

export default function Analytics() {
  const { data: courses, isLoading } = useCourses()
  const [courseId, select] = useCourseSelection(courses)
  const { data, error, isLoading: loading } = useQuery({
    queryKey: ['analytics', courseId],
    queryFn: () => api.get(`/api/courses/${courseId}/analytics`),
    enabled: !!courseId,
  })
  if (isLoading) return <LoadingState />
  if (!courses?.length)
    return (
      <>
        <PageHeader title="Analytics" />
        <EmptyState icon={BarChart3} title="還沒有學習資料" description="建立課程並完成練習後，這裡會顯示你的學習表現。" action={<Link to="/library"><Button>前往 My Library</Button></Link>} />
      </>
    )
  const assessed = data?.knowledge_points.filter((k) => k.mastery != null).sort((a, b) => a.mastery - b.mastery) ?? []
  return (
    <>
      <PageHeader title="Analytics" subtitle="所有數字都由你的實際作答紀錄計算：每個知識點取最近 5 次作答，越新的權重越高；作答少於 2 次不評估。" actions={<CourseSelect courses={courses} value={courseId} onChange={select} />} />
      <ErrorBanner error={error} />
      {loading || !data ? (
        <LoadingState />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="總作答題數" value={data.total_attempts} />
            <Stat label="整體得分率" value={pct(data.accuracy)} />
            <Stat label="已評估知識點" value={`${data.knowledge_point_count - data.level_counts.unassessed} / ${data.knowledge_point_count}`} />
            <Stat label="弱點知識點" value={data.level_counts.weak} hint="掌握度低於 60%" />
          </div>
          {data.total_attempts === 0 ? (
            <EmptyState title="這門課還沒有作答紀錄" description="完成一次練習後就會出現圖表。" action={<Link to="/practice"><Button>開始練習</Button></Link>} />
          ) : (
            <>
              <div className="grid gap-4 lg:grid-cols-2">
                <Card>
                  <h3 className="mb-3 font-semibold text-slate-900">每日得分率（近 14 天）</h3>
                  <AccuracyChart data={data.trend} />
                </Card>
                <Card>
                  <h3 className="mb-3 font-semibold text-slate-900">每日作答題數（近 14 天）</h3>
                  <AttemptsChart data={data.trend} />
                </Card>
              </div>
              <Card>
                <div className="mb-3 flex flex-wrap items-center gap-3">
                  <h3 className="font-semibold text-slate-900">知識點掌握度</h3>
                  <div className="flex gap-3 text-xs text-slate-500">
                    {Object.entries(LEVELS).map(([k, v]) => (
                      <span key={k}>
                        {v.label} {data.level_counts[k]}
                      </span>
                    ))}
                  </div>
                </div>
                {assessed.length ? <MasteryChart kps={assessed} /> : <p className="text-sm text-slate-500">還沒有知識點達到 2 次作答，暫不評估掌握度。</p>}
              </Card>
              <Card>
                <h3 className="mb-3 font-semibold text-slate-900">弱點清單</h3>
                {data.weak.length === 0 ? (
                  <p className="text-sm text-slate-500">目前沒有弱點知識點。</p>
                ) : (
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
                        <th className="py-2">知識點</th>
                        <th>教材</th>
                        <th className="text-right">作答次數</th>
                        <th className="text-right">掌握度</th>
                        <th className="text-right">下次複習</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.weak.map((k) => (
                        <tr key={k.id} className="border-b border-slate-100">
                          <td className="py-2 font-medium text-slate-900">{k.name}</td>
                          <td className="text-slate-500">{k.material_title}</td>
                          <td className="text-right">{k.attempts}</td>
                          <td className="text-right">{pct(k.mastery)}</td>
                          <td className="text-right text-slate-500">{k.due_date ?? '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </Card>
              <Advice key={courseId} courseId={courseId} />
            </>
          )}
        </div>
      )}
    </>
  )
}
