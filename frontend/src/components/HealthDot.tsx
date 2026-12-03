export default function HealthDot({ ok }: { ok: boolean | null }) {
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
