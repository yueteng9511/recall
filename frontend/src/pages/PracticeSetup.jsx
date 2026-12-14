import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Brain } from 'lucide-react'
import { api } from '../api/client'
import { Button, Card, EmptyState, ErrorBanner, Field, inputClass, LoadingState, PageHeader } from '../components/ui'
import { CourseSelect, useCourseSelection, useCourses } from '../components/shared'

export default function PracticeSetup() {
  const nav = useNavigate()
  const [params] = useSearchParams()
  const { data: courses, isLoading } = useCourses()
  const [storedId, selectCourse] = useCourseSelection(courses)
  const courseId = Number(params.get('course')) || storedId
  const [materialId, setMaterialId] = useState(params.get('material') ?? '')
  const [count, setCount] = useState(5)
  const [types, setTypes] = useState({ mcq: true, short: true })
  const materials = useQuery({
    queryKey: ['materials', courseId],
    queryFn: () => api.get(`/api/courses/${courseId}/materials`),
    enabled: !!courseId,
  })
  const ready = (materials.data ?? []).filter((m) => m.status === 'ready')
  const start = useMutation({
    mutationFn: () =>
      api.post('/api/practice/generate', {
        course_id: courseId,
        material_id: materialId ? Number(materialId) : null,
        count,
        types: Object.keys(types).filter((t) => types[t]),
      }),
    onSuccess: (s) => nav(`/practice/sessions/${s.id}`, { state: { notice: s.notice } }),
  })

  if (isLoading) return <LoadingState />
  if (!courses?.length)
    return (
      <>
        <PageHeader title="Practice" />
        <EmptyState icon={Brain} title="還沒有課程" description="先到 My Library 建立課程並上傳教材。" action={<Link to="/library"><Button>前往 My Library</Button></Link>} />
      </>
    )
  return (
    <>
      <PageHeader title="Practice" subtitle="AI 會優先針對你的弱點與尚未練習的知識點出題；弱點出基礎題，掌握度高的出進階題。" />
      <Card className="max-w-2xl">
        <form
          className="space-y-5"
          onSubmit={(e) => {
            e.preventDefault()
            start.mutate()
          }}
        >
          <Field label="課程">
            <CourseSelect
              courses={courses}
              value={courseId}
              onChange={(id) => {
                selectCourse(id)
                setMaterialId('')
                nav('/practice', { replace: true })
              }}
            />
          </Field>
          <Field label="範圍">
            <select className={`${inputClass} w-full`} value={materialId} onChange={(e) => setMaterialId(e.target.value)}>
              <option value="">整門課</option>
              {ready.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.title}（{m.knowledge_point_count} 個知識點）
                </option>
              ))}
            </select>
          </Field>
          {materials.isSuccess && ready.length === 0 && (
            <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
              這門課還沒有分析完成的教材。請先到{' '}
              <Link className="underline" to={`/library/courses/${courseId}`}>
                課程頁
              </Link>{' '}
              上傳並分析教材。
            </p>
          )}
          <Field label={`題數：${count}`} hint="每題對應一個知識點；知識點少於題數時會自動減少。">
            <input type="range" min={1} max={10} value={count} onChange={(e) => setCount(Number(e.target.value))} className="w-full accent-brand-600" />
          </Field>
          <fieldset>
            <legend className="mb-2 text-sm font-medium text-slate-700">題型</legend>
            <div className="flex gap-4 text-sm">
              {[
                ['mcq', '選擇題（自動批改）'],
                ['short', '簡答題（AI 評分）'],
              ].map(([k, label]) => (
                <label key={k} className="flex items-center gap-2">
                  <input type="checkbox" className="accent-brand-600" checked={types[k]} onChange={(e) => setTypes({ ...types, [k]: e.target.checked })} />
                  {label}
                </label>
              ))}
            </div>
          </fieldset>
          <ErrorBanner error={start.error} />
          <div className="flex items-center gap-3">
            <Button type="submit" loading={start.isPending} disabled={!ready.length || (!types.mcq && !types.short)}>
              <Brain className="h-4 w-4" /> 產生測驗
            </Button>
            {start.isPending && <span className="text-sm text-slate-500">AI 出題並檢查題目中，約需 10–40 秒…</span>}
          </div>
        </form>
      </Card>
    </>
  )
}
