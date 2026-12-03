import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Alert, Button, Card, Space, Tag, Typography, message } from 'antd'

import { api, type ProviderInfo } from '../api/client'
import HealthDot from '../components/HealthDot'

const { Text, Paragraph } = Typography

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
