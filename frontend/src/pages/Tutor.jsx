import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { MessageCircle, Send, Trash2 } from 'lucide-react'
import { api } from '../api/client'
import { Badge, Button, Card, EmptyState, ErrorBanner, inputClass, LoadingState, PageHeader } from '../components/ui'
import { CourseSelect, SourceCitation, useCourseSelection, useCourses } from '../components/shared'

function Message({ m }) {
  const mine = m.role === 'user'
  return (
    <div className={`flex ${mine ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm ${mine ? 'bg-brand-600 text-white' : 'border border-slate-200 bg-white text-slate-800'}`}>
        <p className="whitespace-pre-wrap leading-relaxed">{m.content}</p>
        {m.uncertain && (
          <div className="mt-2">
            <Badge tone="yellow">AI 不確定：{m.uncertain}</Badge>
          </div>
        )}
        {m.citations?.length > 0 && (
          <div className="mt-3 space-y-2">
            <p className="text-xs font-medium text-slate-500">引用的教材段落</p>
            {m.citations.map((c) => (
              <div key={c.chunk_id}>
                <span className="text-xs text-slate-400">[{c.chunk_id}]</span>
                <SourceCitation source={{ ...c, quote: null }} />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

export default function Tutor() {
  const qc = useQueryClient()
  const { data: courses, isLoading } = useCourses()
  const [courseId, select] = useCourseSelection(courses)
  const [text, setText] = useState('')
  const bottom = useRef(null)
  const key = ['tutor', courseId]
  const { data: messages, error } = useQuery({ queryKey: key, queryFn: () => api.get(`/api/courses/${courseId}/tutor/messages`), enabled: !!courseId })
  const ask = useMutation({
    mutationFn: (question) => api.post(`/api/courses/${courseId}/tutor/messages`, { question }),
    onSuccess: (pair) => {
      qc.setQueryData(key, (old = []) => [...old, ...pair])
      setText('')
    },
  })
  const clear = useMutation({ mutationFn: () => api.del(`/api/courses/${courseId}/tutor/messages`), onSuccess: () => qc.setQueryData(key, []) })
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages?.length, ask.isPending])

  if (isLoading) return <LoadingState />
  if (!courses?.length)
    return (
      <>
        <PageHeader title="AI Tutor" />
        <EmptyState icon={MessageCircle} title="還沒有課程" description="AI Tutor 只根據你上傳的教材回答，請先建立課程並上傳教材。" action={<Link to="/library"><Button>前往 My Library</Button></Link>} />
      </>
    )
  return (
    <>
      <PageHeader
        title="AI Tutor"
        subtitle="只根據這門課的教材回答，並標示引用的段落；教材沒有的內容會直接告訴你。"
        actions={
          <>
            <CourseSelect courses={courses} value={courseId} onChange={select} />
            <Button variant="ghost" title="清除對話" disabled={!messages?.length} loading={clear.isPending} onClick={() => window.confirm('清除這門課的對話紀錄？') && clear.mutate()}>
              <Trash2 className="h-4 w-4" />
            </Button>
          </>
        }
      />
      <ErrorBanner error={error} />
      <Card className="flex h-[calc(100vh-220px)] min-h-[420px] flex-col p-0">
        <div className="flex-1 space-y-4 overflow-y-auto bg-slate-50 p-5">
          {messages?.length === 0 && !ask.isPending && (
            <p className="py-16 text-center text-sm text-slate-500">試著問：「這一章的重點是什麼？」或「OO 和 XX 有什麼不同？」</p>
          )}
          {messages?.map((m) => (
            <Message key={m.id} m={m} />
          ))}
          {ask.isPending && (
            <>
              <Message m={{ role: 'user', content: ask.variables }} />
              <p className="text-sm text-slate-500">正在查找教材並作答…</p>
            </>
          )}
          <div ref={bottom} />
        </div>
        <form
          className="flex gap-2 border-t border-slate-200 p-4"
          onSubmit={(e) => {
            e.preventDefault()
            if (text.trim()) ask.mutate(text.trim())
          }}
        >
          <input className={inputClass} value={text} maxLength={1000} placeholder="輸入問題…" onChange={(e) => setText(e.target.value)} disabled={ask.isPending} />
          <Button type="submit" loading={ask.isPending} disabled={!text.trim()}>
            <Send className="h-4 w-4" />
          </Button>
        </form>
        <ErrorBanner error={ask.error} className="mx-4 mb-4" />
      </Card>
    </>
  )
}
