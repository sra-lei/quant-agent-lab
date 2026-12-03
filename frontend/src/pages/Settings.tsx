import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Space,
  Table,
  Tabs,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd'
import type { ColumnsType } from 'antd/es/table'
import { api, type ProviderInfo, type ToolInfo, type ToolTestResult } from '../api/client'

const { Text, Paragraph } = Typography

const DEP_LABEL: Record<string, string> = {
  provider: '数据源',
  zvt_local: '本地 zvt 库',
  llm: '大模型',
  filesystem: '文件系统',
}

function HealthDot({ ok }: { ok: boolean | null }) {
  const color = ok === null ? '#bfbfbf' : ok ? '#52c41a' : '#ff4d4f'
  return (
    <span
      style={{
        display: 'inline-block',
        width: 8,
        height: 8,
        borderRadius: '50%',
        background: color,
        marginRight: 6,
      }}
    />
  )
}

export default function Settings({ tab }: { tab?: 'providers' | 'tools' }) {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [providerProbe, setProviderProbe] = useState<Record<string, boolean | null>>({})
  const [providerLatency, setProviderLatency] = useState<Record<string, number | null>>({})
  const [testResults, setTestResults] = useState<Record<string, ToolTestResult>>({})
  const [includeCostly, setIncludeCostly] = useState(false)
  const [batchSummary, setBatchSummary] = useState<string>('')

  const providersQ = useQuery({
    queryKey: ['settings', 'providers'],
    queryFn: () => api.settingsProviders(true),
  })

  const toolsQ = useQuery({
    queryKey: ['settings', 'tools'],
    queryFn: () => api.settingsTools(true),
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

  const testTool = useMutation({
    mutationFn: (key: string) => api.settingsTestTool(key),
    onSuccess: (r) => {
      setTestResults((prev) => ({ ...prev, [r.key]: r }))
    },
    onError: (e: Error) => message.error(e.message),
  })

  const testAll = useMutation({
    mutationFn: () => api.settingsTestAll(includeCostly),
    onSuccess: (r) => {
      const map: Record<string, ToolTestResult> = {}
      r.results.forEach((x) => {
        map[x.key] = x
      })
      setTestResults(map)
      const skipped = r.skipped.length ? `，跳过 ${r.skipped.join('、')}` : ''
      setBatchSummary(
        `通过 ${r.passed}/${r.total}，耗时 ${(r.total_ms / 1000).toFixed(1)}s${skipped}`,
      )
      if (r.failed.length) {
        message.warning(`未通过：${r.failed.join('、')}`)
      } else {
        message.success('全部通过')
      }
      qc.invalidateQueries({ queryKey: ['settings'] })
    },
    onError: (e: Error) => message.error(e.message),
  })

  // ---------------------------------------------------------------- 数据源 Tab
  const providers = providersQ.data ?? []

  const providerTab = (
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
  )

  // ---------------------------------------------------------------- 工具 Tab
  const toolsResp = toolsQ.data
  const tools = toolsResp?.items ?? []

  const toolColumns: ColumnsType<ToolInfo> = [
    {
      title: '工具',
      dataIndex: 'label',
      width: 200,
      render: (label: string, row) => (
        <div>
          <div>{label}</div>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {row.key}
          </Text>
        </div>
      ),
    },
    {
      title: '依赖',
      dataIndex: 'requires_label',
      width: 110,
      render: (v: string, row) => (
        <Tooltip title={row.requires ? `依赖：${row.requires_label}` : '无外部依赖'}>
          <Tag>{v}</Tag>
        </Tooltip>
      ),
    },
    {
      title: '静态状态',
      dataIndex: 'status',
      width: 120,
      render: (status: string, row) => (
        <Tooltip title={row.reason}>
          <Tag color={status === 'ok' ? 'green' : 'red'}>
            {status === 'ok' ? '可用' : '依赖不可用'}
          </Tag>
        </Tooltip>
      ),
    },
    {
      title: '实测结果',
      key: 'tested',
      width: 170,
      render: (_, row) => {
        const r = testResults[row.key]
        if (!r) return <Text type="secondary">未测试</Text>
        return (
          <Tooltip title={r.error || r.preview}>
            <Tag color={r.ok ? 'green' : 'red'}>
              {r.ok ? '通过' : '失败'} · {r.latency_ms}ms
            </Tag>
          </Tooltip>
        )
      },
    },
    {
      title: '操作',
      key: 'act',
      width: 90,
      render: (_, row) => (
        <Button
          size="small"
          type="link"
          loading={testTool.isPending && testTool.variables === row.key}
          onClick={() => testTool.mutate(row.key)}
        >
          测试
        </Button>
      ),
    },
  ]

  const deps = toolsResp?.dependencies ?? {}
  const depOrder = ['provider', 'zvt_local', 'llm', 'filesystem']

  const toolTab = (
    <Space direction="vertical" size={12} style={{ width: '100%' }}>
      <Card size="small" title="依赖状态">
        <Space size={24} wrap>
          {depOrder.map((k) => {
            const d = deps[k]
            return (
              <span key={k}>
                <HealthDot ok={d ? d.ok : null} />
                <Text strong>{DEP_LABEL[k] ?? k}</Text>
                <Text type="secondary" style={{ marginLeft: 6, fontSize: 12 }}>
                  {d ? d.detail : '未探测'}
                </Text>
              </span>
            )
          })}
        </Space>
        <Paragraph type="secondary" style={{ marginTop: 10, marginBottom: 0, fontSize: 12 }}>
          静态状态只判断「依赖是否健康」；工具能否真正跑通，以「实测结果」为准——
          数据源在线不等于它支持这项能力（例如问小达无法提供公告）。
        </Paragraph>
      </Card>

      {toolsQ.error && (
        <Alert type="error" showIcon message="读取失败" description={String(toolsQ.error)} />
      )}

      <Card
        size="small"
        title={`工具清单（${toolsResp?.ok_count ?? 0}/${toolsResp?.total ?? 0} 依赖就绪）`}
        extra={
          <Space>
            <Checkbox checked={includeCostly} onChange={(e) => setIncludeCostly(e.target.checked)}>
              含消耗 token 的工具
            </Checkbox>
            <Button type="primary" loading={testAll.isPending} onClick={() => testAll.mutate()}>
              全部测试
            </Button>
          </Space>
        }
      >
        {batchSummary && (
          <Alert
            type={batchSummary.includes('通过') ? 'success' : 'warning'}
            showIcon
            message={batchSummary}
            style={{ marginBottom: 12 }}
          />
        )}
        <Table<ToolInfo>
          rowKey="key"
          size="small"
          loading={toolsQ.isLoading}
          columns={toolColumns}
          dataSource={tools}
          pagination={false}
        />
      </Card>
    </Space>
  )

  return (
    <Card title="设置" bordered={false} styles={{ body: { paddingTop: 0 } }}>
      <Tabs
        activeKey={tab || 'providers'}
        onChange={(key) => navigate(`/settings/${key}`)}
        items={[
          { key: 'providers', label: '数据源', children: providerTab },
          { key: 'tools', label: '工具', children: toolTab },
        ]}
      />
    </Card>
  )
}
