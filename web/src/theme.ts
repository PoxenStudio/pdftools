export type ThemeName = 'mybooks' | 'mybooksDark'

export const DEFAULT_THEME: ThemeName = 'mybooksDark'
export const THEME_STORAGE_KEY = 'oxe-theme'

export function readStoredTheme(): ThemeName {
  try {
    return localStorage.getItem(THEME_STORAGE_KEY) === 'mybooks' ? 'mybooks' : DEFAULT_THEME
  } catch {
    return DEFAULT_THEME
  }
}

export function applyDocumentTheme(name: ThemeName): void {
  document.documentElement.dataset.theme = name === 'mybooksDark' ? 'dark' : 'light'
  try {
    localStorage.setItem(THEME_STORAGE_KEY, name)
  } catch {
    // 隐私模式下忽略存储失败
  }
}
