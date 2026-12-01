/**
 * 聊天状态管理 (Zustand)
 * 消息历史以 PostgreSQL（checkpointer）为准，切换/刷新会话时从后端加载
 */
import { create } from 'zustand'
import { cookAIService, SessionInfo } from '@/services/cookAIService'

export interface Message {
  id: string
  role: 'user' | 'assistant' | 'marker' // marker = 删除占位（content 为删除条数）
  content: string
  timestamp: string // ISO 字符串
}

interface ChatStore {
  messages: Message[]
  sessions: SessionInfo[]
  currentSessionId: string
  loading: boolean
  /** 首次加载会话恢复中（用于避免空状态闪烁） */
  initializing: boolean
  addMessage: (message: Message) => void
  updateMessage: (id: string, content: string) => void
  setMessages: (messages: Message[]) => void
  clearMessages: () => void
  setSessions: (sessions: SessionInfo[]) => void
  setCurrentSessionId: (id: string) => void
  setLoading: (loading: boolean) => void
  setInitializing: (initializing: boolean) => void
}

export const useChatStore = create<ChatStore>((set) => ({
  messages: [],
  sessions: [],
  currentSessionId: cookAIService.currentSessionId,
  loading: false,
  initializing: true,

  addMessage: (message: Message) => {
    set((state) => ({
      messages: [...state.messages, message],
    }))
  },

  updateMessage: (id: string, content: string) => {
    set((state) => ({
      messages: state.messages.map((m) => (m.id === id ? { ...m, content } : m)),
    }))
  },

  setMessages: (messages: Message[]) => {
    set({ messages })
  },

  clearMessages: () => {
    set({ messages: [] })
  },

  setSessions: (sessions: SessionInfo[]) => {
    set({ sessions })
  },

  setCurrentSessionId: (id: string) => {
    cookAIService.setSessionId(id)
    set({ currentSessionId: id })
  },

  setLoading: (loading: boolean) => {
    set({ loading })
  },

  setInitializing: (initializing: boolean) => {
    set({ initializing })
  },
}))
