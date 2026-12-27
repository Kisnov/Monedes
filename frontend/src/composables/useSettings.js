import { useLocalStorage } from "@vueuse/core";

export const imagePresentation = useLocalStorage('image-presentation', 'image')
export const statusPresentation = useLocalStorage('status-presentation', 'text_icon')
// The old default wrote 'light' even without a user choice.
function initialTheme() {
  try {
    return localStorage.getItem('theme') === 'dark' ? 'dark' : 'system'
  } catch {
    return 'system'
  }
}
export const currentTheme = useLocalStorage('monedes.theme', initialTheme())
export const currentLayout = useLocalStorage('layout', 'phone')
export const apiKey = useLocalStorage('apiKey', null )
export const serverUrl = useLocalStorage('serverUrl', null )
