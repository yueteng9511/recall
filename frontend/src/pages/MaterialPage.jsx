import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { api } from '../api/client'
import { Badge, Button, Card, EmptyState, ErrorBanner, LoadingState, PageHeader } from '../components/ui'
import { MasteryBadge, pages } from '../components/shared'

const IMPORTANCE = { 1: ['補充', 'slate'], 2: ['重點', 'brand'], 3: ['核心', 'yellow'] }

export default function MaterialPage() {
  const id = Number(useParams().id)
  const [view, setView] = useState('kps')
  const [selected, setSelected] = useState(null)
  const material = useQuery({ queryKey: ['material', id], queryFn: () => api.get(`/api/materials/${id}`) })
  const kps = useQuery({ queryKey: ['kps', 'material', id], queryFn: () => api.get(`/api/materials/${id}/knowledge-points`) })
  const chunks = useQuery({ queryKey: ['chunks', id], queryFn: () => api.get(`/api/materials/${id}/chunks`), enabled: view === 'text' || selected != null })
  if (material.isLoading) return <LoadingState />
  if (material.error) return <ErrorBanner error={material.error} />
  const m = material.data
  const chunkById = Object.fromEntries((chunks.data ?? []).map((c) => [c.id, c]))
  return (
    <>
      <Link to={`/library/courses/${m.course_id}`} className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-700">
        <ArrowLeft className="h-4 w-4" /> 回到課程
      </Link>
      <PageHeader
        title={m.title}
        subtitle={`${m.file_type.toUpperCase()} · ${m.page_count ? `${m.page_count} 頁 · ` : ''}${m.char_count.toLocaleString()} 字 · ${m.knowledge_point_count} 個知識點`}
        actions={
          <Link to={`/practice?course=${m.course_id}&material=${m.id}`}>
            <Button disabled={!m.knowledge_point_count}>練習這份教材</Button>
          </Link>
        }
      />
      <div className="mb-4 flex gap-2">
        <Button variant={view === 'kps' ? 'primary' : 'secondary'} onClick={() => setView('kps')}>
          知識點
        </Button>
        <Button variant={view === 'text' ? 'primary' : 'secondary'} onClick={() => setView('text')}>
          原文
        </Button>
      </div>
      {view === 'kps' &&
        (kps.isLoading ? (
          <LoadingState />
        ) : kps.error ? (
          <ErrorBanner error={kps.error} />
        ) : !kps.data.length ? (
          <EmptyState title="這份教材還沒有知識點" description="回到課程頁按「AI 分析」。" />
        ) : (
          <div className="space-y-3">
            {kps.data.map((k) => {
              const [label, tone] = IMPORTANCE[k.importance]
              const open = selected === k.id
              return (
                <Card key={k.id}>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-semibold text-slate-900">{k.name}</h3>
                    <Badge tone={tone}>{label}</Badge>
                    <MasteryBadge mastery={k.mastery} attempts={k.attempts} />
                    <span className="ml-auto text-xs text-slate-400">{pages(k.page_start, k.page_end)}</span>
                  </div>
                  <p className="mt-2 text-sm text-slate-700">{k.summary}</p>
                  <p className="mt-2 border-l-2 border-brand-500 pl-3 text-sm text-slate-500">「{k.source_quote}」</p>
                  <button className="mt-2 text-xs text-brand-700 hover:underline" onClick={() => setSelected(open ? null : k.id)}>
                    {open ? '收合原文段落' : '查看原文段落'}
                  </button>
                  {open && <p className="mt-2 whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-slate-600">{chunkById[k.source_chunk_id]?.text ?? '載入中…'}</p>}
                </Card>
              )
            })}
          </div>
        ))}
      {view === 'text' &&
        (chunks.isLoading ? (
          <LoadingState />
        ) : (
          <div className="space-y-3">
            {chunks.data?.map((c) => (
              <Card key={c.id}>
                <p className="mb-2 text-xs text-slate-400">
                  段落 {c.seq + 1} · {pages(c.page_start, c.page_end)}
                </p>
                <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-700">{c.text}</p>
              </Card>
            ))}
          </div>
        ))}
    </>
  )
}
