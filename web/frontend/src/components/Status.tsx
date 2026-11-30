// Loading and error states, terminal style.

export function Loading({ label = 'LOADING' }: { label?: string }) {
  return (
    <div className="loading" role="status">
      {label} <span className="cursor">▌</span>
    </div>
  )
}

export function ErrorLine({ error }: { error: unknown }) {
  const message = error instanceof Error ? error.message : String(error)
  return <div className="error-line">ERR: {message}</div>
}
