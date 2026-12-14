import { Component } from 'react'

// Keeps one broken page from blanking the whole app.
export default class ErrorBoundary extends Component {
  state = { error: null }
  static getDerivedStateFromError(error) {
    return { error }
  }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-sm text-red-700">
        <p className="font-medium">這個頁面發生錯誤</p>
        <p className="mt-1">{String(this.state.error.message || this.state.error)}</p>
        <button className="mt-3 underline" onClick={() => this.setState({ error: null })}>
          重試
        </button>
      </div>
    )
  }
}
