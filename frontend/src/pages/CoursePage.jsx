import { useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, FileText, Pencil, Sparkles, Trash2, Upload, XCircle } from 'lucide-react'
import { api } from '../api/client'
import { Badge, Button, Card, EmptyState, ErrorBanner, Field, inputClass, LoadingState, Modal, PageHeader, ProgressBar } from '../components/ui'
import { MasteryBadge, pages, pct } from '../components/shared'
import { CourseForm } from './Library'

const STATUS = {
  pending: { label: '待分析', tone: 'slate' },
  processing: { label: '分析中', tone: 'brand' },
  ready: { label: '已完成', tone: 'green' },
  failed: { label: '分析失敗', tone: 'red' },
}

function UploadCard({ courseId }) {
  const qc = useQueryClient()
  const fileRef = useRef(null)
  const [file, setFile] = useState(null)
  const [title, setTitle] = useState('')
  const upload = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      fd.append('file', file)
      if (title.trim()) fd.append('title', title.trim())
      return api.upload(`/api/courses/${courseId}/materials`, fd)
    },
    onSuccess: () => {
      setFile(null)
      setTitle('')
      if (fileRef.current) fileRef.current.value = ''
      qc.invalidateQueries({ queryKey: ['materials', courseId] })
      qc.invalidateQueries({ queryKey: ['course', courseId] })
    },
  })
  return (
    <Card>
      <h3 className="mb-3 font-semibold text-slate-900">上傳教材</h3>
      <form
        className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
        onSubmit={(e) => {
          e.preventDefault()
          upload.mutate()
        }}
      >
        <Field label="檔案（PDF 或 TXT，文字版、50 頁內）">
          <input
            ref={fileRef}
            type="file"
            accept=".pdf,.txt"
            className="block w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-brand-50 file:px-3 file:py-2 file:text-sm file:font-medium file:text-brand-700"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </Field>
        <Field label="標題（選填，預設為檔名）">
          <input className={inputClass} value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Button type="submit" disabled={!file} loading={upload.isPending}>
          <Upload className="h-4 w-4" /> 上傳並解析
        </Button>
      </form>
      <ErrorBanner error={upload.error} className="mt-3" />
    </Card>
  )
}

function MaterialRow({ m, courseId }) {
  const qc = useQueryClient()
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ['materials', courseId] })
    qc.invalidateQueries({ queryKey: ['course', courseId] })
    qc.invalidateQueries({ queryKey: ['courses'] })
  }
  const analyze = useMutation({ mutationFn: () => api.post(`/api/materials/${m.id}/analyze`), onSuccess: refresh })
  const remove = useMutation({ mutationFn: () => api.del(`/api/materials/${m.id}`), onSuccess: refresh })
  const st = STATUS[m.status]
  return (
    <div className="py-4">
      <div className="flex flex-wrap items-center gap-3">
        <FileText className="h-5 w-5 text-slate-400" />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            {m.status === 'ready' ? (
              <Link to={`/library/materials/${m.id}`} className="font-medium text-slate-900 hover:text-brand-700">
                {m.title}
              </Link>
            ) : (
              <span className="font-medium text-slate-900">{m.title}</span>
            )}
            <Badge tone={st.tone}>{st.label}</Badge>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            {m.file_type.toUpperCase()} · {m.page_count ? `${m.page_count} 頁 · ` : ''}
            {m.char_count.toLocaleString()} 字 · {m.chunk_count} 段
            {m.knowledge_point_count > 0 && ` · ${m.knowledge_point_count} 個知識點`}
          </p>
        </div>
        <div className="flex gap-2">
          {m.status === 'pending' && (
            <Button onClick={() => analyze.mutate()} loading={analyze.isPending}>
              <Sparkles className="h-4 w-4" /> AI 分析
            </Button>
          )}
          {m.status === 'failed' && (
            <Button onClick={() => analyze.mutate()} loading={analyze.isPending}>
              <Sparkles className="h-4 w-4" /> {m.progress > 0 ? '繼續分析' : '重新分析'}
            </Button>
          )}
          {m.status === 'ready' && (
            <Link to={`/library/materials/${m.id}`}>
              <Button variant="secondary">查看知識點</Button>
            </Link>
          )}
          {m.status !== 'processing' && (
            <Button
              variant="ghost"
              title="刪除教材"
              loading={remove.isPending}
              onClick={() => window.confirm(`確定刪除「${m.title}」？相關知識點、題目與作答紀錄都會一併刪除。`) && remove.mutate()}
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          )}
        </div>
      </div>
      {m.status === 'processing' && (
        <div className="mt-3 pl-8">
          <div className="mb-1 flex justify-between text-xs text-slate-500">
            <span>AI 正在逐段整理知識點（免費額度有速率限制，遇到忙碌會自動等待重試，不需要重按）</span>
            <span>
              {m.progress} / {m.chunk_count}
            </span>
          </div>
          <ProgressBar value={m.chunk_count ? m.progress / m.chunk_count : 0} />
          {m.error_message && <p className="mt-1 text-xs text-amber-700">{m.error_message}</p>}
        </div>
      )}
      {m.status === 'failed' && m.error_message && (
        <p className="mt-2 flex items-start gap-1 pl-8 text-sm text-red-600">
          <XCircle className="mt-0.5 h-4 w-4 shrink-0" /> {m.error_message}
        </p>
      )}
      <ErrorBanner error={analyze.error || remove.error} className="mt-2 ml-8" />
    </div>
  )
}

