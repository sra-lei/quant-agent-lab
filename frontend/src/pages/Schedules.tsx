import { useMemo, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Drawer,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  TimePicker,
  Tooltip,
  Typography,
  message,
} from 'antd'
import {
  ClockCircleOutlined,
  DeleteOutlined,
  EditOutlined,
  HistoryOutlined,
  PlayCircleOutlined,
  PlusOutlined,
} from '@ant-design/icons'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import dayjs, { type Dayjs } from 'dayjs'

import { api, type ScheduleItem } from '../api/client'

const { Text } = Typography

const STATUS_META: Record<string, { color: string; text: string }> = {
  never: { color: 'default', text: '未执行' },
  running: { color: 'processing', text: '执行中' },
  success: { color: 'success', text: '成功' },
  failed: { color: 'error', text: '失败' },
  busy: { color: 'warning', text: '跳过（忙）' },
  skipped: { color: 'default', text: '跳过（非交易日）' },
}

interface FormValues {
  name: string
  agent_id: string
  freq: 'daily' | 'weekday' | 'custom'
  time: Dayjs
  cron?: string
  enabled: boolean
}

/** 把 cron 说成人话；识别不了就原样显示 */
function describeCron(cron: string): string {
  const parts = (cron || '').trim().split(/\s+/)
  if (parts.length !== 5) return cron || '—'
  const [min, hour, dom, mon, dow] = parts
  const isNum = (v: string) => /^\d+$/.test(v)
  if (isNum(min) && isNum(hour) && dom === '*' && mon === '*') {
    const hh = hour.padStart(2, '0')
    const mm = min.padStart(2, '0')
    if (dow === '*') return `每天 ${hh}:${mm}`
    if (dow === '1-5') return `工作日 ${hh}:${mm}`
    if (dow === '0' || dow === '7') return `每周日 ${hh}:${mm}`
    if (isNum(dow)) return `每周${'日一二三四五六'[Number(dow)]} ${hh}:${mm}`
  }
  return cron
}

/** 反推表单预设：能识别成「每天/工作日 + 时间」就回填，否则走自定义 */
function parseCron(cron: string): { freq: FormValues['freq']; time: Dayjs } {
  const parts = (cron || '').trim().split(/\s+/)
  const fallback = { freq: 'custom' as const, time: dayjs('15:30', 'HH:mm') }
  if (parts.length !== 5) return fallback
  const [min, hour, dom, mon, dow] = parts
  if (!/^\d+$/.test(min) || !/^\d+$/.test(hour) || dom !== '*' || mon !== '*') return fallback
  const time = dayjs(`${hour.padStart(2, '0')}:${min.padStart(2, '0')}`, 'HH:mm')
  if (dow === '*') return { freq: 'daily', time }
  if (dow === '1-5') return { freq: 'weekday', time }
  return fallback
}

function buildCron(values: FormValues): string {
  if (values.freq === 'custom') return (values.cron || '').trim()
  const t = values.time || dayjs('15:30', 'HH:mm')
  const suffix = values.freq === 'weekday' ? '1-5' : '*'
  return `${t.minute()} ${t.hour()} * * ${suffix}`
}

