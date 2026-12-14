import { Route, Routes } from 'react-router-dom'
import AppLayout from './components/AppLayout'
import Dashboard from './pages/Dashboard'
import Library from './pages/Library'
import CoursePage from './pages/CoursePage'
import MaterialPage from './pages/MaterialPage'
import PracticeSetup from './pages/PracticeSetup'
import QuizSession from './pages/QuizSession'
import QuizResult from './pages/QuizResult'
import Review from './pages/Review'
import Analytics from './pages/Analytics'
import Tutor from './pages/Tutor'
import NotFound from './pages/NotFound'

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Dashboard />} />
        <Route path="library" element={<Library />} />
        <Route path="library/courses/:id" element={<CoursePage />} />
        <Route path="library/materials/:id" element={<MaterialPage />} />
        <Route path="practice" element={<PracticeSetup />} />
        <Route path="practice/sessions/:id" element={<QuizSession />} />
        <Route path="practice/sessions/:id/result" element={<QuizResult />} />
        <Route path="review" element={<Review />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="tutor" element={<Tutor />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
