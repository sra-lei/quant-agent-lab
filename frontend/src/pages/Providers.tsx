import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Alert, Button, Card, Space, Table, Tag, Typography, message } from 'antd'

import { api, type ProviderInfo } from '../api/client'
import HealthDot from '../components/HealthDot'

const { Text, Paragraph } = Typography

// 实测能力矩阵：来自 2026-12-07 的三源对比（见 docs/27）
const CAPABILITY_ROWS = [
  { key: '行情（个股）', wenda: '⚠️ 20 根 / OHLC 全 null / 4.4s', tqlex: '✅ 全字段 / 0.4s', fuyao: '✅ 1s/只', local: '✅ 1500+ 根 / 毫秒' },
  { key: '行情（指数）', wenda: '❌ 000300 返回 409.6', tqlex: '❌ 不支持', fuyao: '⚠️ 需 .SH 后缀', local: '✅ 800 根' },
  { key: '财务', wenda: '✅ PE/PB/ROE/营收同比（5 项）', tqlex: '⚠️ PE/PB（3 项）', fuyao: '⚠️ PE（2 项）', local: '—' },
  { key: '公告', wenda: '❌ 无此接口', tqlex: '❌ 无此接口', fuyao: '❌ 未开放', local: '—' },
  { key: '市场宽度', wenda: '❌', tqlex: '❌', fuyao: '✅ 优先使用', local: '✅ 本地聚合' },
]

const CAP_COLUMNS = [
  { title: '能力', dataIndex: 'key', width: 130 },
  { title: 'tdx_wenda', dataIndex: 'wenda' },
  { title: 'tdx_tqlex', dataIndex: 'tqlex' },
  { title: '复要', dataIndex: 'fuyao' },
  { title: '本地库', dataIndex: 'local' },
]

export default function Providers() {

  const [providerProbe, setProviderProbe] = useState<Record<string, boolean | null>>({})
  const [providerLatency, setProviderLatency] = useState<Record<string, number | null>>({})

  const providersQ = useQuery({
    queryKey: ['settings', 'providers'],
    queryFn: () => api.settingsProviders(true),
  })

  const testProvider = useMutation({
    mutationFn: (name: string) => api.settingsTestProvider(name),
    onSuccess: (r) => {
      setProviderProbe((prev) => ({ ...prev, [r.name]: r.ok }))
      setProviderLatency((prev) => ({ ...prev, [r.name]: r.latency_ms }))
      const text = `${r.name}：${r.detail || (r.ok ? '正常' : '失败')}（${r.latency_ms}ms）`
      if (r.ok) {
        message.success(text)
      } else {
        message.error(text)
      }
    },
    onError: (e: Error) => message.error(e.message),
  })

  const providers = providersQ.data ?? []

  return (
    <Card title="数据源" bordered={false}>
      <Space direction="vertical" size={12} style={{ width: '100%' }}>
        <Alert
          type="info"
          showIcon
          message="当前只有一个数据源生效（全局单选）。切换属于 P2，本页只做查看与自检。"
        />
        {providersQ.error && (
          <Alert type="error" showIcon message="读取失败" description={String(providersQ.error)} />
        )}
        <Card size="small" title="各数据源能力对照（实测）">
          <Table
            size="small"
            pagination={false}
            rowKey="key"
            columns={CAP_COLUMNS}
            dataSource={CAPABILITY_ROWS}
          />
          <Paragraph type="secondary" style={{ marginTop: 8, marginBottom: 0, fontSize: 12 }}>
            注：<code>market.quotes</code> 已改为「本地不复权日线优先」——现价真实、字段齐全、毫秒级，
            本地缺失时才回退当前数据源；指数一律走本地指数库。
          </Paragraph>
        </Card>
        {providers.map((p: ProviderInfo) => {
          const probed = providerProbe[p.name]
          const ok = probed === undefined ? p.ok : probed
          const latency =
            providerLatency[p.name] !== undefined ? providerLatency[p.name] : p.latency_ms
          return (
            <Card
              key={p.name}
              size="small"
              title={
                <Space size={8}>
                  <HealthDot ok={p.configured ? ok : null} />
                  <strong>{p.label}</strong>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {p.name}
                  </Text>
                  {p.active && <Tag color="blue">当前</Tag>}
                  {!p.configured && <Tag>未配置</Tag>}
                </Space>
              }
              extra={
                <Button
                  size="small"
                  loading={testProvider.isPending && testProvider.variables === p.name}
                  disabled={!p.configured}
                  onClick={() => testProvider.mutate(p.name)}
                >
                  测试连接
                </Button>
              }
            >
              <Paragraph type="secondary" style={{ marginBottom: 4 }}>
                {p.description}
              </Paragraph>
              <Paragraph style={{ marginBottom: 4 }}>
                <Text type="secondary">已知限制：</Text>
                {p.limits || '无'}
              </Paragraph>
              <Space size={12}>
                <span>
                  <Text type="secondary">状态：</Text>
                  {p.configured ? (ok ? '正常' : '不可用') : '未配置'}
                </span>
                {latency != null && (
                  <span>
                    <Text type="secondary">耗时：</Text>
                    {latency} ms
                  </span>
                )}
              </Space>
              {p.detail && (
                <Paragraph
                  type="secondary"
                  style={{ marginTop: 6, marginBottom: 0, fontSize: 12, wordBreak: 'break-all' }}
                >
                  {p.detail}
                </Paragraph>
              )}
            </Card>
          )
        })}
      </Space>
    </Card>
  )
}