function MaterialsTab({ courseId }) {
  const { data, isLoading, error } = useQuery({
    queryKey: ['materials', courseId],
    queryFn: () => api.get(`/api/courses/${courseId}/materials`),
    refetchInterval: (q) => (q.state.data?.some((m) => m.status === 'processing') ? 3000 : false),
  })
  return (
    <div className="space-y-4">
      <UploadCard courseId={courseId} />
      <ErrorBanner error={error} />
      {isLoading ? (
        <LoadingState />
      ) : data?.length === 0 ? (
        <EmptyState icon={FileText} title="這門課還沒有教材" description="上傳講義或筆記後，按「AI 分析」整理出知識點，就能開始練習。" />
      ) : (
        <Card className="divide-y divide-slate-100 py-1">
          {data?.map((m) => (
            <MaterialRow key={m.id} m={m} courseId={courseId} />
          ))}
        </Card>
      )}
    </div>
  )
}

function KnowledgeTab({ courseId }) {
  const { data, isLoading, error } = useQuery({ queryKey: ['kps', 'course', courseId], queryFn: () => api.get(`/api/courses/${courseId}/knowledge-points`) })
  if (isLoading) return <LoadingState />
  if (error) return <ErrorBanner error={error} />
  if (!data.length) return <EmptyState title="還沒有知識點" description="教材分析完成後，知識點會出現在這裡。" />
  return (
    <Card className="divide-y divide-slate-100 py-1">
      {data.map((k) => (
        <div key={k.id} className="flex items-start gap-3 py-3">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <span className="font-medium text-slate-900">{k.name}</span>
              <MasteryBadge mastery={k.mastery} attempts={k.attempts} />
            </div>
            <p className="mt-1 text-sm text-slate-600">{k.summary}</p>
            <p className="mt-1 text-xs text-slate-400">
              {k.material_title} · {pages(k.page_start, k.page_end)}
            </p>
          </div>
        </div>
      ))}
    </Card>
  )
}

