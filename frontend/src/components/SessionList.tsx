/**
 * 会话列表：新建 / 切换 / 重命名 / 删除，按时间分组（今天/昨天/一周内/一月内/更早）
 */
import { FC, useCallback, useEffect, useState } from 'react'
import { Button, Dropdown, Input, Modal, Popconfirm, Typography } from 'antd'
import {
  PlusOutlined,
  MessageOutlined,
  MoreOutlined,
  EditOutlined,
  DeleteOutlined,
} from '@ant-design/icons'
import { cookAIService, SessionInfo } from '@/services/cookAIService'
import { useChatStore, Message } from '@/hooks/useChatStore'
import styles from '@/styles/SessionList.module.css'

interface SessionListProps {
  /** 切换/新建会话后回调（移动端用于关闭抽屉） */
  onNavigate?: () => void
}

interface SessionGroup {
  label: string
  items: SessionInfo[]
}

/** 按活跃时间分组：今天 / 昨天 / 一周内 / 一月内 / 更早 */
function groupSessionsByTime(sessions: SessionInfo[]): SessionGroup[] {
  const now = new Date()
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const DAY = 24 * 60 * 60 * 1000

  const groups: SessionGroup[] = [
    { label: '今天', items: [] },
    { label: '昨天', items: [] },
    { label: '一周内', items: [] },
    { label: '一月内', items: [] },
    { label: '更早', items: [] },
  ]

  for (const s of sessions) {
    const t = new Date(s.updated_at).getTime()
    if (t >= startOfToday) groups[0].items.push(s)
    else if (t >= startOfToday - DAY) groups[1].items.push(s)
    else if (t >= startOfToday - 7 * DAY) groups[2].items.push(s)
    else if (t >= startOfToday - 30 * DAY) groups[3].items.push(s)
    else groups[4].items.push(s)
  }

  return groups.filter((g) => g.items.length > 0)
}

export const SessionList: FC<SessionListProps> = ({ onNavigate }) => {
  const {
    sessions,
    setSessions,
    setMessages,
    clearMessages,
    currentSessionId,
    setCurrentSessionId,
  } = useChatStore()
  const [renaming, setRenaming] = useState<SessionInfo | null>(null)
  const [renameValue, setRenameValue] = useState('')

  // 加载某会话的历史消息
  const loadMessages = useCallback(
    async (session: SessionInfo) => {
      try {
        const history = await cookAIService.getMessages(session.id)
        const messages: Message[] = history.map((m, i) => ({
          id: `hist-${session.id}-${i}`,
          role: m.role,
          content: m.content,
          timestamp: session.updated_at,
        }))
        setMessages(messages)
      } catch (error) {
        console.error('加载历史消息失败:', error)
        clearMessages()
      }
    },
    [setMessages, clearMessages]
  )

  const loadSessions = useCallback(async (): Promise<SessionInfo[]> => {
    try {
      const list = await cookAIService.getSessions()
      setSessions(list)
      return list
    } catch (error) {
      console.error('加载会话列表失败:', error)
      return []
    }
  }, [setSessions])

  // 定时刷新会话列表（首轮恢复由 ChatPage 负责）
  useEffect(() => {
    loadSessions()
    const interval = setInterval(loadSessions, 10000)
    return () => clearInterval(interval)
  }, [loadSessions])

  // 切换会话
  const handleSwitch = async (session: SessionInfo) => {
    if (session.id === currentSessionId) {
      onNavigate?.()
      return
    }
    setCurrentSessionId(session.id)
    await loadMessages(session)
    onNavigate?.()
  }

  // 新建会话
  const handleCreate = () => {
    const id = cookAIService.resetSession()
    setCurrentSessionId(id)
    clearMessages()
    onNavigate?.()
  }

  // 重命名
  const handleRename = async () => {
    if (!renaming || !renameValue.trim()) return
    const ok = await cookAIService.renameSession(renaming.id, renameValue.trim())
    if (ok) {
      setRenaming(null)
      await loadSessions()
    }
  }

  // 删除会话
  const handleDelete = async (session: SessionInfo) => {
    await cookAIService.deleteSession(session.id)
    if (session.id === currentSessionId) {
      handleCreate()
    }
    await loadSessions()
  }

  const renderSessionItem = (session: SessionInfo) => (
    <div
      key={session.id}
      className={`${styles.sessionItem} ${
        session.id === currentSessionId ? styles.active : ''
      }`}
      onClick={() => handleSwitch(session)}
    >
      <MessageOutlined className={styles.sessionIcon} />
      <Typography.Text ellipsis className={styles.sessionTitle}>
        {session.title}
      </Typography.Text>

      <span onClick={(e) => e.stopPropagation()}>
        <Dropdown
          menu={{
            items: [
              {
                key: 'rename',
                icon: <EditOutlined />,
                label: '重命名',
                onClick: () => {
                  setRenaming(session)
                  setRenameValue(session.title)
                },
              },
              {
                key: 'delete',
                icon: <DeleteOutlined />,
                danger: true,
                label: (
                  <Popconfirm
                    title="删除该会话及全部消息？"
                    onConfirm={() => handleDelete(session)}
                    okText="删除"
                    cancelText="取消"
                  >
                    删除
                  </Popconfirm>
                ),
              },
            ],
          }}
          trigger={['click']}
        >
          <Button
            type="text"
            size="small"
            icon={<MoreOutlined />}
            className={styles.moreButton}
          />
        </Dropdown>
      </span>
    </div>
  )

  const groups = groupSessionsByTime(sessions)

  return (
    <div className={styles.sessionList}>
      <div className={styles.newButtonWrap}>
        <Button icon={<PlusOutlined />} block onClick={handleCreate}>
          新建会话
        </Button>
      </div>

      <div className={styles.list}>
        {groups.length === 0 ? (
          <div className={styles.empty}>暂无会话</div>
        ) : (
          groups.map((group) => (
            <div key={group.label} className={styles.group}>
              <div className={styles.groupLabel}>{group.label}</div>
              {group.items.map(renderSessionItem)}
            </div>
          ))
        )}
      </div>

      <Modal
        title="重命名会话"
        open={renaming !== null}
        onOk={handleRename}
        onCancel={() => setRenaming(null)}
        okText="确定"
        cancelText="取消"
      >
        <Input
          value={renameValue}
          onChange={(e) => setRenameValue(e.target.value)}
          onPressEnter={handleRename}
          maxLength={50}
          placeholder="输入会话标题"
        />
      </Modal>
    </div>
  )
}
