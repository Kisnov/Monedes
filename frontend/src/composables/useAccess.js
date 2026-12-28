import { onUnmounted, ref } from 'vue'
import { api } from './useService'

export function useAccess(catalog) {
  const hosted = !import.meta.env.VITE_PLATFORM_ANDROID && !import.meta.env.VITE_SERVERLESS
  const starting = ref(hosted)
  const failure = ref('')
  const prompt = ref(null)
  // Database deep links live in the router fragment, never send them to Access.
  const fragment = location.hash.startsWith('#/?') ? location.hash : ''
  const login = '/?access=renew' + fragment
  const retry = () => location.replace('/' + fragment)
  if (!hosted) return { starting, failure, prompt, login }

  let deferred = false
  let pending
  let leaving = false
  const returned = new URLSearchParams(location.search).get('access') === 'renew'
  const guardUntil = returned ? Date.now() + 30000 : 0
  const unavailable = 'No se pudo conectar con el servidor. Comprueba tu conexión e inténtalo de nuevo.'

  async function check() {
    try {
      // A redirect to Access becomes a generic network error in cross-origin XHR.
      const response = await fetch('/api/version', {
        cache: 'no-store', redirect: 'manual', signal: AbortSignal.timeout(10000),
      })
      if (response.type === 'opaqueredirect') {
        const draft = catalog.value?.hasDraft()
        if (draft && (deferred || prompt.value.open)) return
        if (!draft && Date.now() < guardUntil) {
          failure.value = 'No se pudo renovar la sesión. Vuelve a identificarte.'
          return
        }
        // A previously installed Monedes worker serves cached HTML even for login
        // navigations. Release just that registration before leaving this tab.
        const worker = await navigator.serviceWorker?.getRegistration('/')
        if (worker?.active?.scriptURL === new URL('/sw.js', location.origin).href) {
          await worker.unregister()
        }
        if (catalog.value?.hasDraft()) {
          if (!prompt.value.open) prompt.value.showModal()
        } else if (!leaving && !failure.value) {
          leaving = true
          location.replace(login)
        }
      } else if (response.ok && response.headers.get('content-type')?.includes('application/json')) {
        deferred = false
        prompt.value?.close()
      }
    } catch {
      // A disconnected device must never be sent into a login loop.
    }
  }

  function verify() {
    if (!pending) pending = check().finally(() => { pending = null })
    return pending
  }

  const interceptor = api.interceptors.response.use(undefined, async error => {
    if (error.config?.url?.startsWith('/api/') && !error.config.skipInterceptor &&
        (error.code === 'ERR_NETWORK' || [401, 403].includes(error.response?.status))) {
      deferred = false
      await verify()
      if (starting.value && !failure.value) {
        failure.value = error.response?.status === 403
          ? 'No tienes acceso a esta colección. Comprueba la cuenta autorizada.'
          : unavailable
      }
    }
    throw error
  })

  function resume() {
    if (!failure.value && document.visibilityState === 'visible' && catalog.value) verify()
  }
  window.addEventListener('focus', resume)
  document.addEventListener('visibilitychange', resume)
  const timer = setInterval(resume, 60000)
  onUnmounted(() => {
    clearInterval(timer)
    window.removeEventListener('focus', resume)
    document.removeEventListener('visibilitychange', resume)
    api.interceptors.response.eject(interceptor)
  })

  function backToDraft() {
    deferred = true
    prompt.value.close()
  }

  return { starting, failure, prompt, login, unavailable, retry, backToDraft }
}
