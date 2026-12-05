import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Card, Checkbox, Space, Table, Tag, Tooltip, Typography, message } from 'antd'
import type { ColumnsType } from 'antd/es/table'

import { api, type ToolInfo, type ToolTestResult } from '../api/client'
import HealthDot from '../components/HealthDot'

const { Text, Paragraph } = Typography

const DEP_LABEL: Record<string, string> = {
  provider: '数据源',
  zvt_local: '本地 zvt 库',
  llm: '大模型',
  filesystem: '文件系统',
  fuyao: '复要数据源',
}

export default function Tools() {
  const qc = useQueryClient()
  const [testResults, setTestResults] = useState<Record<string, ToolTestResult>>({})
  const [includeCostly, setIncludeCostly] = useState(false)
  const [batchSummary, setBatchSummary] = useState<string>('')

  const toolsQ = useQuery({
    queryKey: ['settings', 'tools'],
    queryFn: () => api.settingsTools(true),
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

  const toolsResp = toolsQ.data
  const tools = toolsResp?.items ?? []
  const deps = toolsResp?.dependencies ?? {}
  const depOrder = ['provider', 'fuyao', 'zvt_local', 'llm', 'filesystem']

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

  return (
    <Card title="工具" bordered={false}>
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
    </Card>
  )
}
