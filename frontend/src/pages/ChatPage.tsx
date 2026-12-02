/**
 * 聊天主页面（左右两栏布局：侧边栏 + 消息流）
 */
import { FC, useEffect, useRef, useState } from 'react'
import { Grid, Drawer, Button } from 'antd'
import { MenuOutlined } from '@ant-design/icons'
import { ChatBox } from '@/components/ChatBox'
import { SessionList } from '@/components/SessionList'
import { UserPanel } from '@/components/UserPanel'
import { useChatStore } from '@/hooks/useChatStore'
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
    setInitializing,
    loadSession,
  } = useChatStore()

  // 首次加载：按 URL > localStorage 解析出的 sessionId 恢复会话（期间 ChatBox 显示加载态）
  // ref 守卫：StrictMode 开发模式下 effect 双执行，避免会话恢复重复请求
  const restoredRef = useRef(false)
  useEffect(() => {
    if (restoredRef.current) return
    restoredRef.current = true

    const restore = async () => {
      try {
        const list = await cookAIService.getSessions()
        setSessions(list)

        // 该会话已建档 → 恢复历史（若后台仍在生成会自动断点续流）；否则保持空白新会话页
        const target = list.find((s) => s.id === cookAIService.currentSessionId)
        if (target) {
          await loadSession(target)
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
