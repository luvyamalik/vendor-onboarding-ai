import type { ApiErrorBody } from './types'

const TOKEN_KEY = 'vendor_onboarding_access_token'

export class ApiError extends Error {
  status: number
  code: string
  details: Record<string, unknown>

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

export function getApiBaseUrl(): string {
  const value = import.meta.env.VITE_API_BASE_URL?.trim()
  if (!value) {
    throw new Error('VITE_API_BASE_URL is not configured.')
  }
  return value.replace(/\/$/, '')
}

export function getStoredToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY)
}

export function setStoredToken(token: string): void {
  sessionStorage.setItem(TOKEN_KEY, token)
}

export function clearStoredToken(): void {
  sessionStorage.removeItem(TOKEN_KEY)
}

type RequestOptions = {
  method?: string
  body?: BodyInit | null
  headers?: Record<string, string>
  auth?: boolean
}

async function parseError(response: Response): Promise<ApiError> {
  try {
    const payload = (await response.json()) as ApiErrorBody
    if (payload?.error?.code && payload.error.message) {
      return new ApiError(
        response.status,
        payload.error.code,
        payload.error.message,
        payload.error.details ?? {},
      )
    }
  } catch {
    // Fall through to a generic error when the body is not the API envelope.
  }
  return new ApiError(response.status, 'HTTP_ERROR', `Request failed with status ${response.status}.`)
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { ...(options.headers ?? {}) }
  if (options.auth !== false) {
    const token = getStoredToken()
    if (token) {
      headers.Authorization = `Bearer ${token}`
    }
  }

  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: options.method ?? 'GET',
    headers,
    body: options.body,
  })

  if (!response.ok) {
    throw await parseError(response)
  }

  if (response.status === 204) {
    return undefined as T
  }

  return (await response.json()) as T
}

export type UploadProgressEvent = {
  loaded: number
  total: number
  percent: number
}

export function apiUpload<T>(
  path: string,
  body: FormData,
  options: {
    headers?: Record<string, string>
    onProgress?: (event: UploadProgressEvent) => void
  } = {},
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${getApiBaseUrl()}${path}`)
    const token = getStoredToken()
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`)
    }
    for (const [key, value] of Object.entries(options.headers ?? {})) {
      xhr.setRequestHeader(key, value)
    }

    xhr.upload.onprogress = (event) => {
      if (!event.lengthComputable || !options.onProgress) {
        return
      }
      const percent = event.total > 0 ? Math.round((event.loaded / event.total) * 100) : 0
      options.onProgress({ loaded: event.loaded, total: event.total, percent })
    }

    xhr.onerror = () => {
      reject(new ApiError(0, 'NETWORK_ERROR', 'Upload failed. Check the connection and retry.'))
    }

    xhr.onload = () => {
      const raw = xhr.responseText
      let payload: unknown = null
      try {
        payload = raw ? JSON.parse(raw) : null
      } catch {
        payload = null
      }

      if (xhr.status < 200 || xhr.status >= 300) {
        const errorBody = payload as ApiErrorBody | null
        if (errorBody?.error?.code && errorBody.error.message) {
          reject(new ApiError(xhr.status, errorBody.error.code, errorBody.error.message, errorBody.error.details ?? {}))
          return
        }
        reject(new ApiError(xhr.status, 'HTTP_ERROR', `Request failed with status ${xhr.status}.`))
        return
      }

      resolve(payload as T)
    }

    xhr.send(body)
  })
}
