/**
 * CookAI API 服务
 */
import axios, { AxiosInstance } from 'axios'

interface ChatRequest {
  message: string
  stream?: boolean
}

interface ChatResponse {
  reply: string
  status: string
}

class CookAIService {
  private client: AxiosInstance

  constructor() {
    this.client = axios.create({
      baseURL: '/api',
      timeout: 30000,
      headers: {
        'Content-Type': 'application/json',
      },
    })
  }

  /**
   * 发送聊天消息
   */
  async sendMessage(message: string): Promise<string> {
    const response = await this.client.post<ChatResponse>('/cook-chat/message', {
      message,
      stream: false,
    })
    return response.data.reply
  }

  /**
   * 流式发送聊天消息
   */
  async streamMessage(message: string, onChunk: (chunk: string) => void): Promise<void> {
    const response = await this.client.post('/cook-chat/message/stream', {
      message,
      stream: true,
    }, {
      responseType: 'stream',
      headers: {
        'Accept': 'text/event-stream',
      },
    })

    return new Promise((resolve, reject) => {
      const reader = new ReadableStream({
        start(controller) {
          const lines = response.data.toString().split('\n')
          lines.forEach(line => {
            if (line.startsWith('data: ')) {
              const chunk = line.slice(6)
              if (chunk) {
                onChunk(chunk)
              }
            }
          })
          controller.close()
          resolve()
        },
      })

      reader.getReader().read().catch(reject)
    })
  }

  /**
   * 健康检查
   */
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
export type { ChatRequest, ChatResponse }
