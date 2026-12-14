// Thin fetch wrapper. Backend errors arrive as {"error": {"code", "message"}} or FastAPI 422 {"detail": [...]}.
export class ApiError extends Error {
  constructor(code, message, status) {
    super(message)
    this.code = code
    this.status = status
  }
}

async function request(method, path, body) {
  const init = { method, headers: {} }
  if (body instanceof FormData) init.body = body
  else if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(body)
  }
  let res
  try {
    res = await fetch(path, init)
  } catch {
    throw new ApiError('NETWORK', '無法連線到後端，請確認後端伺服器已啟動', 0)
  }
  if (res.status === 204) return null
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    if (data?.error) throw new ApiError(data.error.code, data.error.message, res.status)
    if (Array.isArray(data?.detail)) throw new ApiError('VALIDATION', '輸入內容不符合格式：' + data.detail.map((d) => d.msg).join('；'), res.status)
    throw new ApiError('HTTP_' + res.status, `伺服器錯誤（${res.status}）`, res.status)
  }
  return data
}

export const api = {
  get: (p) => request('GET', p),
  post: (p, b) => request('POST', p, b ?? {}),
  patch: (p, b) => request('PATCH', p, b),
  del: (p) => request('DELETE', p),
  upload: (p, formData) => request('POST', p, formData),
}
