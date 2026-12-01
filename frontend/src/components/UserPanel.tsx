/**
 * 用户区：昵称 + 我的偏好管理 + 退出登录
 */
import { FC, useState } from 'react'
import { Avatar, Button, Dropdown, Input, List, Modal, Popconfirm, Select, Tag, message } from 'antd'
import {
  UserOutlined,
  LogoutOutlined,
  HeartOutlined,
  PlusOutlined,
  DeleteOutlined,
} from '@ant-design/icons'
import { cookAIService, MemoryInfo } from '@/services/cookAIService'
import styles from '@/styles/UserPanel.module.css'

const CATEGORY_LABELS: Record<string, string> = {
  taste: '口味',
  dislike: '忌口',
  equipment: '厨具',
  household: '用餐',
  goal: '目标',
  other: '其他',
}

export const UserPanel: FC = () => {
  const user = cookAIService.currentUser
  const [memoryOpen, setMemoryOpen] = useState(false)
  const [memories, setMemories] = useState<MemoryInfo[]>([])
  const [newCategory, setNewCategory] = useState('taste')
  const [newContent, setNewContent] = useState('')

  const loadMemories = async () => {
    try {
      setMemories(await cookAIService.getMemories())
    } catch {
      message.error('加载偏好失败')
    }
  }

  const openMemoryModal = () => {
    setMemoryOpen(true)
    loadMemories()
  }

  const handleAdd = async () => {
    if (!newContent.trim()) return
    await cookAIService.addMemory(newCategory, newContent.trim())
    setNewContent('')
    await loadMemories()
  }

  const handleDelete = async (id: string) => {
    await cookAIService.deleteMemory(id)
    await loadMemories()
  }

  return (
    <div className={styles.userPanel}>
      <Avatar size="small" icon={<UserOutlined />} />
      <span className={styles.nickname}>{user?.nickname || user?.username || '用户'}</span>

      <Dropdown
        menu={{
          items: [
            {
              key: 'memory',
              icon: <HeartOutlined />,
              label: '我的偏好',
              onClick: openMemoryModal,
            },
            {
              key: 'logout',
              icon: <LogoutOutlined />,
              danger: true,
              label: '退出登录',
              onClick: () => cookAIService.logout(),
            },
          ],
        }}
        trigger={['click']}
      >
        <Button type="text" size="small" className={styles.menuButton}>
          ···
        </Button>
      </Dropdown>

      <Modal
        title="我的饮食偏好"
        open={memoryOpen}
        onCancel={() => setMemoryOpen(false)}
        footer={null}
        width={480}
      >
        <div className={styles.memoryHint}>
          对话中透露的偏好会自动记录，也可以在下方手动添加。生成回答时会自动参考。
        </div>

        <div className={styles.addRow}>
          <Select
            value={newCategory}
            onChange={setNewCategory}
            options={Object.entries(CATEGORY_LABELS).map(([value, label]) => ({
              value,
              label,
            }))}
            style={{ width: 90 }}
          />
          <Input
            placeholder="如：不吃香菜 / 喜欢微辣 / 家里有烤箱"
            value={newContent}
            onChange={(e) => setNewContent(e.target.value)}
            onPressEnter={handleAdd}
            maxLength={100}
          />
          <Button type="primary" icon={<PlusOutlined />} onClick={handleAdd} />
        </div>

        <List
          dataSource={memories}
          locale={{ emptyText: '暂无偏好记录，聊几句我会自动学习' }}
          renderItem={(m) => (
            <List.Item
              actions={[
                <Popconfirm
                  key="del"
                  title="删除这条偏好？"
                  onConfirm={() => handleDelete(m.id)}
                  okText="删除"
                  cancelText="取消"
                >
                  <Button type="text" size="small" danger icon={<DeleteOutlined />} />
                </Popconfirm>,
              ]}
            >
              <Tag color="orange">{CATEGORY_LABELS[m.category] || m.category}</Tag>
              {m.content}
            </List.Item>
          )}
        />
      </Modal>
    </div>
  )
}
