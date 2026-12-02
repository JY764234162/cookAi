/**
 * CookAI API 服务
 */
import axios, { AxiosInstance } from 'axios'

/** 生成会话 ID（优先浏览器原生 randomUUID） */
const genSessionId = (): string =>
  typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `sess-${Date.now()}-${Math.random().toString(36).slice(2)}`

const TOKEN_KEY = 'cookai_token'
const USER_KEY = 'cookai_user'

export interface UserInfo {
  id: string
  username: string
  nickname: string
}

export interface MemoryInfo {
  id: string
  category: string
  content: string
  created_at: string
}

export interface SessionInfo {
  id: string
  title: string
  created_at: string
  updated_at: string
}

export interface TokenUsage {
  input_tokens: number
  output_tokens: number
}

export interface HistoryMessage {
  role: 'user' | 'assistant' | 'marker'
  content: string
  usage?: TokenUsage | null
}

interface ChatResponse {
  reply: string
  status: string
}

/**
 * 流解析器：正文与流末尾的 token 用量哨兵（\x00 后为 JSON）分离。
 * 哨兵 JSON 可能跨 chunk 到达，先攒齐再在 flush 时解析。
 */
function makeStreamParser(
  onChunk: (text: string) => void,
  onUsage?: (usage: TokenUsage) => void
) {
  let inUsage = false
  let usageRaw = ''
  return {
    feed(text: string) {
      if (inUsage) {
        usageRaw += text
        return
      }
      const idx = text.indexOf('\u0000')
      if (idx === -1) {
        onChunk(text)
        return
      }
      inUsage = true
      usageRaw = text.slice(idx + 1)
      if (idx > 0) onChunk(text.slice(0, idx))
    },
    flush() {
      if (!usageRaw || !onUsage) return
      try {
        onUsage(JSON.parse(usageRaw))
      } catch {
        // 用量 JSON 不完整时忽略，不影响正文
      }
    },
  }
}

export interface HistoryPage {
  messages: HistoryMessage[]
  total: number
  start: number // 本页首条在完整列表中的全局索引
  has_more: boolean
}

class CookAIService {
  private client: AxiosInstance
  private sessionId: string

  constructor() {
    this.client = axios.create({
      baseURL: '/api',
      timeout: 60000,
      headers: {
        'Content-Type': 'application/json',
      },
    })

    // 请求拦截：自动带 JWT
    this.client.interceptors.request.use((config) => {
      const token = this.token
      if (token) {
        config.headers.Authorization = `Bearer ${token}`
      }
      return config
    })

    // 响应拦截：401 → 清登录态跳登录页
    this.client.interceptors.response.use(
      (response) => response,
      (error) => {
        if (error.response?.status === 401) {
          this.clearAuth()
          if (window.location.pathname !== '/login') {
            window.location.href = '/login'
          }
        }
        return Promise.reject(error)
      }
    )

    // 会话 ID 优先级：URL ?session_id= > localStorage > 新生成
    const fromUrl = new URLSearchParams(window.location.search).get('session_id')
    this.sessionId =
      fromUrl || localStorage.getItem('cookai_session_id') || genSessionId()
    localStorage.setItem('cookai_session_id', this.sessionId)
  }

  // ============ 认证 ============

  get token(): string | null {
    return localStorage.getItem(TOKEN_KEY)
  }

  get currentUser(): UserInfo | null {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? JSON.parse(raw) : null
  }

  get isLoggedIn(): boolean {
    return this.token !== null
  }

  private saveAuth(token: string, user: UserInfo): void {
    localStorage.setItem(TOKEN_KEY, token)
    localStorage.setItem(USER_KEY, JSON.stringify(user))
  }

  clearAuth(): void {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  }

  async login(username: string, password: string): Promise<UserInfo> {
    const { data } = await this.client.post<{ token: string; user: UserInfo }>(
      '/auth/login',
      { username, password }
    )
    this.saveAuth(data.token, data.user)
    return data.user
  }

