import React from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

function App() {
  const [apiStatus, setApiStatus] = React.useState('checking')
  React.useEffect(() => {
    fetch('/api/health').then((response) => response.json()).then(() => setApiStatus('connected'))
      .catch(() => setApiStatus('unavailable'))
  }, [])

  return <main>
    <p className="eyebrow">OPEN COLLISION DATA</p>
    <h1>QuarkPark</h1>
    <p className="intro">A workbench for exploring particle collisions from CERN and other open data sources.</p>
    <section><span className="status" /> API {apiStatus}</section>
    <p className="next">Event visualization and analysis will appear here.</p>
  </main>
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
