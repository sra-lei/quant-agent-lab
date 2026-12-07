import type { ReactNode } from 'react'

const BASE = 'https://stockpage.10jqka.com.cn'

/** 同花顺个股页地址 */
export function thsUrl(code: string): string {
  return `${BASE}/${String(code).trim()}/`
}

interface Props {
  code: string | null | undefined
  /** 是否加粗（标的名称旁边用） */
  strong?: boolean
  /** 代码后面的补充文字，例如建仓日期 */
  suffix?: ReactNode
}

/** 股票代码：点开跳到同花顺个股页 */
export default function StockCode({ code, strong, suffix }: Props) {
  const c = (code ?? '').trim()
  if (!c) return <>—</>
  return (
    <a
      href={thsUrl(c)}
      target="_blank"
      rel="noreferrer noopener"
      title={`同花顺 · ${c}`}
      style={{ whiteSpace: 'nowrap' }}
    >
      {strong ? <strong>{c}</strong> : c}
      {suffix}
    </a>
  )
}
