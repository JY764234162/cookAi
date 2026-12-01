/**
 * 聊天主页面（左右两栏布局：侧边栏 + 消息流）
 */
import { FC, useEffect, useState } from 'react'
import { Grid, Drawer, Button } from 'antd'
import { MenuOutlined } from '@ant-design/icons'
import { ChatBox } from '@/components/ChatBox'
import { SessionList } from '@/components/SessionList'
import { UserPanel } from '@/components/UserPanel'
import { useChatStore, Message } from '@/hooks/useChatStore'
import { cookAIService } from '@/services/cookAIService'
import styles from '@/styles/ChatPage.module.css'

const { useBreakpoint } = Grid

export const ChatPage: FC = () => {
  const screens = useBreakpoint()
  const isMobile = !screens.md // < 768px
  const [drawerOpen, setDrawerOpen] = useState(false)
  const {
    sessions,
    currentSessionId,
    setSessions,
    setMessages,
    setInitializing,
  } = useChatStore()

  // 首次加载：按 URL > localStorage 解析出的 sessionId 恢复会话（期间 ChatBox 显示加载态）
  useEffect(() => {
    const restore = async () => {
      try {
        const list = await cookAIService.getSessions()
        setSessions(list)

        // 该会话已建档 → 恢复历史；否则保持空白新会话页
        const target = list.find((s) => s.id === cookAIService.currentSessionId)
        if (target) {
          const history = await cookAIService.getMessages(target.id)
          const messages: Message[] = history.map((m, i) => ({
            id: `hist-${target.id}-${i}`,
            role: m.role,
            content: m.content,
            timestamp: target.updated_at,
          }))
          setMessages(messages)
        }
      } catch (error) {
        console.error('恢复会话失败:', error)
      } finally {
        setInitializing(false)
      }
    }

    restore()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const currentTitle =
    sessions.find((s) => s.id === currentSessionId)?.title || '新会话'

  const sessionPanel = <SessionList onNavigate={() => setDrawerOpen(false)} />

  return (
    <div className={styles.page}>
      {/* 左侧栏（桌面） */}
      {!isMobile && (
        <aside className={styles.sidebar}>
          <div className={styles.brand}>
            <span className={styles.brandIcon}>🍳</span>
            <span className={styles.brandName}>CookAI</span>
          </div>
          {sessionPanel}
          <UserPanel />
        </aside>
      )}

      {/* 左侧栏（移动端抽屉） */}
      {isMobile && (
        <Drawer
          placement="left"
          open={drawerOpen}
          onClose={() => setDrawerOpen(false)}
          width={280}
          styles={{ body: { padding: 0, display: 'flex', flexDirection: 'column' } }}
          closable={false}
        >
          <div className={styles.brand}>
            <span className={styles.brandIcon}>🍳</span>
            <span className={styles.brandName}>CookAI</span>
          </div>
          {sessionPanel}
          <UserPanel />
        </Drawer>
      )}

      {/* 右侧主区 */}
      <main className={styles.main}>
        {/* 顶部条 */}
        <div className={styles.topbar}>
          {isMobile && (
            <Button
              type="text"
              icon={<MenuOutlined />}
              onClick={() => setDrawerOpen(true)}
              aria-label="会话列表"
            />
          )}
          <span className={styles.topbarTitle}>{currentTitle}</span>
        </div>

        {/* 消息流 + 输入框 */}
        <div className={styles.chatArea}>
          <ChatBox />
        </div>
      </main>
    </div>
  )
}
