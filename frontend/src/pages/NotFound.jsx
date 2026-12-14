import { Link } from 'react-router-dom'
import { EmptyState } from '../components/ui'

export default function NotFound() {
  return <EmptyState title="找不到這個頁面" action={<Link className="text-brand-700 hover:underline" to="/">回到 Dashboard</Link>} />
}
