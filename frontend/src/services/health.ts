import { ApiError, getApiBaseUrl } from '../api/client'
import type { HealthResponse } from '../api/types'

export async function getHealth(): Promise<HealthResponse> {
  const response = await fetch(`${getApiBaseUrl()}/api/health`)
  const payload = (await response.json()) as HealthResponse
  if (!payload || typeof payload.status !== 'string') {
    throw new ApiError(response.status, 'HTTP_ERROR', 'Health check returned an unexpected response.')
  }
  return payload
}
