/**
 * 聊天区：全宽消息流（AI 无气泡平铺）+ 底部居中大输入框
 */
import { FC, useState, useRef, useEffect, useLayoutEffect, useMemo } from 'react'
import { Button, Checkbox, Input, Modal, Spin, Tag, Tooltip, message } from 'antd'
import {
  ArrowUpOutlined,
  LoadingOutlined,
  CopyOutlined,
  CheckOutlined,
  EditOutlined,
  DeleteOutlined,
  LikeOutlined,
  LikeFilled,
  DislikeOutlined,
  DislikeFilled,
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

// 消息时间：今天 19:10 / 昨天 19:10 / 前天 19:10 / 11月22日 19:10
const formatMessageTime = (iso: string): string => {
  const d = new Date(iso)
  const time = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  const now = new Date()
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const startOfDay = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const diffDays = Math.round((startOfToday - startOfDay) / 86400000)
  if (diffDays <= 0) return time
  if (diffDays === 1) return `昨天 ${time}`
  if (diffDays === 2) return `前天 ${time}`
  return `${d.getMonth() + 1}月${d.getDate()}日 ${time}`
}

/**
 * 流式渲染节流：chunk 先攒进 buffer，requestAnimationFrame 每帧最多刷新一次 DOM
 * （避免每个 chunk 都触发整段 markdown 重渲染）；finish 取消挂起帧并强制最终刷新
 */
const createStreamRenderer = (flush: (content: string) => void) => {
  let buffer = ''
  let rafId = 0
  return {
    push(chunk: string) {
      buffer += chunk
      if (!rafId) {
        rafId = requestAnimationFrame(() => {
          rafId = 0
          flush(buffer)
        })
      }
    },
    /** 取消挂起的帧并强制刷新，返回累积的完整内容 */
    finish(): string {
      if (rafId) {
        cancelAnimationFrame(rafId)
        rafId = 0
      }
      flush(buffer)
      return buffer
    },
  }
}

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
  // 点踩反馈：待填原因的目标消息
  const [dislikeTarget, setDislikeTarget] = useState<{
    id: string
    content: string
    userContent: string
  } | null>(null)
  const [dislikeReason, setDislikeReason] = useState('')
  // 编辑历史消息（时光回溯）
  const [editing, setEditing] = useState<{ index: number; value: string } | null>(null)
  // 删除模式：按问答对勾选删除
  const [deleteMode, setDeleteMode] = useState(false)
  const [selectedPairs, setSelectedPairs] = useState<Set<string>>(new Set())
  const [deleting, setDeleting] = useState(false)
  const {
    messages,
    loading,
    initializing,
    addMessage,
    updateMessage,
    setMessages,
    setLoading,
    hasMore,
    loadingMore,
    loadMoreMessages,
    messageOffset,
    adjustLoadedCount,
    resetLoadedCount,
    setMessageUsage,
    setMessageFeedback,
    touchSession,
    currentSessionId,
  } = useChatStore()
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const messagesListRef = useRef<HTMLDivElement>(null)
  const prevScrollHeightRef = useRef<number>(0)
  // 向上分页加载期间保持视口位置（补偿消息插入和加载指示器的高度变化）
  const preserveScrollRef = useRef(false)
  // 会话初次加载标记：跳底用 instant（无动画），避免平滑滚动过程中误触发向上分页
  const isFirstScrollRef = useRef(true)
  // 跟随滚动：true 时新内容到达自动吸底；用户向上滚动解除，滚回底部恢复
  const followScrollRef = useRef(true)
  // 程序触发的滚动进行中（平滑动画的中间位置不算用户离开底部）
  const programmaticScrollRef = useRef(false)

  // 切换会话后重置：下次跳底重新用 instant，并恢复跟随
  useEffect(() => {
    isFirstScrollRef.current = true
    followScrollRef.current = true
  }, [currentSessionId])

  // 自动滚动到底部（向上分页加载时跳过；仅在跟随状态下吸底）
  useEffect(() => {
    if (preserveScrollRef.current || prevScrollHeightRef.current > 0) return
    if (initializing) return // 等会话历史加载完再跳底
    if (!followScrollRef.current && !isFirstScrollRef.current) return
    if (isFirstScrollRef.current) {
      // 会话初次加载：等一帧布局稳定后直接瞬移到底部（无动画，避免误触发向上分页）
      isFirstScrollRef.current = false
      requestAnimationFrame(() => {
        const el = messagesListRef.current
        if (el) el.scrollTop = el.scrollHeight
      })
    } else {
      programmaticScrollRef.current = true
      // 流式输出中即时吸底（平滑动画追不上 chunk），其余场景平滑滚动
      messagesEndRef.current?.scrollIntoView({ behavior: loading ? 'auto' : 'smooth' })
    }
  }, [messages, loading, initializing])

  // 用户滚轮/触摸时立即接管滚动（取消程序滚动标记，后续滚动事件按用户行为处理）
  useEffect(() => {
    const el = messagesListRef.current
    if (!el) return
    const onUserScroll = () => {
      programmaticScrollRef.current = false
    }
    el.addEventListener('wheel', onUserScroll, { passive: true })
    el.addEventListener('touchmove', onUserScroll, { passive: true })
    return () => {
      el.removeEventListener('wheel', onUserScroll)
      el.removeEventListener('touchmove', onUserScroll)
    }
  }, [])

  // 向上滚动到上方 1/4 区域时提前加载更早一页历史（位置保持逻辑保证视口不跳动）
  const handleScroll = () => {
    const el = messagesListRef.current
    if (!el) return
    // 跟随状态：到底部恢复跟随；非程序滚动离开底部则解除跟随
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 40
    if (atBottom) {
      followScrollRef.current = true
      programmaticScrollRef.current = false
    } else if (!programmaticScrollRef.current) {
      followScrollRef.current = false
    }
    if (initializing) return // 会话恢复期间不响应
    const maxScroll = el.scrollHeight - el.clientHeight
    if (maxScroll > 0 && el.scrollTop < maxScroll / 4 && hasMore && !loadingMore && !loading) {
      prevScrollHeightRef.current = el.scrollHeight
      preserveScrollRef.current = true
      loadMoreMessages()
    }
  }

  // 加载期间保持视口位置：每次渲染后在绘制前补偿高度差
  // （消息前插、加载指示器出现/消失都会改变 scrollHeight），用户看不到跳动
  useLayoutEffect(() => {
    const el = messagesListRef.current
    if (!el || !preserveScrollRef.current) return
    const diff = el.scrollHeight - prevScrollHeightRef.current
    if (diff !== 0) {
      el.scrollTop += diff
      prevScrollHeightRef.current = el.scrollHeight
    }
  })

  // 加载结束后退出保持状态。注意必须声明在自动滚动 effect 之后：
  // 同一次提交中自动滚动 effect 先执行（此时标记仍有效而跳过滚动），这里再清除
  useEffect(() => {
    if (!loadingMore && preserveScrollRef.current) {
      preserveScrollRef.current = false
      prevScrollHeightRef.current = 0
    }
  }, [loadingMore])

  // 处理发送消息（流式）
  const handleSendMessage = async () => {
    const text = inputValue.trim()
    if (!text || loading) return

    followScrollRef.current = true // 发消息强制回到底部并恢复跟随
    touchSession(currentSessionId) // 会话立即归入「今天」分组并置顶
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
    // 新问答对（user + ai）将落库，计入已加载数
    adjustLoadedCount(2)

    const renderer = createStreamRenderer((c) => updateMessage(aiMessageId, c))
    try {
      await cookAIService.streamMessage(
        text,
        renderer.push,
        (usage) => setMessageUsage(aiMessageId, usage)
      )
      const fullContent = renderer.finish()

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
      renderer.finish() // 取消挂起的帧，避免覆盖错误提示
      updateMessage(aiMessageId, '抱歉，请求出错了。请确认后端服务已启动后重试。')
    } finally {
      setLoading(false)
    }
  }

  // 中断确认：恢复图执行（回传确认的记忆内容，后端以此为准写入）
  const handleResume = async (approved: boolean) => {
    setResuming(true)
    try {
      const memory = pendingInterrupt
        ? { content: pendingInterrupt.content, category: pendingInterrupt.category }
        : undefined
      const reply = await cookAIService.resumeMessage(
        cookAIService.currentSessionId,
        approved,
        memory
      )
      addMessage({
        id: `msg-${Date.now()}-ai`,
        role: 'assistant',
        content: reply,
        timestamp: new Date().toISOString(),
      })
      adjustLoadedCount(1)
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
    followScrollRef.current = true // 回溯重跑强制回到底部并恢复跟随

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
      // 回溯后已加载数 = 窗口内保留的旧消息 + 新问答对
      resetLoadedCount(index + 2)

      const renderer = createStreamRenderer((c) => updateMessage(aiMessageId, c))
      await cookAIService.rollbackStream(
        cookAIService.currentSessionId,
        messageOffset + index, // 全局索引（分页后窗口内索引需加偏移）
        newText,
        renderer.push,
        (usage) => setMessageUsage(aiMessageId, usage)
      )
      const fullContent = renderer.finish()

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

  // 提交反馈：rating 0 = 取消
  const submitFeedback = async (
    target: { id: string; content: string },
    userContent: string,
    rating: 1 | -1 | 0,
    reason?: string
  ) => {
    try {
      await cookAIService.setFeedback(currentSessionId, {
        user_content: userContent,
        assistant_content: target.content,
        rating,
        reason,
      })
      setMessageFeedback(target.id, rating === 0 ? null : rating)
      if (rating === -1) message.success('感谢反馈，我们会持续改进')
    } catch (error) {
      console.error('提交反馈失败:', error)
      message.error('反馈提交失败，请重试')
    }
  }

  // 👍 直接提交；👎 弹窗可补充原因；再点已选中的 = 取消
  const handleFeedback = (
    msg: { id: string; content: string; feedback?: 1 | -1 | null },
    index: number,
    rating: 1 | -1
  ) => {
    // 前一条用户消息作为提问快照
    let userContent = ''
    for (let i = index - 1; i >= 0; i--) {
      if (messages[i].role === 'user') {
        userContent = messages[i].content
        break
      }
    }
    if (msg.feedback === rating) {
      submitFeedback(msg, userContent, 0)
      return
    }
    if (rating === 1) {
      submitFeedback(msg, userContent, 1)
    } else {
      setDislikeReason('')
      setDislikeTarget({ id: msg.id, content: msg.content, userContent })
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
      // 实际删除的条数（marker 替换不占新位）同步到已加载计数
      adjustLoadedCount(-removeIds.size)
      message.success(`已删除 ${chosen.length} 组问答`)
      exitDeleteMode()
    } catch (error) {
      console.error('删除失败:', error)
      message.error('删除失败，请重试')
    } finally {
      setDeleting(false)
    }
  }

  // 最后一条用户消息索引：只有它允许编辑（编辑后其后的消息都会被清空重跑）
  const lastUserIndex = useMemo(() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === 'user') return i
    }
    return -1
  }, [messages])

  // 单条消息渲染（普通模式与删除模式共用）
  const renderMessage = (msg: (typeof renderedMessages)[number], index: number) =>
    msg.role === 'marker' ? (
      /* 删除占位标记：原位置显示删除条数 */
      <div key={msg.id} className={styles.deletionMarker}>
        <span>你删除了 {msg.content} 条消息</span>
      </div>
    ) : msg.html !== null ? (
      /* AI 消息：全宽无气泡（流式占位期间内容为空则不渲染块；流式输出中不显示操作区） */
      msg.content === '' ? null : (
        <div key={msg.id} className={styles.aiMessage}>
          <div
            className={`${styles.markdown} ${
              isStreaming && msg.id === lastMessage?.id ? styles.streaming : ''
            }`}
            dangerouslySetInnerHTML={{ __html: msg.html }}
          />
          {!(isStreaming && msg.id === lastMessage?.id) && (
            <div className={styles.messageActions}>
              <Tooltip title={copiedId === msg.id ? '已复制' : '复制'}>
                <Button
                  type="text"
                  size="small"
                  icon={copiedId === msg.id ? <CheckOutlined /> : <CopyOutlined />}
                  onClick={() => handleCopy(msg.id, msg.content)}
                />
              </Tooltip>
              <Tooltip title={msg.feedback === 1 ? '取消点赞' : '有帮助'}>
                <Button
                  type="text"
                  size="small"
                  icon={msg.feedback === 1 ? <LikeFilled /> : <LikeOutlined />}
                  onClick={() => handleFeedback(msg, index, 1)}
                />
              </Tooltip>
              <Tooltip title={msg.feedback === -1 ? '取消点踩' : '不准确'}>
                <Button
                  type="text"
                  size="small"
                  icon={msg.feedback === -1 ? <DislikeFilled /> : <DislikeOutlined />}
                  onClick={() => handleFeedback(msg, index, -1)}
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
              {msg.usage && (
                <Tooltip
                  title={`输入 ${msg.usage.input_tokens} / 输出 ${msg.usage.output_tokens} tokens`}
                >
                  <span className={styles.messageTime}>
                    {msg.usage.input_tokens + msg.usage.output_tokens} tokens
                  </span>
                </Tooltip>
              )}
              <span className={styles.messageTime}>{formatMessageTime(msg.timestamp)}</span>
            </div>
          )}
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
      /* 用户消息：右侧气泡 + 下方操作区（复制/编辑/删除） */
      <div key={msg.id} className={styles.userMessage}>
        <div className={styles.userBubble}>{msg.content}</div>
        <div className={styles.userActions}>
          <Tooltip title={copiedId === msg.id ? '已复制' : '复制'}>
            <Button
              type="text"
              size="small"
              icon={copiedId === msg.id ? <CheckOutlined /> : <CopyOutlined />}
              onClick={() => handleCopy(msg.id, msg.content)}
            />
          </Tooltip>
          {index === lastUserIndex && (
            <Tooltip title="编辑并从此处重新对话">
              <Button
                type="text"
                size="small"
                icon={<EditOutlined />}
                onClick={() => setEditing({ index, value: msg.content })}
              />
            </Tooltip>
          )}
          <Tooltip title="删除（按问答对）">
            <Button
              type="text"
              size="small"
              icon={<DeleteOutlined />}
              onClick={() => setDeleteMode(true)}
            />
          </Tooltip>
          <span className={styles.messageTime}>{formatMessageTime(msg.timestamp)}</span>
        </div>
      </div>
    )

  return (
    <div className={styles.chatBox}>
      {/* 消息流 */}
      <div className={styles.messagesList} ref={messagesListRef} onScroll={handleScroll}>
        <div className={styles.messagesInner}>
          {/* 向上分页加载指示 */}
          {loadingMore && (
            <div className={styles.loadingMore}>
              <Spin indicator={<LoadingOutlined />} size="small" />
              <span>加载更早的消息...</span>
            </div>
          )}
          {!hasMore && messages.length >= 10 && !initializing && (
            <div className={styles.noMore}>没有更早的消息了</div>
          )}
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
                {/* 每个意图一条引导案例 */}
                <span onClick={() => setInputValue('我要做可乐鸡翅，一步步教我')}>
                  我要做可乐鸡翅，一步步教我
                </span>
                <span onClick={() => setInputValue('红烧肉怎么做？')}>红烧肉怎么做？</span>
                <span onClick={() => setInputValue('炒糖色用什么火候？')}>炒糖色用什么火候？</span>
                <span onClick={() => setInputValue('红烧肉多少卡？')}>红烧肉多少卡？</span>
                <span onClick={() => setInputValue('我有番茄和鸡蛋，能做什么菜？')}>
                  我有番茄和鸡蛋，能做什么菜？
                </span>
                <span onClick={() => setInputValue('推荐几个素菜')}>推荐几个素菜</span>
                <span onClick={() => setInputValue('帮我记住我不吃香菜')}>帮我记住我不吃香菜</span>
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

      {/* 点踩反馈：可补充原因（跳过/关闭也会记录点踩） */}
      <Modal
        title="这条回答哪里有问题？"
        open={dislikeTarget !== null}
        okText="提交"
        cancelText="跳过"
        onOk={() => {
          if (dislikeTarget) {
            submitFeedback(
              dislikeTarget,
              dislikeTarget.userContent,
              -1,
              dislikeReason.trim() || undefined
            )
          }
          setDislikeTarget(null)
        }}
        onCancel={() => {
          // 跳过/关闭：不填原因也记录点踩
          if (dislikeTarget) submitFeedback(dislikeTarget, dislikeTarget.userContent, -1)
          setDislikeTarget(null)
        }}
      >
        <TextArea
          placeholder="可选：说说哪里不对，比如答案错误、步骤不完整……"
          value={dislikeReason}
          onChange={(e) => setDislikeReason(e.target.value)}
          autoSize={{ minRows: 3, maxRows: 6 }}
          maxLength={500}
        />
      </Modal>
    </div>
  )
}
