// The full-sample result: same-day Pearson r between daily changes in the index and in VIX.
import { useResults } from '../api'
import { fmtInt, fmtP, fmtR } from '../lib/format'
import { ErrorLine, Loading } from './Status'

export function ResultTable() {
  const results = useResults()
  if (results.isPending) return <Loading />
  if (results.isError) return <ErrorLine error={results.error} />

  return (
    <div className="table-scroll">
      <table className="term-table" style={{ maxWidth: 520 }}>
        <thead>
          <tr>
            <th>Variant</th>
            <th className="num">r</th>
            <th className="num">p</th>
            <th className="num">n sessions</th>
          </tr>
        </thead>
        <tbody>
          {results.data.map((row) => (
            <tr key={row.variant}>
              <td className={row.variant === 'all' ? 'amber' : 'cyan'}>{row.variant.toUpperCase()}</td>
              <td className="num">{fmtR(row.r, 3)}</td>
              <td className="num">{fmtP(row.p)}</td>
              <td className="num">{fmtInt(row.n)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