export default function Schedules() {
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState<ScheduleItem | null>(null)
  const [historyJob, setHistoryJob] = useState<ScheduleItem | null>(null)
  const [form] = Form.useForm<FormValues>()
  const freq = Form.useWatch('freq', form)

  const schedules = useQuery({
    queryKey: ['schedules'],
    queryFn: api.schedules,
    // 有任务在跑时刷新快一点，方便看到状态变化
    refetchInterval: (q) => ((q.state.data as ScheduleItem[] | undefined)?.some((j) => j.last_status === 'running') ? 3000 : 20000),
  })
  const agents = useQuery({ queryKey: ['agents'], queryFn: api.agents })

  const runs = useQuery({
    queryKey: ['schedule-runs', historyJob?.job_id],
    queryFn: () => api.scheduleRuns(historyJob!.job_id),
    enabled: Boolean(historyJob),
    refetchInterval: 5000,
  })

  const invalidate = () => void qc.invalidateQueries({ queryKey: ['schedules'] })

  const save = useMutation({
    mutationFn: async (values: FormValues) => {
      const body = {
        name: values.name?.trim() || '',
        agent_id: values.agent_id,
        cron: buildCron(values),
        enabled: values.enabled,
      }
      if (editing) return api.updateSchedule(editing.job_id, body)
      return api.createSchedule(body)
    },
    onSuccess: () => {
      message.success(editing ? '已更新' : '已创建')
      setOpen(false)
      setEditing(null)
      invalidate()
    },
    onError: (e: unknown) => message.error(`保存失败：${String((e as Error).message || e)}`),
  })

  const toggle = useMutation({
    mutationFn: (job: ScheduleItem) => api.updateSchedule(job.job_id, { enabled: !job.enabled }),
    onSuccess: invalidate,
    onError: (e: unknown) => message.error(`操作失败：${String((e as Error).message || e)}`),
  })

  const runNow = useMutation({
    mutationFn: (job: ScheduleItem) => api.runSchedule(job.job_id),
    onSuccess: () => {
      message.info('已提交执行，约 30–60 秒后刷新查看结果')
      setTimeout(invalidate, 4000)
    },
    onError: (e: unknown) => message.error(`提交失败：${String((e as Error).message || e)}`),
  })

  const remove = useMutation({
    mutationFn: (job: ScheduleItem) => api.deleteSchedule(job.job_id),
    onSuccess: () => {
      message.success('已删除')
      invalidate()
    },
  })

  const agentOptions = useMemo(
    () => (agents.data || []).map((a) => ({ value: a.agent_id, label: a.name })),
    [agents.data],
  )

  const openEditor = (job?: ScheduleItem) => {
    setEditing(job || null)
    if (job) {
      const parsed = parseCron(job.cron)
      form.setFieldsValue({
        name: job.name,
        agent_id: job.agent_id,
        freq: parsed.freq,
        time: parsed.time,
        cron: job.cron,
        enabled: job.enabled,
      })
    } else {
      form.resetFields()
      form.setFieldsValue({
        freq: 'weekday',
        time: dayjs('15:30', 'HH:mm'),
        enabled: true,
      })
    }
    setOpen(true)
  }

  const columns = [
    {
      title: '任务',
      dataIndex: 'name',
      width: 180,
      render: (_: unknown, row: ScheduleItem) => (
        <Space direction="vertical" size={0}>
          <Text strong>{row.name || row.agent_name}</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {row.cron}
          </Text>
        </Space>
      ),
    },
    {
      title: '智能体',
      dataIndex: 'agent_name',
      width: 150,
      render: (v: string, row: ScheduleItem) => (
        <Link to={`/agents?agent=${row.agent_id}`}>{v || row.agent_id}</Link>
      ),
    },
    {
      title: '执行时间',
      dataIndex: 'cron',
      width: 150,
      render: (v: string) => <Text>{describeCron(v)}</Text>,
    },
    {
      title: '下次执行',
      dataIndex: 'next_run_at',
      width: 170,
      render: (v: string | null, row: ScheduleItem) =>
        !row.enabled ? (
          <Text type="secondary">已停用</Text>
        ) : v ? (
          <Text>{dayjs(v).format('MM-DD HH:mm')}</Text>
        ) : (
          <Tooltip title="调度器尚未加载该任务（多见于刚启动）">
            <Text type="secondary">—</Text>
          </Tooltip>
        ),
    },
    {
      title: '上次执行',
      width: 200,
      render: (_: unknown, row: ScheduleItem) => {
        const meta = STATUS_META[row.last_status] || STATUS_META.never
        return (
          <Space direction="vertical" size={0}>
            <Space size={6}>
              <Tag color={meta.color} style={{ marginRight: 0 }}>
                {meta.text}
              </Tag>
              <Text type="secondary" style={{ fontSize: 12 }}>
                {row.last_run_at ? dayjs(row.last_run_at).format('MM-DD HH:mm') : '—'}
              </Text>
            </Space>
            {row.last_report_id ? (
              <Link to={`/reports?report=${row.last_report_id}`} style={{ fontSize: 12 }}>
                查看报告
              </Link>
            ) : null}
            {row.last_error ? (
              <Tooltip title={row.last_error}>
                <Text type="danger" style={{ fontSize: 12 }} ellipsis>
                  异常
                </Text>
              </Tooltip>
            ) : null}
          </Space>
        )
      },
    },
    {
      title: '启用',
      dataIndex: 'enabled',
      width: 80,
      render: (v: boolean, row: ScheduleItem) => (
        <Switch size="small" checked={v} loading={toggle.isPending} onChange={() => toggle.mutate(row)} />
      ),
    },
    {
      title: '操作',
      width: 250,
      render: (_: unknown, row: ScheduleItem) => (
        <Space size={0} direction="vertical" align="start">
          <Button
            size="small"
            type="link"
            icon={<PlayCircleOutlined />}
            loading={runNow.isPending && runNow.variables?.job_id === row.job_id}
            onClick={() => runNow.mutate(row)}
          >
            立即执行
          </Button>
          <Button size="small" type="link" icon={<HistoryOutlined />} onClick={() => setHistoryJob(row)}>
            执行历史
          </Button>
          <Button size="small" type="link" icon={<EditOutlined />} onClick={() => openEditor(row)}>
            编辑
          </Button>
          <Popconfirm title="确认删除该定时任务？" onConfirm={() => remove.mutate(row)}>
            <Button size="small" type="link" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card
        size="small"
        title={
          <Space>
            <ClockCircleOutlined />
            <Text strong>定时任务</Text>
            <Tooltip title="到点自动执行智能体；同一个时间只跑一个任务，撞车时后来的会被记为「跳过」">
              <Text type="secondary" style={{ fontSize: 12 }}>
                自动执行
              </Text>
            </Tooltip>
          </Space>
        }
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => openEditor()}>
            新建任务
          </Button>
        }
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message="执行结果会存进「报告」页，并保留最近 20 次执行历史"
        />
        <Table<ScheduleItem>
          rowKey="job_id"
          size="small"
          loading={schedules.isLoading}
          dataSource={schedules.data || []}
          columns={columns}
          pagination={false}
        />
      </Card>

      <Modal
        title={editing ? `编辑：${editing.name || editing.agent_name}` : '新建定时任务'}
        open={open}
        onCancel={() => {
          setOpen(false)
          setEditing(null)
        }}
        onOk={() => form.submit()}
        confirmLoading={save.isPending}
        okText="保存"
        destroyOnClose
      >
        <Form<FormValues> form={form} layout="vertical" onFinish={(v) => save.mutate(v)}>
          <Form.Item name="name" label="任务名称" tooltip="留空则用智能体名称">
            <Input placeholder="例如：每日游资复盘" />
          </Form.Item>
          <Form.Item name="agent_id" label="智能体" rules={[{ required: true, message: '请选择智能体' }]}>
            <Select options={agentOptions} placeholder="选择要定时执行的智能体" showSearch optionFilterProp="label" />
          </Form.Item>
          <Form.Item name="freq" label="执行频率" rules={[{ required: true }]}>
            <Select
              options={[
                { value: 'weekday', label: '工作日（周一至周五）' },
                { value: 'daily', label: '每天' },
                { value: 'custom', label: '自定义 cron' },
              ]}
            />
          </Form.Item>
          {freq === 'custom' ? (
            <Form.Item
              name="cron"
              label="cron 表达式"
              tooltip="5 段：分 时 日 月 周，时区 Asia/Shanghai"
              rules={[{ required: true, message: '请输入 cron 表达式' }]}
            >
              <Input placeholder="30 15 * * 1-5" />
            </Form.Item>
          ) : (
            <Form.Item name="time" label="执行时间" rules={[{ required: true, message: '请选择时间' }]}>
              <TimePicker format="HH:mm" minuteStep={5} style={{ width: '100%' }} />
            </Form.Item>
          )}
          <Form.Item name="enabled" label="启用" valuePropName="checked">
            <Switch />
          </Form.Item>
        </Form>
      </Modal>

      <Drawer
        title={`执行历史：${historyJob?.name || historyJob?.agent_name || ''}`}
        width={720}
        open={Boolean(historyJob)}
        onClose={() => setHistoryJob(null)}
      >
        <Table
          rowKey="id"
          size="small"
          loading={runs.isLoading}
          dataSource={runs.data || []}
          pagination={false}
          columns={[
            { title: '#', dataIndex: 'id', width: 60 },
            {
              title: '触发',
              dataIndex: 'trigger_type',
              width: 80,
              render: (v: string) => (v === 'manual' ? <Tag>手动</Tag> : <Tag color="blue">定时</Tag>),
            },
            {
              title: '状态',
              dataIndex: 'status',
              width: 90,
              render: (v: string) => {
                const meta = STATUS_META[v] || { color: 'default', text: v }
                return <Tag color={meta.color}>{meta.text}</Tag>
              },
            },
            {
              title: '开始时间',
              dataIndex: 'started_at',
              width: 140,
              render: (v: string | null) => (v ? dayjs(v).format('MM-DD HH:mm:ss') : '—'),
            },
            {
              title: '耗时',
              dataIndex: 'duration_ms',
              width: 90,
              render: (v: number | null) => (v ? `${(v / 1000).toFixed(0)}s` : '—'),
            },
            {
              title: '结果',
              render: (_: unknown, row: { report_id: string | null; error: string | null }) =>
                row.report_id ? (
                  <Link to={`/reports?report=${row.report_id}`}>查看报告</Link>
                ) : row.error ? (
                  <Tooltip title={row.error}>
                    <Text type="danger" ellipsis style={{ maxWidth: 260 }}>
                      {row.error}
                    </Text>
                  </Tooltip>
                ) : (
                  <Text type="secondary">—</Text>
                ),
            },
          ]}
        />
      </Drawer>
    </Space>
  )
}
