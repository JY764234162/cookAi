/**
 * 聊天区：全宽消息流（AI 无气泡平铺）+ 底部居中大输入框
 */
import { FC, useState, useRef, useEffect, useMemo } from 'react'
import { Button, Checkbox, Input, Spin, Tag, Tooltip, message } from 'antd'
import {
  ArrowUpOutlined,
  LoadingOutlined,
  CopyOutlined,
  CheckOutlined,
  EditOutlined,
  DeleteOutlined,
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
  // 删除模式：按问答对勾选删除
  const [deleteMode, setDeleteMode] = useState(false)
  const [selectedPairs, setSelectedPairs] = useState<Set<string>>(new Set())
  const [deleting, setDeleting] = useState(false)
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

  // 时光回溯：编辑历史消息，从该 checkpoint 分叉流式重跑
  const handleRollback = async () => {
    if (!editing || !editing.value.trim()) return
    const { index, value } = editing
    const newText = value.trim()
    setEditing(null)
    setLoading(true)

    try {
      // 本地：清空该消息之后的历史，替换为编辑后的提问 + 空占位
      setMessages(useChatStore.getState().messages.slice(0, index))
      addMessage({
        id: `msg-${Date.now()}`,
        role: 'user',
        content: newText,
        timestamp: new Date().toISOString(),
      })
      const aiMessageId = `msg-${Date.now()}-ai`
      addMessage({
        id: aiMessageId,
        role: 'assistant',
        content: '',
        timestamp: new Date().toISOString(),
      })

      let fullContent = ''
      await cookAIService.rollbackStream(
        cookAIService.currentSessionId,
        index,
        newText,
        (chunk) => {
          fullContent += chunk
          updateMessage(aiMessageId, fullContent)
        }
      )

      if (!fullContent) {
        updateMessage(aiMessageId, '')
        // 分叉后可能进入中断状态
        const pending = await cookAIService.getPendingInterrupt(cookAIService.currentSessionId)
        if (pending.interrupted && pending.payload) {
          setPendingInterrupt(pending.payload)
        } else {
          updateMessage(aiMessageId, '抱歉，我没有生成有效的回复。')
        }
      }
    } catch (error: any) {
      console.error('回溯失败:', error)
      message.error(error.message || '回溯失败，请重试')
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

  // 问答对分组：user + 紧随其后的 assistant 为一组；落单消息单独一组
  // 勾选单位是组（勾选问题或答案都会选中整组，保证删除最小单位是完整问答对）
  const messagePairs = useMemo(() => {
    const result: { key: string; indices: number[] }[] = []
    let i = 0
    while (i < messages.length) {
      if (messages[i].role === 'user' && messages[i + 1]?.role === 'assistant') {
        result.push({ key: `pair-${messages[i].id}`, indices: [i, i + 1] })
        i += 2
      } else {
        result.push({ key: `single-${messages[i].id}`, indices: [i] })
        i += 1
      }
    }
    return result
  }, [messages])

  const togglePair = (key: string) => {
    setSelectedPairs((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  const exitDeleteMode = () => {
    setDeleteMode(false)
    setSelectedPairs(new Set())
  }

  // 删除选中的问答对（后端从 checkpoint 删除 + 本地移除）
  const handleDeletePairs = async () => {
    setDeleting(true)
    try {
      const chosen = messagePairs.filter((p) => selectedPairs.has(p.key))
      const pairs = chosen.map((p) => {
        const msgs = p.indices.map((i) => messages[i])
        return {
          user_content: msgs.find((m) => m.role === 'user')?.content ?? null,
          assistant_content: msgs.find((m) => m.role === 'assistant')?.content ?? null,
        }
      })

      await cookAIService.deleteMessages(cookAIService.currentSessionId, pairs)

      // 本地更新：每组第一条替换为删除标记（保持原位），其余移除
      const markerCountById = new Map<string, number>()
      const removeIds = new Set<string>()
      chosen.forEach((p) => {
        const ids = p.indices.map((i) => messages[i].id)
        markerCountById.set(ids[0], ids.length)
        ids.slice(1).forEach((id) => removeIds.add(id))
      })
      setMessages(
        messages
          .filter((m) => !removeIds.has(m.id))
          .map((m) =>
            markerCountById.has(m.id)
              ? { ...m, role: 'marker' as const, content: String(markerCountById.get(m.id)) }
              : m
          )
      )
      message.success(`已删除 ${chosen.length} 组问答`)
      exitDeleteMode()
    } catch (error) {
      console.error('删除失败:', error)
      message.error('删除失败，请重试')
    } finally {
      setDeleting(false)
    }
  }

  // 单条消息渲染（普通模式与删除模式共用）
  const renderMessage = (msg: (typeof renderedMessages)[number], index: number) =>
    msg.role === 'marker' ? (
      /* 删除占位标记：原位置显示删除条数 */
      <div key={msg.id} className={styles.deletionMarker}>
        <span>你删除了 {msg.content} 条消息</span>
      </div>
    ) : msg.html !== null ? (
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
            <Tooltip title="删除（按问答对）">
              <Button
                type="text"
                size="small"
                icon={<DeleteOutlined />}
                onClick={() => setDeleteMode(true)}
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
    ) : editing?.index === index ? (
      /* 编辑态：消息原地变为输入框，操作按钮在下方 */
      <div key={msg.id} className={styles.userMessage}>
        <div className={styles.editBox}>
          <TextArea
            value={editing.value}
            onChange={(e) => setEditing({ index, value: e.target.value })}
            onPressEnter={(e) => {
              if (!e.shiftKey) {
                e.preventDefault()
                handleRollback()
              }
            }}
            autoSize={{ minRows: 1, maxRows: 6 }}
            variant="borderless"
            autoFocus
          />
          <div className={styles.editActions}>
            <span className={styles.editHintInline}>将从这里重新对话，之后的历史会被替代</span>
            <Button size="small" onClick={() => setEditing(null)}>
              取消
            </Button>
            <Button
              size="small"
              type="primary"
              onClick={handleRollback}
              disabled={!editing.value.trim()}
            >
              重新发送
            </Button>
          </div>
        </div>
      </div>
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
          ) : deleteMode ? (
            /* 删除模式：按问答对分组勾选（勾问题或答案都会选中整对；删除标记不可选） */
            messagePairs.map((pair) => {
              const isMarkerGroup = messages[pair.indices[0]]?.role === 'marker'
              return (
                <div key={pair.key} className={styles.pairRow}>
                  {!isMarkerGroup && (
                    <Checkbox
                      checked={selectedPairs.has(pair.key)}
                      onChange={() => togglePair(pair.key)}
                    />
                  )}
                  <div className={styles.pairContent}>
                    {pair.indices.map((i) => renderMessage(renderedMessages[i], i))}
                  </div>
                </div>
              )
            })
          ) : (
            renderedMessages.map((msg, index) => renderMessage(msg, index))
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

      {/* 底部区域：删除模式显示确认操作区，否则显示输入框 */}
      {deleteMode ? (
        <div className={styles.inputArea}>
          <div className={styles.inputInner}>
            <div className={styles.deleteConfirmBox}>
              <div className={styles.deleteConfirmInfo}>
                <DeleteOutlined className={styles.deleteConfirmIcon} />
                <div className={styles.deleteConfirmText}>
                  <span className={styles.deleteConfirmTitle}>
                    {selectedPairs.size > 0
                      ? `已选 ${selectedPairs.size} 组问答`
                      : '勾选要删除的问答'}
                  </span>
                  <span className={styles.deleteConfirmHint}>
                    勾选问题或答案都会选中整对，删除后不可恢复
                  </span>
                </div>
              </div>
              <div className={styles.deleteConfirmActions}>
                <Button onClick={exitDeleteMode}>取消</Button>
                <Button
                  danger
                  type="primary"
                  icon={<DeleteOutlined />}
                  disabled={selectedPairs.size === 0}
                  loading={deleting}
                  onClick={handleDeletePairs}
                >
                  删除{selectedPairs.size > 0 ? ` ${selectedPairs.size} 组问答` : ''}
                </Button>
              </div>
            </div>
          </div>
        </div>
      ) : (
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
      )}
    </div>
  )
}
