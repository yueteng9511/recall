import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { FolderPlus, Library as LibraryIcon } from 'lucide-react'
import { api } from '../api/client'
import { Button, Card, EmptyState, ErrorBanner, Field, inputClass, LoadingState, Modal, PageHeader, ProgressBar } from '../components/ui'
import { pct, useCourses } from '../components/shared'

export function CourseForm({ initial = {}, onDone, submitLabel = '建立課程' }) {
  const qc = useQueryClient()
  const [form, setForm] = useState({ name: initial.name ?? '', subject: initial.subject ?? '', description: initial.description ?? '' })
  const save = useMutation({
    mutationFn: () => (initial.id ? api.patch(`/api/courses/${initial.id}`, form) : api.post('/api/courses', form)),
    onSuccess: (course) => {
      qc.invalidateQueries({ queryKey: ['courses'] })
      qc.invalidateQueries({ queryKey: ['course', course.id] })
      onDone(course)
    },
  })
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate()
      }}
    >
      <Field label="課程名稱">
        <input className={inputClass} required maxLength={100} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="例如：高一生物" />
      </Field>
      <Field label="科目（選填）">
        <input className={inputClass} maxLength={50} value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} placeholder="例如：自然科學" />
      </Field>
      <Field label="說明（選填）">
        <textarea className={inputClass} rows={3} maxLength={1000} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
      </Field>
      <ErrorBanner error={save.error} />
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={() => onDone(null)}>
          取消
        </Button>
        <Button type="submit" loading={save.isPending} disabled={!form.name.trim()}>
          {submitLabel}
        </Button>
      </div>
    </form>
  )
}

export default function Library() {
  const { data: courses, isLoading, error } = useCourses()
  const [creating, setCreating] = useState(false)
  return (
    <>
      <PageHeader
        title="My Library"
        subtitle="管理課程與教材。上傳 PDF 或 TXT 後，AI 會整理出知識點並保留來源頁碼。"
        actions={
          <Button onClick={() => setCreating(true)}>
            <FolderPlus className="h-4 w-4" /> 新增課程
          </Button>
        }
      />
      <ErrorBanner error={error} />
      {isLoading ? (
        <LoadingState />
      ) : courses?.length === 0 ? (
        <EmptyState icon={LibraryIcon} title="還沒有課程" description="先建立一門課程，再把講義或筆記上傳進來。" action={<Button onClick={() => setCreating(true)}>建立第一門課程</Button>} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {courses?.map((c) => (
            <Link key={c.id} to={`/library/courses/${c.id}`}>
              <Card className="h-full transition hover:border-brand-500 hover:shadow">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-semibold text-slate-900">{c.name}</h3>
                  {c.subject && <span className="text-xs text-slate-500">{c.subject}</span>}
                </div>
                {c.description && <p className="mt-1 line-clamp-2 text-sm text-slate-500">{c.description}</p>}
                <div className="mt-4 flex gap-4 text-sm text-slate-600">
                  <span>{c.material_count} 份教材</span>
                  <span>{c.knowledge_point_count} 個知識點</span>
                </div>
                <div className="mt-3">
                  <div className="mb-1 flex justify-between text-xs text-slate-500">
                    <span>學習進度</span>
                    <span>{pct(c.progress)}</span>
                  </div>
                  <ProgressBar value={c.progress} />
                </div>
              </Card>
            </Link>
          ))}
        </div>
      )}
      <Modal open={creating} title="新增課程" onClose={() => setCreating(false)}>
        <CourseForm onDone={() => setCreating(false)} />
      </Modal>
    </>
  )
}
