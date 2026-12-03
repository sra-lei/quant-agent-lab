import { useEffect, useState } from 'react'
import { Layout, Menu } from 'antd'
import {
  DashboardOutlined,
  ExperimentOutlined,
  FileSearchOutlined,
  FileTextOutlined,
  FundOutlined,
  ProfileOutlined,
  RobotOutlined,
  SettingOutlined,
  StockOutlined,
} from '@ant-design/icons'
import { Link, Outlet, useLocation } from 'react-router-dom'

const { Sider, Content, Footer } = Layout

const items = [
  { key: '/', icon: <DashboardOutlined />, label: <Link to="/">总览</Link> },
  { key: '/signals', icon: <FundOutlined />, label: <Link to="/signals">信号</Link> },
  { key: '/ermai', icon: <StockOutlined />, label: <Link to="/ermai">二买信号</Link> },
  { key: '/strategies', icon: <ExperimentOutlined />, label: <Link to="/strategies">策略</Link> },
  { key: '/agents', icon: <RobotOutlined />, label: <Link to="/agents">智能体</Link> },
  { key: '/reports', icon: <FileTextOutlined />, label: <Link to="/reports">报告</Link> },
  { key: '/runs', icon: <ProfileOutlined />, label: <Link to="/runs">运行记录</Link> },
  { key: '/reviews', icon: <FileSearchOutlined />, label: <Link to="/reviews">复盘</Link> },
  {
    key: '/settings',
    icon: <SettingOutlined />,
    label: '设置',
    children: [
      { key: '/settings/providers', label: <Link to="/settings/providers">数据源</Link> },
      { key: '/settings/tools', label: <Link to="/settings/tools">工具</Link> },
      { key: '/settings/schedules', label: <Link to="/settings/schedules">定时任务</Link> },
    ],
  },
]

export default function AppLayout() {
  const { pathname } = useLocation()
  // 二级菜单需要显式管理展开状态：进设置相关页时自动展开「设置」
  const [openKeys, setOpenKeys] = useState<string[]>(pathname.startsWith('/settings') ? ['/settings'] : [])
  useEffect(() => {
    if (pathname.startsWith('/settings')) {
      setOpenKeys((prev) => (prev.includes('/settings') ? prev : [...prev, '/settings']))
    }
  }, [pathname])

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sider breakpoint="lg" collapsedWidth="0" theme="dark">
        {/* 导航占满视口高度，免责声明压到最底部，不再占用顶部横幅 */}
        <div style={{ height: '100vh', display: 'flex', flexDirection: 'column' }}>
          <div style={{ color: '#fff', padding: 16, fontWeight: 600 }}>
            quant-agent-lab
          </div>
          <div style={{ flex: 1, overflowY: 'auto' }}>
            <Menu
              theme="dark"
              mode="inline"
              selectedKeys={[pathname]}
              openKeys={openKeys}
              onOpenChange={(keys) => setOpenKeys(keys)}
              items={items}
            />
          </div>
          <div
            style={{
              padding: 16,
              color: 'rgba(255, 255, 255, 0.45)',
              fontSize: 12,
              lineHeight: 1.6,
              borderTop: '1px solid rgba(255, 255, 255, 0.08)',
            }}
          >
            多智能体 A 股投研
            <br />
            研究用途，不构成投资建议
          </div>
        </div>
      </Sider>
      <Layout>
        <Content style={{ margin: 24 }}>
          <Outlet />
        </Content>
        <Footer style={{ textAlign: 'center', color: '#999' }}>
          MIT License · 数据源与结论仅供研究
        </Footer>
      </Layout>
    </Layout>
  )
}
