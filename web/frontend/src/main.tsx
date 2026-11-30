// Entry point: fonts + theme, the data cache (React Query), and the two routes.
// Latin subset only (the site is English): ~15 KB per weight instead of every script
import '@fontsource/ibm-plex-mono/latin-400.css'
import '@fontsource/ibm-plex-mono/latin-500.css'
import '@fontsource/ibm-plex-mono/latin-600.css'
import './theme.css'

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { EventPage } from './pages/EventPage'
import { Home } from './pages/Home'
import { Layout, RouteError } from './pages/Layout'

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
})

const router = createBrowserRouter([
  {
    element: <Layout />,
    errorElement: <RouteError />,
    children: [
      { path: '/', element: <Home /> },
      { path: '/event/:slug', element: <EventPage /> },
    ],
  },
])

// Charts draw text on a <canvas>, which can't swap fonts after drawing. Wait
// (briefly) for IBM Plex Mono so the first draw already uses it.
async function start() {
  try {
    await Promise.race([
      document.fonts.load("400 12px 'IBM Plex Mono'"),
      new Promise((resolve) => setTimeout(resolve, 1500)),
    ])
  } catch {
    // font API unavailable: draw with the fallback font
  }
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </StrictMode>,
  )
}

start()