  async register(username: string, password: string, nickname: string): Promise<UserInfo> {
    const { data } = await this.client.post<{ token: string; user: UserInfo }>(
      '/auth/register',
      { username, password, nickname }
    )
    this.saveAuth(data.token, data.user)
    return data.user
  }

  logout(): void {
    this.clearAuth()
    window.location.href = '/login'
  }

  get currentSessionId(): string {
    return this.sessionId
  }

  /** 切换当前会话（同步 localStorage 和 URL 参数） */
  setSessionId(id: string): void {
    this.sessionId = id
    localStorage.setItem('cookai_session_id', id)

    const url = new URL(window.location.href)
    url.searchParams.set('session_id', id)
    window.history.replaceState(null, '', url)
  }

  /** 开启新会话（生成新 ID，首轮消息发送时后端自动建档） */
  resetSession(): string {
    this.setSessionId(genSessionId())
    return this.sessionId
  }

  /**
   * 发送聊天消息（非流式，等待完整回复）
   */
  async sendMessage(message: string): Promise<string> {
    const response = await this.client.post<ChatResponse>('/cook-chat/message', {
      message,
      session_id: this.sessionId,
      stream: false,
    })
    return response.data.reply
  }

  /**
   * 流式发送聊天消息（裸文本流，fetch + ReadableStream），逐 chunk 回调；
   * 流末尾的 token 用量通过 onUsage 回调
   */
  async streamMessage(
    message: string,
    onChunk: (text: string) => void,
    onUsage?: (usage: TokenUsage) => void
  ): Promise<void> {
    const response = await fetch('/api/cook-chat/message/stream', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${this.token ?? ''}`,
      },
      body: JSON.stringify({
        message,
        session_id: this.sessionId,
        stream: true,
      }),
    })

    if (response.status === 401) {
      this.clearAuth()
      window.location.href = '/login'
      return
    }

    if (!response.ok || !response.body) {
      throw new Error(`流式请求失败: ${response.status}`)
    }

    const parser = makeStreamParser(onChunk, onUsage)
    const reader = response.body.getReader()
    const decoder = new TextDecoder()

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      // stream: true 处理多字节 UTF-8 字符跨 chunk 的情况
      parser.feed(decoder.decode(value, { stream: true }))
    }
    parser.flush()
  }

  // ============ 会话管理 ============

  /** 会话列表（按最近活跃排序） */
  async getSessions(): Promise<SessionInfo[]> {
    const response = await this.client.get<SessionInfo[]>('/cook-chat/sessions')
    return response.data
  }

  /** 分页获取会话历史（从尾部往前：before 为已加载的历史条数） */
  async getMessages(
    sessionId: string,
    opts: { limit?: number; before?: number } = {}
  ): Promise<HistoryPage> {
    const { data } = await this.client.get<HistoryPage>(
      `/cook-chat/sessions/${sessionId}/messages`,
      { params: { limit: opts.limit ?? 10, before: opts.before ?? 0 } }
    )
    return data
  }

  /** 重命名会话 */
  async renameSession(sessionId: string, title: string): Promise<boolean> {
    const response = await this.client.patch<{ status: string }>(
      `/cook-chat/sessions/${sessionId}`,
      { title }
    )
    return response.data.status === 'success'
  }

  /** 删除会话（含消息历史） */
  async deleteSession(sessionId: string): Promise<void> {
    await this.client.delete(`/cook-chat/sessions/${sessionId}`)
  }

  /**
   * 断点续流：会话有正在进行的生成时，先收到已生成内容（首个 chunk 可能为空串，
   * 作为"流活跃"信号），随后实时接续增量；流结束时 resolve。
   * 无进行中的生成返回 false。
   */
  async resumeStream(
    sessionId: string,
    onChunk: (text: string) => void,
    onUsage?: (usage: TokenUsage) => void
  ): Promise<boolean> {
    const response = await fetch(`/api/cook-chat/sessions/${sessionId}/stream-resume`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${this.token ?? ''}` },
    })

    if (response.status === 204 || !response.ok || !response.body) {
      return false
    }

    // 200 响应头到达即代表流活跃：主动回调一次空串作为信号
    // （存量为空时后端的首个空 chunk 是零字节，不会经 HTTP 传输到达前端）
    onChunk('')

    const parser = makeStreamParser(onChunk, onUsage)
    const reader = response.body.getReader()
    const decoder = new TextDecoder()

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      parser.feed(decoder.decode(value, { stream: true }))
    }
    parser.flush()
    return true
  }

  // ============ 中断（Human-in-the-loop）============

  /** 查询会话是否有待确认的中断 */
  async getPendingInterrupt(
    sessionId: string
  ): Promise<{ interrupted: boolean; payload: { question: string; content: string; category: string } | null }> {
    const { data } = await this.client.get(`/cook-chat/sessions/${sessionId}/pending-interrupt`)
    return data
  }

  /** 恢复中断（用户确认/取消）；memory 回传用户确认的记忆内容，保证后端写入与确认一致 */
  async resumeMessage(
    sessionId: string,
    approved: boolean,
    memory?: { content: string; category: string }
  ): Promise<string> {
    const { data } = await this.client.post<ChatResponse>('/cook-chat/message/resume', {
      session_id: sessionId,
      approved,
      content: memory?.content,
      category: memory?.category,
    })
    return data.reply
  }

  // ============ 消息反馈（👍/👎）============

  /** 提交反馈：rating 1=👍 / -1=👎 / 0=取消 */
  async setFeedback(
    sessionId: string,
    payload: {
      user_content: string
      assistant_content: string
      rating: 1 | -1 | 0
      reason?: string
    }
  ): Promise<void> {
    await this.client.post('/feedback', { session_id: sessionId, ...payload })
  }

  /** 会话的全部反馈（加载历史时回显状态） */
  async getFeedback(
    sessionId: string
  ): Promise<{ assistant_content: string; rating: 1 | -1; reason: string | null }[]> {
    const { data } = await this.client.get('/feedback', { params: { session_id: sessionId } })
    return data
  }

  // ============ 时光回溯 ============

  /** 按问答对删除消息（删除单位必须是完整问答对） */
  async deleteMessages(
    sessionId: string,
    pairs: { user_content: string | null; assistant_content: string | null }[]
  ): Promise<number> {
    const { data } = await this.client.post<{ removed: number }>(
      `/cook-chat/sessions/${sessionId}/delete-messages`,
      { pairs }
    )
    return data.removed
  }

  /** 编辑第 messageIndex 条消息并从该 checkpoint 分叉流式重跑 */
  async rollbackStream(
    sessionId: string,
    messageIndex: number,
    newMessage: string,
    onChunk: (text: string) => void,
    onUsage?: (usage: TokenUsage) => void
  ): Promise<void> {
    const response = await fetch(`/api/cook-chat/sessions/${sessionId}/rollback/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${this.token ?? ''}`,
      },
      body: JSON.stringify({ message_index: messageIndex, new_message: newMessage }),
    })

    if (!response.ok || !response.body) {
      throw new Error(`回溯请求失败: ${response.status}`)
    }

    const parser = makeStreamParser(onChunk, onUsage)
    const reader = response.body.getReader()
    const decoder = new TextDecoder()

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      parser.feed(decoder.decode(value, { stream: true }))
    }
    parser.flush()
  }

  // ============ 长期记忆 ============

  /** 我的偏好记忆列表 */
  async getMemories(): Promise<MemoryInfo[]> {
    const { data } = await this.client.get<MemoryInfo[]>('/memory')
    return data
  }

  /** 手动添加记忆 */
  async addMemory(category: string, content: string): Promise<MemoryInfo> {
    const { data } = await this.client.post<MemoryInfo>('/memory', { category, content })
    return data
  }

  /** 删除记忆 */
  async deleteMemory(memoryId: string): Promise<void> {
    await this.client.delete(`/memory/${memoryId}`)
  }

  /** 健康检查 */
  async healthCheck(): Promise<boolean> {
    try {
      const response = await this.client.get('/cook-chat/health')
      return response.data.status === 'healthy'
    } catch {
      return false
    }
  }
}

export const cookAIService = new CookAIService()
export type { ChatResponse }
