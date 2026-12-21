import { useEffect, useRef } from 'react'
import { BottomNav, CommandPalette, Footer, Toaster, TopBar } from './components/Shell.jsx'
import { useRoute } from './lib/router.js'
import Detail from './pages/Detail.jsx'
import Home from './pages/Home.jsx'
import Pipeline from './pages/Pipeline.jsx'
import PipelineDetail from './pages/PipelineDetail.jsx'
import Settings from './pages/Settings.jsx'
import History from './pages/History.jsx'
import Plan from './pages/Plan.jsx'
import Applications from './pages/Applications.jsx'
import Watchlist from './pages/Watchlist.jsx'

export default function App() {
  const route = useRoute()
  // jump to the top when moving between pages, but not when only the tab inside a page changes
  const last = useRef('')
  const key = route.page + (route.symbol || '')
  useEffect(() => {
    if (last.current && last.current !== key) window.scrollTo(0, 0)
    last.current = key
  }, [key])

  return (
    <>
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus() }}>Skip to content</a>
      <TopBar route={route} />
      <main id="main" tabIndex={-1}>
        {route.page === 'ipo' ? <Detail key={route.symbol} route={route} />
          : route.page === 'watchlist' ? <Watchlist />
          : route.page === 'pipeline' ? (route.symbol ? <PipelineDetail key={route.symbol} route={route} /> : <Pipeline />)
          : route.page === 'settings' ? <Settings />
          : route.page === 'history' ? <History />
          : route.page === 'plan' ? <Plan />
          : route.page === 'applications' ? <Applications />
          : <Home route={route} />}
      </main>
      <Footer />
      <BottomNav route={route} />
      <CommandPalette />
      <Toaster />
    </>
  )
}
