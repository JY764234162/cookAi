/**
 * 聊天框组件
 */
import { FC, useState, useRef, useEffect } from 'react'
import { Button, Input, Space, Spin, Tooltip } from 'antd'
import { SendOutlined, ClearOutlined, LoadingOutlined } from '@ant-design/icons'
import { useChatStore } from '@/hooks/useChatStore'
import { cookAIService } from '@/services/cookAIService'
import styles from '@/styles/ChatBox.module.css'

interface ChatBoxProps {
  onSendMessage?: (message: string) => void
}

export const ChatBox: FC<ChatBoxProps> = ({ onSendMessage }) => {
  const [inputValue, setInputValue] = useState('')
  const [isStreaming, setIsStreaming] = useState(false)
  const { messages, loading, addMessage, clearMessages, setLoading } = useChatStore()
  const messagesEndRef = useRef<HTMLDivElement>(null)

  // 自动滚动到底部
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // 处理发送消息
  const handleSendMessage = async () => {
    if (!inputValue.trim()) return

    // 添加用户消息
    const userMessage = {
      id: `msg-${Date.now()}`,
      role: 'user' as const,
      content: inputValue,
      timestamp: new Date(),
    }

    addMessage(userMessage)
    setInputValue('')
    setLoading(true)

    try {
      // 创建 AI 消息占位符
      const aiMessageId = `msg-${Date.now()}-ai`
      const aiMessage = {
        id: aiMessageId,
        role: 'assistant' as const,
        content: '',
        timestamp: new Date(),
      }
      addMessage(aiMessage)

      // 流式获取 AI 回复
      setIsStreaming(true)
      let fullContent = ''

      await cookAIService.streamMessage(inputValue, (chunk) => {
        fullContent += chunk
        // 更新最后一条消息的内容
        // 这里实际应该使用 store 的更新方法，这是简化示例
        console.log('Chunk:', chunk)
      })

      // 获取最终回复
      const reply = await cookAIService.sendMessage(inputValue)

      // 添加 AI 回复
      addMessage({
        id: aiMessageId,
        role: 'assistant',
        content: reply || fullContent || '抱歉，我没有生成有效的回复。',
        timestamp: new Date(),
      })

      onSendMessage?.(inputValue)
    } catch (error) {
      console.error('发送消息失败:', error)
      addMessage({
        id: `msg-${Date.now()}-error`,
        role: 'assistant',
        content: '抱歉，发送消息出错了。请稍后重试。',
        timestamp: new Date(),
      })
    } finally {
      setLoading(false)
      setIsStreaming(false)
    }
  }

  // 处理清空聊天
  const handleClear = () => {
    if (messages.length > 0) {
      clearMessages()
    }
  }

  return (
    <div className={styles.chatBox}>
      {/* 消息列表 */}
      <div className={styles.messagesList}>
        {messages.length === 0 ? (
          <div className={styles.emptyState}>
            <h2>👋 欢迎使用 CookAI</h2>
            <p>开始提问吧！可以问我：</p>
            <ul>
              <li>怎样做红烧肉？</li>
              <li>有番茄和鸡蛋，能做什么菜？</li>
              <li>如何快速做晚餐？</li>
              <li>土豆的切菜技巧</li>
            </ul>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`${styles.message} ${styles[msg.role]}`}
            >
              <div className={styles.messageContent}>
                {msg.content}
              </div>
              <div className={styles.messageTime}>
                {msg.timestamp.toLocaleTimeString()}
              </div>
            </div>
          ))
        )}

        {isStreaming && (
          <div className={`${styles.message} ${styles.assistant}`}>
            <Spin indicator={<LoadingOutlined />} size="small" /> 思考中...
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* 输入区域 */}
      <div className={styles.inputArea}>
        <Space.Compact style={{ width: '100%' }}>
          <Input
            placeholder="输入问题... 例如: 怎样做番茄鸡蛋面？"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onPressEnter={handleSendMessage}
            disabled={loading}
            allowClear
          />
          <Tooltip title="发送">
            <Button
              type="primary"
              icon={<SendOutlined />}
              onClick={handleSendMessage}
              loading={loading}
              disabled={!inputValue.trim() || loading}
            />
          </Tooltip>
          <Tooltip title="清空">
            <Button
              icon={<ClearOutlined />}
              onClick={handleClear}
              disabled={messages.length === 0}
            />
          </Tooltip>
        </Space.Compact>
      </div>
    </div>
  )
}
