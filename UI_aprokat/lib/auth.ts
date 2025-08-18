export function authHeaders(contentType: boolean = true, correlationId?: string): HeadersInit {
  const headers: HeadersInit = contentType ? { 'Content-Type': 'application/json' } : {}
  if (correlationId) {
    // Пробрасываем корреляционный идентификатор до backend
    (headers as Record<string, string>)['X-Correlation-ID'] = correlationId
  }
  return headers
}

// Функция для проверки и обработки ошибок авторизации
export async function fetchWithAuth(url: string, options?: RequestInit): Promise<Response> {
  const defaultOptions: RequestInit = {
    ...options,
    credentials: 'include', // Всегда включаем куки
  };
  const response = await fetch(url, defaultOptions)
  
  // Если получили 401, перенаправляем на страницу входа, только если мы не на нее
  if (response.status === 401 && window.location.pathname !== '/login') {
    console.warn('Got 401, redirecting to login...')
    window.location.href = '/login'
  }
  
  return response
}