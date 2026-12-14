import { NavLink, Outlet, useLocation } from 'react-router-dom'
import ErrorBoundary from './ErrorBoundary'
import { BarChart3, BookOpen, Brain, LayoutDashboard, MessageCircle, RotateCcw } from 'lucide-react'

const NAV = [
  { to: '/', label: 'Dashboard', sub: '學習總覽', icon: LayoutDashboard, end: true },
  { to: '/library', label: 'My Library', sub: '課程與教材', icon: BookOpen },
  { to: '/practice', label: 'Practice', sub: '練習測驗', icon: Brain },
  { to: '/review', label: 'Review', sub: '今日複習', icon: RotateCcw },
  { to: '/analytics', label: 'Analytics', sub: '學習分析', icon: BarChart3 },
  { to: '/tutor', label: 'AI Tutor', sub: '教材問答', icon: MessageCircle },
]

export default function AppLayout() {
  const location = useLocation()
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 flex h-screen w-60 shrink-0 flex-col border-r border-slate-200 bg-white">
        <div className="px-6 py-6">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 font-bold text-white">R</div>
            <span className="text-lg font-semibold text-slate-900">Recall</span>
          </div>
          <p className="mt-2 text-xs text-slate-500">Learn smarter. Remember longer.</p>
        </div>
        <nav className="flex-1 space-y-1 px-3">
          {NAV.map(({ to, label, sub, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${
                  isActive ? 'bg-brand-50 text-brand-700' : 'text-slate-600 hover:bg-slate-50'
                }`
              }
            >
              <Icon className="h-4 w-4" />
              <span className="font-medium">{label}</span>
              <span className="ml-auto text-xs text-slate-400">{sub}</span>
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="min-w-0 flex-1 px-8 py-8">
        <div className="mx-auto max-w-6xl">
          <ErrorBoundary key={location.pathname}>
            <Outlet />
          </ErrorBoundary>
        </div>
      </main>
    </div>
  )
}