function WrongTab({ courseId }) {
  const { data, isLoading, error } = useQuery({ queryKey: ['wrong', courseId], queryFn: () => api.get(`/api/courses/${courseId}/wrong-questions`) })
  if (isLoading) return <LoadingState />
  if (error) return <ErrorBanner error={error} />
  if (!data.length) return <EmptyState title="目前沒有錯題" description="答錯或部分答對的題目會列在這裡；之後答對就會自動移出。" />
  return (
    <div className="space-y-3">
      {data.map((w) => (
        <Card key={w.question_id}>
          <div className="mb-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <Badge tone="brand">{w.knowledge_point_name}</Badge>
            <span>{w.type === 'mcq' ? '選擇題' : '簡答題'}</span>
            <span>得分 {w.score}</span>
            <span>{new Date(w.answered_at).toLocaleString('zh-TW')}</span>
          </div>
          <p className="font-medium text-slate-900">{w.stem}</p>
          <div className="mt-3 grid gap-2 text-sm sm:grid-cols-2">
            <div className="rounded-lg bg-red-50 p-3 text-red-800">
              <div className="mb-1 text-xs font-medium">你的答案</div>
              {w.user_answer || '（未作答）'}
            </div>
            <div className="rounded-lg bg-emerald-50 p-3 text-emerald-800">
              <div className="mb-1 text-xs font-medium">{w.type === 'mcq' ? '正確答案' : '參考答案'}</div>
              {w.correct_answer}
            </div>
          </div>
        </Card>
      ))}
    </div>
  )
}

export default function CoursePage() {
  const courseId = Number(useParams().id)
  const nav = useNavigate()
  const qc = useQueryClient()
  const [tab, setTab] = useState('materials')
  const [editing, setEditing] = useState(false)
  const { data: course, isLoading, error } = useQuery({ queryKey: ['course', courseId], queryFn: () => api.get(`/api/courses/${courseId}`) })
  const remove = useMutation({
    mutationFn: () => api.del(`/api/courses/${courseId}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['courses'] })
      nav('/library')
    },
  })
  if (isLoading) return <LoadingState />
  if (error) return <ErrorBanner error={error} />
  const tabs = [
    ['materials', '教材'],
    ['knowledge', `知識點（${course.knowledge_point_count}）`],
    ['wrong', '錯題'],
  ]
  return (
    <>
      <Link to="/library" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-700">
        <ArrowLeft className="h-4 w-4" /> My Library
      </Link>
      <PageHeader
        title={course.name}
        subtitle={[course.subject, course.description].filter(Boolean).join(' · ') || null}
        actions={
          <>
            <Button variant="secondary" onClick={() => setEditing(true)}>
              <Pencil className="h-4 w-4" /> 編輯
            </Button>
            <Button variant="danger" loading={remove.isPending} onClick={() => window.confirm(`確定刪除課程「${course.name}」？所有教材、題目與作答紀錄都會刪除。`) && remove.mutate()}>
              <Trash2 className="h-4 w-4" /> 刪除
            </Button>
          </>
        }
      />
      <ErrorBanner error={remove.error} className="mb-4" />
      <div className="mb-4 grid gap-4 sm:grid-cols-3">
        <Card>
          <p className="text-sm text-slate-500">教材</p>
          <p className="mt-1 text-2xl font-semibold">{course.material_count}</p>
        </Card>
        <Card>
          <p className="text-sm text-slate-500">知識點（已練習 / 全部）</p>
          <p className="mt-1 text-2xl font-semibold">
            {course.assessed_count} / {course.knowledge_point_count}
          </p>
        </Card>
        <Card>
          <p className="text-sm text-slate-500">學習進度</p>
          <p className="mt-1 text-2xl font-semibold">{pct(course.progress)}</p>
          <div className="mt-2">
            <ProgressBar value={course.progress} />
          </div>
        </Card>
      </div>
      <div className="mb-4 flex gap-1 border-b border-slate-200">
        {tabs.map(([key, label]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${tab === key ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-500 hover:text-slate-700'}`}
          >
            {label}
          </button>
        ))}
        {course.knowledge_point_count > 0 && (
          <Link to={`/practice?course=${courseId}`} className="ml-auto self-center">
            <Button variant="secondary">開始練習</Button>
          </Link>
        )}
      </div>
      {tab === 'materials' && <MaterialsTab courseId={courseId} />}
      {tab === 'knowledge' && <KnowledgeTab courseId={courseId} />}
      {tab === 'wrong' && <WrongTab courseId={courseId} />}
      <Modal open={editing} title="編輯課程" onClose={() => setEditing(false)}>
        <CourseForm initial={course} submitLabel="儲存" onDone={() => setEditing(false)} />
      </Modal>
    </>
  )
}
