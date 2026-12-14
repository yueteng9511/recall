import { useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, Flag, XCircle } from 'lucide-react'
import { api } from '../api/client'
import { Badge, Button, Card, ErrorBanner, inputClass, LoadingState, PageHeader, ProgressBar } from '../components/ui'
import { SourceCitation } from '../components/shared'

const LETTERS = 'ABCD'
const DIFF = { 1: '基礎', 2: '理解', 3: '進階' }

function ResultPanel({ item, sessionId }) {
  const qc = useQueryClient()
  const r = item.result
  const q = item.question
  const [flagged, setFlagged] = useState(false)
  const appeal = useMutation({
    mutationFn: (score) => api.patch(`/api/attempts/${r.attempt_id}`, { score }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['session', sessionId] }),
  })
  const flag = useMutation({ mutationFn: () => api.post(`/api/questions/${q.id}/flag`), onSuccess: () => setFlagged(true) })
  const tone = r.score === 1 ? 'bg-emerald-50 text-emerald-800' : r.score === 0.5 ? 'bg-amber-50 text-amber-800' : 'bg-red-50 text-red-800'
  const Icon = r.score === 1 ? CheckCircle2 : r.score === 0.5 ? AlertTriangle : XCircle
  return (
    <div className="mt-5 space-y-3">
      <div className={`flex flex-wrap items-center gap-2 rounded-lg p-3 text-sm ${tone}`}>
        <Icon className="h-5 w-5" />
        <span className="font-medium">{r.score === 1 ? '答對了' : r.score === 0.5 ? '部分正確' : '答錯了'}（{r.score} 分）</span>
        {r.graded_by === 'ai' && <Badge tone="brand">AI 評分</Badge>}
        {r.graded_by === 'user' && <Badge tone="slate">已由你改分</Badge>}
        {r.ai_uncertain && <Badge tone="yellow">AI 不確定，請自行判斷</Badge>}
      </div>
      {r.ai_feedback && <p className="whitespace-pre-wrap text-sm text-slate-700">{r.ai_feedback}</p>}
      {q.type === 'mcq' ? (
        <p className="text-sm text-slate-700">
          正確答案：<span className="font-medium">{LETTERS[r.correct_option]}. {q.options[r.correct_option]}</span>
        </p>
      ) : (
        <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">
          <p className="font-medium">參考答案</p>
          <p className="mt-1">{r.reference_answer}</p>
          {r.rubric?.length > 0 && (
            <ul className="mt-2 list-disc pl-5 text-slate-600">
              {r.rubric.map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      <p className="text-sm text-slate-700">
        <span className="font-medium">解析：</span>
        {r.explanation}
      </p>
      <SourceCitation source={r.source} />
      <div className="flex flex-wrap items-center gap-2 text-sm">
        {q.type === 'short' && (
          <>
            <span className="text-slate-500">不同意評分？改為</span>
            {[1, 0.5, 0]
              .filter((s) => s !== r.score)
              .map((s) => (
                <Button key={s} variant="secondary" className="px-3 py-1" loading={appeal.isPending && appeal.variables === s} onClick={() => appeal.mutate(s)}>
                  {s} 分
                </Button>
              ))}
          </>
        )}
        <Button variant="ghost" className="ml-auto px-3 py-1" disabled={flagged} loading={flag.isPending} onClick={() => flag.mutate()}>
          <Flag className="h-4 w-4" /> {flagged ? '已標記，之後不再出現' : '題目有誤'}
        </Button>
      </div>
      <ErrorBanner error={appeal.error || flag.error} />
    </div>
  )
}

export default function QuizSession() {
  const id = Number(useParams().id)
  const nav = useNavigate()
  const location = useLocation()
  const qc = useQueryClient()
  const { data: s, isLoading, error } = useQuery({ queryKey: ['session', id], queryFn: () => api.get(`/api/quiz-sessions/${id}`) })
  const [picked, setIndex] = useState(null)
  const [answer, setAnswer] = useState('')
  // Until the learner navigates, show the first unanswered question.
  const firstOpen = s ? s.items.findIndex((i) => !i.result) : -1
  const index = picked ?? (s ? (firstOpen === -1 ? s.items.length - 1 : firstOpen) : null)

  const submit = useMutation({
    mutationFn: () => api.post(`/api/quiz-sessions/${id}/answers`, { question_id: s.items[index].question.id, answer }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['session', id] }),
  })

  if (isLoading || index === null) return <LoadingState />
  if (error) return <ErrorBanner error={error} />
  const item = s.items[index]
  const q = item.question
  const answered = s.items.filter((i) => i.result).length
  const allDone = answered === s.items.length
  const finishLink = `/practice/sessions/${id}/result`

  const go = (i) => {
    setIndex(i)
    setAnswer('')
    submit.reset()
  }

  return (
    <>
      <PageHeader
        title={s.mode === 'review' ? '複習測驗' : '練習測驗'}
        subtitle={`${s.course_name} · 第 ${index + 1} / ${s.items.length} 題 · 已作答 ${answered} 題`}
        actions={
          answered > 0 && !allDone && !s.finished_at ? (
            <Button variant="secondary" onClick={() => window.confirm('未作答的題目不會計分，確定提前結束？') && nav(finishLink)}>
              提前結束
            </Button>
          ) : null
        }
      />
      {location.state?.notice && <p className="mb-4 rounded-lg bg-amber-50 p-3 text-sm text-amber-800">{location.state.notice}</p>}
      <div className="mb-4">
        <ProgressBar value={answered / s.items.length} />
      </div>
      <div className="mb-4 flex flex-wrap gap-2">
        {s.items.map((it, i) => (
          <button
            key={it.question.id}
            onClick={() => go(i)}
            className={`h-8 w-8 rounded-lg text-sm font-medium ${i === index ? 'ring-2 ring-brand-500' : ''} ${
              !it.result ? 'bg-white text-slate-600 border border-slate-300' : it.result.score === 1 ? 'bg-emerald-100 text-emerald-800' : it.result.score === 0.5 ? 'bg-amber-100 text-amber-800' : 'bg-red-100 text-red-800'
            }`}
          >
            {i + 1}
          </button>
        ))}
      </div>
      <Card className="max-w-3xl">
        <div className="mb-3 flex flex-wrap gap-2">
          <Badge tone="brand">{q.knowledge_point_name}</Badge>
          <Badge>{q.type === 'mcq' ? '選擇題' : '簡答題'}</Badge>
          <Badge>{DIFF[q.difficulty]}</Badge>
        </div>
        <p className="text-lg font-medium text-slate-900">{q.stem}</p>
        <form
          className="mt-4 space-y-2"
          onSubmit={(e) => {
            e.preventDefault()
            setIndex(index) // stay on this question to show its result
            submit.mutate()
          }}
        >
          {q.type === 'mcq' ? (
            q.options.map((opt, i) => {
              const r = item.result
              const chosen = r ? r.user_answer === String(i) : answer === String(i)
              const correct = r && r.correct_option === i
              return (
                <label
                  key={i}
                  className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm transition ${
                    r ? (correct ? 'border-emerald-300 bg-emerald-50' : chosen ? 'border-red-300 bg-red-50' : 'border-slate-200') : chosen ? 'border-brand-500 bg-brand-50' : 'border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <input type="radio" name="opt" className="mt-0.5 accent-brand-600" disabled={!!r} checked={chosen} onChange={() => setAnswer(String(i))} />
                  <span className="font-medium">{LETTERS[i]}.</span>
                  <span>{opt}</span>
                </label>
              )
            })
          ) : item.result ? (
            <div className="rounded-lg border border-slate-200 p-3 text-sm whitespace-pre-wrap text-slate-700">{item.result.user_answer || '（未作答）'}</div>
          ) : (
            <textarea className={inputClass} rows={5} maxLength={2000} placeholder="用自己的話回答…" value={answer} onChange={(e) => setAnswer(e.target.value)} />
          )}
          {!item.result && (
            <div className="flex items-center gap-3 pt-2">
              <Button type="submit" loading={submit.isPending} disabled={q.type === 'mcq' ? answer === '' : false}>
                送出答案
              </Button>
              {submit.isPending && q.type === 'short' && <span className="text-sm text-slate-500">AI 評分中…</span>}
            </div>
          )}
          <ErrorBanner error={submit.error} />
        </form>
        {item.result && <ResultPanel item={item} sessionId={id} />}
        <div className="mt-6 flex justify-between border-t border-slate-100 pt-4">
          <Button variant="secondary" disabled={index === 0} onClick={() => go(index - 1)}>
            上一題
          </Button>
          {allDone || s.finished_at ? (
            <Link to={finishLink}>
              <Button>查看成績</Button>
            </Link>
          ) : (
            <Button variant="secondary" disabled={index === s.items.length - 1} onClick={() => go(index + 1)}>
              下一題
            </Button>
          )}
        </div>
      </Card>
    </>
  )
}
