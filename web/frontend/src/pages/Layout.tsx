// Shared frame for every page: top bar, the page itself (<Outlet />), footer.
import { Link, Outlet, ScrollRestoration, isRouteErrorResponse, useRouteError } from 'react-router'
import { TopBar } from '../components/TopBar'

function Footer() {
  return (
    <footer className="footer">
      HEADLINES: BENZINGA VIA ALPACA (LICENSED, NOT SHOWN) · VIX: FRED VIXCLS · SENTIMENT: FINBERT · TOPICS: BERTOPIC
      <br />
      <a href="https://jorgecarbajal.dev">jorgecarbajal.dev</a>
    </footer>
  )
}

export function Layout() {
  return (
    <div className="page">
      <TopBar />
      <Outlet />
      <Footer />
      <ScrollRestoration />
    </div>
  )
}

/** Unknown URL or a crash while rendering: keep the frame, show a terminal error. */
export function RouteError() {
  const error = useRouteError()
  const message = isRouteErrorResponse(error)
    ? `${error.status} ${error.statusText}`
    : error instanceof Error
      ? error.message
      : 'unknown error'
  return (
    <div className="page">
      <TopBar />
      <section className="panel">
        <div className="error-line">ERR: {message}</div>
        <Link to="/">‹ BACK TO TIMELINE</Link>
      </section>
    </div>
  )
}
