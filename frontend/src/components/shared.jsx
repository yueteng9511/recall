import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { BookOpen, ChevronDown, ChevronUp } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../api/client'
import { Badge, inputClass } from './ui'

export const pct = (x) => (x == null ? '—' : `${Math.round(x * 100)}%`)

export const LEVELS = {
  unassessed: { label: '尚未評估', tone: 'slate' },
  weak: { label: '弱', tone: 'red' },
  medium: { label: '中', tone: 'yellow' },
  strong: { label: '穩固', tone: 'green' },
}

export function levelOf(mastery) {
  if (mastery == null) return 'unassessed'
  if (mastery < 0.6) return 'weak'
  return mastery < 0.85 ? 'medium' : 'strong'
}

export function MasteryBadge({ mastery, attempts }) {
  const lv = LEVELS[levelOf(mastery)]
  return (
    <Badge tone={lv.tone}>
      {lv.label}
      {mastery != null && ` · ${pct(mastery)}`}
      {mastery == null && attempts > 0 && ` · 已答 ${attempts} 次`}
    </Badge>
  )
}

export function pages(s, e) {
  if (!s) return 'TXT'
  return s === e ? `第 ${s} 頁` : `第 ${s}–${e} 頁`
}

export function SourceCitation({ source }) {
  const [open, setOpen] = useState(false)
  const { data, isLoading } = useQuery({
    queryKey: ['chunk', source.chunk_id],
    queryFn: () => api.get(`/api/chunks/${source.chunk_id}`),
    enabled: open,
  })
  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
      <div className="flex items-center gap-2 text-slate-500">
        <BookOpen className="h-4 w-4" />
        <Link to={`/library/materials/${source.material_id}`} className="font-medium text-brand-700 hover:underline">
          {source.material_title}
        </Link>
        <span>{pages(source.page_start, source.page_end)}</span>
        <button type="button" onClick={() => setOpen(!open)} className="ml-auto inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-700">
          {open ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />} {open ? '收合原文' : '查看原文段落'}
        </button>
      </div>
      {source.quote && <p className="mt-2 border-l-2 border-brand-500 pl-3 text-slate-700">「{source.quote}」</p>}
      {open && <p className="mt-2 whitespace-pre-wrap text-xs leading-relaxed text-slate-600">{isLoading ? '載入中…' : data?.text}</p>}
    </div>
  )
}

const KEY = 'recall.courseId'

// Remembers the last course the learner worked on across pages.
export function useCourseSelection(courses) {
  const [courseId, setCourseId] = useState(() => Number(localStorage.getItem(KEY)) || null)
  const select = (id) => {
    setCourseId(id)
    localStorage.setItem(KEY, String(id))
  }
  // Fall back to the newest course when the remembered one no longer exists.
  const effective = courses?.some((c) => c.id === courseId) ? courseId : (courses?.[0]?.id ?? null)
  return [effective, select]
}

export function useCourses() {
  return useQuery({ queryKey: ['courses'], queryFn: () => api.get('/api/courses') })
}

export function CourseSelect({ courses, value, onChange }) {
  return (
    <select className={`${inputClass} w-56`} value={value ?? ''} onChange={(e) => onChange(Number(e.target.value))}>
      {courses.map((c) => (
        <option key={c.id} value={c.id}>
          {c.name}
        </option>
      ))}
    </select>
  )
}
