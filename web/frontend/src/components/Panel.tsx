// A rounded, glowing terminal panel with an amber uppercase title.
import type { ReactNode } from 'react'

type Props = {
  title: ReactNode
  sub?: ReactNode // muted text next to the title
  right?: ReactNode // e.g. a legend or a button, right-aligned in the header
  className?: string
  children: ReactNode
}

export function Panel({ title, sub, right, className, children }: Props) {
  return (
    <section className={`panel ${className ?? ''}`}>
      <header className="panel-head">
        <div>
          <h2 className="panel-title">{title}</h2>
          {sub && <div className="panel-sub">{sub}</div>}
        </div>
        {right}
      </header>
      {children}
    </section>
  )
}
