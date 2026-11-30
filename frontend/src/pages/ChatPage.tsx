/**
 * 聊天主页面
 */
import { FC, useEffect, useState } from 'react'
import { Layout, Card, Statistic, Row, Col, Alert } from 'antd'
import { FireOutlined, SmileOutlined, ThunderboltOutlined } from '@ant-design/icons'
import { ChatBox } from '@/components/ChatBox'
import { cookAIService } from '@/services/cookAIService'
import styles from '@/styles/ChatPage.module.css'

const { Header, Content, Footer } = Layout

export const ChatPage: FC = () => {
  const [isHealthy, setIsHealthy] = useState<boolean | null>(null)

  useEffect(() => {
    const checkHealth = async () => {
      const healthy = await cookAIService.healthCheck()
      setIsHealthy(healthy)
    }

    checkHealth()
    // 每 30 秒检查一次
    const interval = setInterval(checkHealth, 30000)

    return () => clearInterval(interval)
  }, [])

  return (
    <Layout style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }}>
      {/* 顶部 */}
      <Header className={styles.header}>
        <div className={styles.logo}>
          <FireOutlined style={{ fontSize: '24px', marginRight: '8px' }} />
          <span>🍳 CookAI - 厨房助手</span>
        </div>
      </Header>

      {/* 主内容 */}
      <Content className={styles.content}>
        <div className={styles.container}>
          {/* 健康检查提示 */}
          {isHealthy === false && (
            <Alert
              message="连接错误"
              description="无法连接到服务器，请检查后端服务是否运行"
              type="error"
              showIcon
              closable
              style={{ marginBottom: '16px' }}
            />
          )}

          {/* 功能卡片 */}
          <Row gutter={16} style={{ marginBottom: '24px' }}>
            <Col xs={24} sm={8}>
              <Card>
                <Statistic
                  title="菜谱库"
                  value={375}
                  prefix={<SmileOutlined />}
                  valueStyle={{ color: '#1890ff' }}
                />
              </Card>
            </Col>
            <Col xs={24} sm={8}>
              <Card>
                <Statistic
                  title="烹饪技巧"
                  value={19}
                  prefix={<ThunderboltOutlined />}
                  valueStyle={{ color: '#faad14' }}
                />
              </Card>
            </Col>
            <Col xs={24} sm={8}>
              <Card>
                <Statistic
                  title="服务状态"
                  value={isHealthy ? '在线' : '离线'}
                  valueStyle={{ color: isHealthy ? '#52c41a' : '#ff4d4f' }}
                />
              </Card>
            </Col>
          </Row>

          {/* 聊天框 */}
          <Card className={styles.chatCard}>
            <ChatBox />
          </Card>
        </div>
      </Content>

      {/* 页脚 */}
      <Footer className={styles.footer}>
        <p>CookAI © 2024 - 基于 RAG 的烹饪AI助手</p>
        <p>使用 LangGraph + Milvus + DeepSeek LLM</p>
      </Footer>
    </Layout>
  )
}
