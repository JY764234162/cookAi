/**
 * 聊天区：全宽消息流（AI 无气泡平铺）+ 底部居中大输入框
 */
import { FC, useState, useRef, useEffect, useMemo } from 'react'
import { Button, Input, Modal, Spin, Tag, Tooltip, message } from 'antd'
import {
  ArrowUpOutlined,
  LoadingOutlined,
  CopyOutlined,
  CheckOutlined,
  EditOutlined,
} from '@ant-design/icons'
import MarkdownIt from 'markdown-it'
import { useChatStore } from '@/hooks/useChatStore'
import { cookAIService } from '@/services/cookAIService'
import styles from '@/styles/ChatBox.module.css'

const { TextArea } = Input

interface ChatBoxProps {
  onSendMessage?: (message: string) => void
}

// markdown 渲染器（html: false 默认不渲染内嵌 HTML，安全）
const md = new MarkdownIt({ linkify: true, breaks: true })

export const ChatBox: FC<ChatBoxProps> = ({ onSendMessage }) => {
  const [inputValue, setInputValue] = useState('')
  const [copiedId, setCopiedId] = useState<string | null>(null)
  // 中断待确认（Human-in-the-loop）
  const [pendingInterrupt, setPendingInterrupt] = useState<{
    question: string
    content: string
    category: string
  } | null>(null)
  const [resuming, setResuming] = useState(false)
  // 编辑历史消息（时光回溯）
  const [editing, setEditing] = useState<{ index: number; value: string } | null>(null)
  const { messages, loading, initializing, addMessage, updateMessage, setMessages, setLoading } =
    useChatStore()
  const messagesEndRef = useRef<HTMLDivElement>(null)

  // 自动滚动到底部
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  // 处理发送消息（流式）
  const handleSendMessage = async () => {
    const text = inputValue.trim()
    if (!text || loading) return

    addMessage({
      id: `msg-${Date.now()}`,
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    })
    setInputValue('')
    setLoading(true)

    // AI 消息占位（首个 chunk 到达前由「思考中」指示）
    const aiMessageId = `msg-${Date.now()}-ai`
    addMessage({
      id: aiMessageId,
      role: 'assistant',
      content: '',
      timestamp: new Date().toISOString(),
    })

    try {
      let fullContent = ''
      await cookAIService.streamMessage(text, (chunk) => {
        fullContent += chunk
        updateMessage(aiMessageId, fullContent)
      })

      if (!fullContent) {
        updateMessage(aiMessageId, '')
        // 流为空可能是图进入了中断状态（等待人工确认）
        const pending = await cookAIService.getPendingInterrupt(cookAIService.currentSessionId)
        if (pending.interrupted && pending.payload) {
          setPendingInterrupt(pending.payload)
        } else {
          updateMessage(aiMessageId, '抱歉，我没有生成有效的回复。')
        }
      }
      onSendMessage?.(text)
    } catch (error) {
      console.error('发送消息失败:', error)
      updateMessage(aiMessageId, '抱歉，请求出错了。请确认后端服务已启动后重试。')
    } finally {
      setLoading(false)
    }
  }

  // 中断确认：恢复图执行
  const handleResume = async (approved: boolean) => {
    setResuming(true)
    try {
      const reply = await cookAIService.resumeMessage(cookAIService.currentSessionId, approved)
      addMessage({
        id: `msg-${Date.now()}-ai`,
        role: 'assistant',
        content: reply,
        timestamp: new Date().toISOString(),
      })
    } catch (error) {
      console.error('恢复中断失败:', error)
      message.error('操作失败，请重试')
    } finally {
      setPendingInterrupt(null)
      setResuming(false)
    }
  }

  // 时光回溯：编辑历史消息，从该 checkpoint 分叉重跑
  const handleRollback = async () => {
    if (!editing || !editing.value.trim()) return
    const { index, value } = editing
    const newText = value.trim()
    setEditing(null)
    setLoading(true)

    try {
      const reply = await cookAIService.rollback(cookAIService.currentSessionId, index, newText)

      // 本地消息截断到回滚点，追加编辑后的新对话
      setMessages(useChatStore.getState().messages.slice(0, index))
      addMessage({
        id: `msg-${Date.now()}`,
        role: 'user',
        content: newText,
        timestamp: new Date().toISOString(),
      })
      if (reply) {
        addMessage({
          id: `msg-${Date.now()}-ai`,
          role: 'assistant',
          content: reply,
          timestamp: new Date().toISOString(),
        })
      } else {
        // 分叉后进入中断
        const pending = await cookAIService.getPendingInterrupt(cookAIService.currentSessionId)
        if (pending.interrupted && pending.payload) {
          setPendingInterrupt(pending.payload)
        }
      }
    } catch (error: any) {
      console.error('回溯失败:', error)
      message.error(error.response?.data?.detail || '回溯失败，请重试')
    } finally {
      setLoading(false)
    }
  }

  // 复制 AI 回复
  const handleCopy = async (msgId: string, content: string) => {
    try {
      await navigator.clipboard.writeText(content)
      setCopiedId(msgId)
      setTimeout(() => setCopiedId(null), 1500)
    } catch {
      message.error('复制失败')
    }
  }

  // assistant 消息渲染为 markdown，user 消息保持纯文本
  const renderedMessages = useMemo(
    () =>
      messages.map((msg) => ({
        ...msg,
        html: msg.role === 'assistant' ? md.render(msg.content) : null,
      })),
    [messages]
  )

  // 「思考中」指示：等待中且最后一条 AI 消息还没有内容
  const lastMessage = messages[messages.length - 1]
  const showThinking =
    loading && (!lastMessage || lastMessage.role !== 'assistant' || !lastMessage.content)

  // 流式输出中：最后一条 AI 消息有内容但未结束，显示光标
  const isStreaming =
    loading && !!lastMessage && lastMessage.role === 'assistant' && !!lastMessage.content

  return (
    <div className={styles.chatBox}>
      {/* 消息流 */}
      <div className={styles.messagesList}>
        <div className={styles.messagesInner}>
          {initializing ? (
            /* 首次恢复会话中：显示加载态，避免空状态闪烁 */
            <div className={styles.initializing}>
              <Spin indicator={<LoadingOutlined />} />
            </div>
          ) : messages.length === 0 ? (
            <div className={styles.emptyState}>
              <div className={styles.emptyIcon}>🍳</div>
              <h2>今天想做什么菜？</h2>
              <div className={styles.emptyHints}>
                <span onClick={() => setInputValue('红烧肉怎么做？')}>红烧肉怎么做？</span>
                <span onClick={() => setInputValue('我有番茄和鸡蛋，能做什么菜？')}>
                  我有番茄和鸡蛋，能做什么菜？
                </span>
                <span onClick={() => setInputValue('推荐几个素菜')}>推荐几个素菜</span>
                <span onClick={() => setInputValue('红烧肉多少卡？')}>红烧肉多少卡？</span>
              </div>
            </div>
          ) : (
            renderedMessages.map((msg, index) =>
              msg.html !== null ? (
                /* AI 消息：全宽无气泡（流式占位期间内容为空则不渲染块） */
                msg.content === '' ? null : (
                  <div key={msg.id} className={styles.aiMessage}>
                    <div
                      className={`${styles.markdown} ${
                        isStreaming && msg.id === lastMessage?.id ? styles.streaming : ''
                      }`}
                      dangerouslySetInnerHTML={{ __html: msg.html }}
                    />
                    <div className={styles.messageActions}>
                      <Tooltip title={copiedId === msg.id ? '已复制' : '复制'}>
                        <Button
                          type="text"
                          size="small"
                          icon={copiedId === msg.id ? <CheckOutlined /> : <CopyOutlined />}
                          onClick={() => handleCopy(msg.id, msg.content)}
                        />
                      </Tooltip>
                      <span className={styles.messageTime}>
                        {new Date(msg.timestamp).toLocaleTimeString([], {
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                      </span>
                    </div>
                  </div>
                )
              ) : (
                /* 用户消息：右侧气泡（hover 显示编辑按钮，触发时光回溯） */
                <div key={msg.id} className={styles.userMessage}>
                  <Tooltip title="编辑并从此处重新对话">
                    <Button
                      type="text"
                      size="small"
                      icon={<EditOutlined />}
                      className={styles.editButton}
                      onClick={() => setEditing({ index, value: msg.content })}
                    />
                  </Tooltip>
                  <div className={styles.userBubble}>{msg.content}</div>
                </div>
              )
            )
          )}

          {/* 中断确认卡片（Human-in-the-loop） */}
          {pendingInterrupt && (
            <div className={styles.interruptCard}>
              <div className={styles.interruptQuestion}>⏸️ {pendingInterrupt.question}</div>
              <div className={styles.interruptContent}>
                <Tag color="orange">{pendingInterrupt.category}</Tag>
                {pendingInterrupt.content}
              </div>
              <div className={styles.interruptActions}>
                <Button
                  type="primary"
                  size="small"
                  loading={resuming}
                  onClick={() => handleResume(true)}
                >
                  确认记住
                </Button>
                <Button size="small" disabled={resuming} onClick={() => handleResume(false)}>
                  不用了
                </Button>
              </div>
            </div>
          )}

          {showThinking && (
            <div className={styles.aiMessage}>
              <div className={styles.thinkingBox}>
                <span className={styles.thinkingIcon}>🍳</span>
                <span className={styles.typingDots}>
                  <i />
                  <i />
                  <i />
                </span>
                <span className={styles.thinkingText}>正在为你翻菜谱</span>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>
      </div>

      {/* 底部输入区（居中限宽） */}
      <div className={styles.inputArea}>
        <div className={styles.inputInner}>
          <div className={styles.inputBox}>
            <TextArea
              placeholder="输入问题，比如：红烧肉怎么做？"
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onPressEnter={(e) => {
                if (!e.shiftKey) {
                  e.preventDefault()
                  handleSendMessage()
                }
              }}
              autoSize={{ minRows: 1, maxRows: 6 }}
              variant="borderless"
            />
            <Button
              type="primary"
              shape="circle"
              icon={<ArrowUpOutlined />}
              onClick={handleSendMessage}
              loading={loading}
              disabled={!inputValue.trim() || loading}
              className={styles.sendButton}
            />
          </div>
          <div className={styles.disclaimer}>内容由 AI 生成，请注意核实重要信息</div>
        </div>
      </div>

      {/* 编辑历史消息（时光回溯） */}
      <Modal
        title="编辑消息并重新对话"
        open={editing !== null}
        onOk={handleRollback}
        onCancel={() => setEditing(null)}
        okText="重新发送"
        cancelText="取消"
      >
        <div className={styles.editHint}>
          将从这条消息处回溯，之后的历史会被新的对话分支替代。
        </div>
        <TextArea
          value={editing?.value ?? ''}
          onChange={(e) => setEditing((prev) => prev && { ...prev, value: e.target.value })}
          autoSize={{ minRows: 2, maxRows: 6 }}
          maxLength={500}
        />
      </Modal>
    </div>
  )
}
