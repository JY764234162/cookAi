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

const PAGE_SIZE = 10 // 每页消息条数（约 5 轮对话）

interface ChatStore {
  messages: Message[]
  sessions: SessionInfo[]
  currentSessionId: string
  loading: boolean
  /** 首次加载会话恢复中（用于避免空状态闪烁） */
  initializing: boolean
  /** 向上分页：还有更早的历史 */
  hasMore: boolean
  loadingMore: boolean
  /** 已加载的历史条数（分页 before 参数） */
  loadedCount: number
  /** 当前窗口首条消息在完整列表中的全局索引（rollback 定位用） */
  messageOffset: number
  addMessage: (message: Message) => void
  updateMessage: (id: string, content: string) => void
  setMessages: (messages: Message[]) => void
  clearMessages: () => void
  setSessions: (sessions: SessionInfo[]) => void
  setCurrentSessionId: (id: string) => void
  setLoading: (loading: boolean) => void
  setInitializing: (initializing: boolean) => void
  /** 加载会话（最近一页历史 + 断点续流） */
  loadSession: (session: SessionInfo) => Promise<void>
  /** 向上滚动加载更早一页历史 */
  loadMoreMessages: () => Promise<void>
  /** 本地增删消息后同步已加载计数（发送/回溯/删除时调用） */
  adjustLoadedCount: (delta: number) => void
  /** 回溯后重置已加载计数为指定值 */
  resetLoadedCount: (count: number) => void
}

export const useChatStore = create<ChatStore>((set, get) => ({
  messages: [],
  sessions: [],
  currentSessionId: cookAIService.currentSessionId,
  loading: false,
  initializing: true,
  hasMore: false,
  loadingMore: false,
  loadedCount: 0,
  messageOffset: 0,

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

  loadSession: async (session: SessionInfo) => {
    // 1. 加载最近一页历史（默认 10 条 ≈ 5 轮对话）
    try {
      const page = await cookAIService.getMessages(session.id, { limit: PAGE_SIZE })
      set({
        messages: page.messages.map((m, i) => ({
          id: `hist-${session.id}-${page.start + i}`,
          role: m.role,
          content: m.content,
          timestamp: session.updated_at,
        })),
        hasMore: page.has_more,
        loadedCount: page.messages.length,
        messageOffset: page.start,
      })
    } catch (error) {
      console.error('加载历史消息失败:', error)
      set({ messages: [], hasMore: false, loadedCount: 0, messageOffset: 0 })
    }
    // 历史就绪即结束初始化：续流期间消息需要实时流式渲染，不能一直停留在加载态
    set({ initializing: false })

    // 2. 断点续流：后台仍在生成时，补发存量 + 实时接续
    const aiMessageId = `resume-${session.id}-${Date.now()}`
    let full = ''
    let started = false
    let duplicated = false

    await cookAIService.resumeStream(session.id, (chunk) => {
      full += chunk
      if (!started) {
        started = true
        set({ loading: true }) // 流活跃信号（首个回调可能是空存量）
        // 竞态保护：刷新瞬间图刚好完成，存量已随历史落库，不再重复追加
        const msgs = get().messages
        const last = msgs[msgs.length - 1]
        if (full && last?.role === 'assistant' && full.startsWith(last.content)) {
          duplicated = true
        }
      }
      if (!full || duplicated) return
      set((state) => {
        const exists = state.messages.some((m) => m.id === aiMessageId)
        if (!exists) {
          return {
            messages: [
              ...state.messages,
              {
                id: aiMessageId,
                role: 'assistant' as const,
                content: full,
                timestamp: new Date().toISOString(),
              },
            ],
            // 续流消息已落库，计入已加载数，保证向上分页 before 计算一致
            loadedCount: state.loadedCount + 1,
          }
        }
        return {
          messages: state.messages.map((m) =>
            m.id === aiMessageId ? { ...m, content: full } : m
          ),
        }
      })
    })

    if (started) {
      set({ loading: false })
    }
  },

  loadMoreMessages: async () => {
    const { loadingMore, hasMore, currentSessionId, loadedCount } = get()
    if (loadingMore || !hasMore) return

    set({ loadingMore: true })
    try {
      // before = 已加载的历史条数，从尾部跳过它们取更早一页
      const page = await cookAIService.getMessages(currentSessionId, {
        limit: PAGE_SIZE,
        before: loadedCount,
      })
      const older = page.messages.map((m, i) => ({
        id: `hist-${currentSessionId}-${page.start + i}`,
        role: m.role,
        content: m.content,
        timestamp: new Date().toISOString(),
      }))

      set((state) => ({
        messages: [...older, ...state.messages],
        hasMore: page.has_more,
        loadedCount: loadedCount + page.messages.length,
        messageOffset: page.start,
      }))
    } catch (error) {
      console.error('加载更多历史失败:', error)
    } finally {
      set({ loadingMore: false })
    }
  },

  adjustLoadedCount: (delta: number) => {
    set((state) => ({ loadedCount: Math.max(0, state.loadedCount + delta) }))
  },

  resetLoadedCount: (count: number) => {
    set({ loadedCount: Math.max(0, count) })
  },
}))
