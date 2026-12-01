/**
 * 登录 / 注册页
 */
import { FC, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button, Card, Form, Input, Tabs, message } from 'antd'
import { LockOutlined, UserOutlined } from '@ant-design/icons'
import { cookAIService } from '@/services/cookAIService'
import styles from '@/styles/LoginPage.module.css'

interface LoginForm {
  username: string
  password: string
}

interface RegisterForm extends LoginForm {
  nickname?: string
  confirm: string
}

export const LoginPage: FC = () => {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [mode, setMode] = useState<'login' | 'register'>('login')

  const handleLogin = async (values: LoginForm) => {
    setLoading(true)
    try {
      const user = await cookAIService.login(values.username, values.password)
      message.success(`欢迎回来，${user.nickname}`)
      navigate('/', { replace: true })
    } catch (error: any) {
      message.error(error.response?.data?.detail || '登录失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }

  const handleRegister = async (values: RegisterForm) => {
    setLoading(true)
    try {
      const user = await cookAIService.register(
        values.username,
        values.password,
        values.nickname || values.username
      )
      message.success(`注册成功，欢迎你，${user.nickname}`)
      navigate('/', { replace: true })
    } catch (error: any) {
      message.error(error.response?.data?.detail || '注册失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className={styles.page}>
      <Card className={styles.card}>
        <div className={styles.brand}>
          <span className={styles.brandIcon}>🍳</span>
          <span className={styles.brandName}>CookAI</span>
        </div>
        <div className={styles.slogan}>你的 AI 厨房助手</div>

        <Tabs
          centered
          activeKey={mode}
          onChange={(key) => setMode(key as 'login' | 'register')}
          items={[
            {
              key: 'login',
              label: '登录',
              children: (
                <Form onFinish={handleLogin} size="large">
                  <Form.Item name="username" rules={[{ required: true, message: '请输入用户名' }]}>
                    <Input prefix={<UserOutlined />} placeholder="用户名" autoComplete="username" />
                  </Form.Item>
                  <Form.Item name="password" rules={[{ required: true, message: '请输入密码' }]}>
                    <Input.Password
                      prefix={<LockOutlined />}
                      placeholder="密码"
                      autoComplete="current-password"
                    />
                  </Form.Item>
                  <Button type="primary" htmlType="submit" block loading={loading}>
                    登录
                  </Button>
                </Form>
              ),
            },
            {
              key: 'register',
              label: '注册',
              children: (
                <Form onFinish={handleRegister} size="large">
                  <Form.Item
                    name="username"
                    rules={[
                      { required: true, message: '请输入用户名' },
                      { min: 3, message: '用户名至少 3 个字符' },
                    ]}
                  >
                    <Input prefix={<UserOutlined />} placeholder="用户名" autoComplete="username" />
                  </Form.Item>
                  <Form.Item name="nickname" rules={[{ max: 50 }]}>
                    <Input placeholder="昵称（选填）" />
                  </Form.Item>
                  <Form.Item
                    name="password"
                    rules={[
                      { required: true, message: '请输入密码' },
                      { min: 6, message: '密码至少 6 位' },
                    ]}
                  >
                    <Input.Password
                      prefix={<LockOutlined />}
                      placeholder="密码（至少 6 位）"
                      autoComplete="new-password"
                    />
                  </Form.Item>
                  <Form.Item
                    name="confirm"
                    dependencies={['password']}
                    rules={[
                      { required: true, message: '请确认密码' },
                      ({ getFieldValue }) => ({
                        validator(_, value) {
                          if (!value || getFieldValue('password') === value) {
                            return Promise.resolve()
                          }
                          return Promise.reject(new Error('两次输入的密码不一致'))
                        },
                      }),
                    ]}
                  >
                    <Input.Password
                      prefix={<LockOutlined />}
                      placeholder="确认密码"
                      autoComplete="new-password"
                    />
                  </Form.Item>
                  <Button type="primary" htmlType="submit" block loading={loading}>
                    注册并登录
                  </Button>
                </Form>
              ),
            },
          ]}
        />
      </Card>
    </div>
  )
}
