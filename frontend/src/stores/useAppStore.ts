import { create } from 'zustand'
import { api } from '../api/client'
import type { ModelRecord, Provider, Session } from '../types'

type Theme = 'dark' | 'light'

interface AppState {
  providers: Provider[]
  models: ModelRecord[]
  sessions: Session[]
  selectedModelId: string
  theme: Theme
  booted: boolean
  searchQuery: string
  onlyStarred: boolean

  boot: () => Promise<void>
  refreshProviders: () => Promise<void>
  refreshModels: () => Promise<void>
  refreshSessions: () => Promise<void>
  setSelectedModel: (id: string) => void
  setTheme: (theme: Theme) => void
  toggleTheme: () => void
  setSearchQuery: (q: string) => void
  setOnlyStarred: (v: boolean) => void
}

const MODEL_KEY = 'clarify.selected_model'
const THEME_KEY = 'clarify.theme'

function applyTheme(theme: Theme) {
  document.documentElement.setAttribute('data-theme', theme)
}

export const useAppStore = create<AppState>((set, get) => ({
  providers: [],
  models: [],
  sessions: [],
  selectedModelId: localStorage.getItem(MODEL_KEY) || '',
  theme: (localStorage.getItem(THEME_KEY) as Theme) || 'dark',
  booted: false,
  searchQuery: '',
  onlyStarred: false,

  boot: async () => {
    applyTheme(get().theme)
    await Promise.all([get().refreshProviders(), get().refreshModels(), get().refreshSessions()])
    set({ booted: true })
  },

  refreshProviders: async () => {
    const { items } = await api.listProviders()
    set({ providers: items })
  },

  refreshModels: async () => {
    const { items } = await api.listModels()
    set({ models: items })
    const current = get().selectedModelId
    const usable = items.filter((m) => m.is_enabled && m.provider_enabled !== false)
    if (!usable.some((m) => m.id === current)) {
      const next = usable.find((m) => m.is_default) || usable[0]
      const id = next ? next.id : ''
      set({ selectedModelId: id })
      if (id) localStorage.setItem(MODEL_KEY, id)
    }
  },

  refreshSessions: async () => {
    const { items } = await api.listSessions(get().searchQuery, get().onlyStarred)
    set({ sessions: items })
  },

  setSelectedModel: (id) => {
    set({ selectedModelId: id })
    if (id) localStorage.setItem(MODEL_KEY, id)
    else localStorage.removeItem(MODEL_KEY)
  },

  setTheme: (theme) => {
    localStorage.setItem(THEME_KEY, theme)
    applyTheme(theme)
    set({ theme })
  },

  toggleTheme: () => {
    get().setTheme(get().theme === 'dark' ? 'light' : 'dark')
  },

  setSearchQuery: (q) => {
    set({ searchQuery: q })
    void get().refreshSessions()
  },

  setOnlyStarred: (v) => {
    set({ onlyStarred: v })
    void get().refreshSessions()
  },
}))

// ---------------------------------------------------------------- Toast

export interface Toast {
  id: number
  message: string
  kind: 'info' | 'error' | 'success'
  hint?: string
}

interface ToastState {
  toasts: Toast[]
  push: (message: string, kind?: Toast['kind'], hint?: string) => void
  dismiss: (id: number) => void
}

let toastSeq = 1

export const useToastStore = create<ToastState>((set) => ({
  toasts: [],
  push: (message, kind, hint) => {
    const k: Toast['kind'] = kind ?? 'info'
    const id = toastSeq++
    set((s) => ({ toasts: [...s.toasts, { id, message, kind: k, hint }] }))
    window.setTimeout(() => {
      set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) }))
    }, k === 'error' ? 6000 : 3200)
  },
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
}))
