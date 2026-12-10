import React from 'react'
import { Canvas } from '@react-three/fiber'
import { OrbitControls, Line } from '@react-three/drei'
import { Vector3 } from 'three'
import { createRoot } from 'react-dom/client'
import './style.css'

type EventSummary = {
  id: string
  run: number
  event: number
  analysis: null | {
    invariantMassGeV: number
    muons: Array<{ pt: number; eta: number; phi: number; charge: number }>
  }
}

type EventData = {
  Collections: Record<string, unknown[][]>
}

function Detector() {
  return <group rotation={[Math.PI / 2, 0, 0]}>
    {[1.15, 1.8, 2.35].map((radius, index) => <mesh key={radius}>
      <cylinderGeometry args={[radius, radius, 4.8, 48, 1, true]} />
      <meshBasicMaterial color={index === 1 ? '#33516a' : '#263a4d'} wireframe transparent opacity={0.38} />
    </mesh>)}
    {[-2.1, 2.1].map((position) => <mesh key={position} position={[0, position, 0]}>
      <cylinderGeometry args={[2.35, 2.35, 0.035, 48, 1, true]} />
      <meshBasicMaterial color="#47657d" wireframe transparent opacity={0.32} />
    </mesh>)}
  </group>
}

function EventScene({ event }: { event: EventData }) {
  const collections = event.Collections ?? {}
  const tracks = collections.Tracks_V2 ?? []
  const muons = collections.GlobalMuons_V1 ?? []
  const clusters = collections.CaloClusters_V1 ?? []

  return <>
    <ambientLight intensity={0.7} />
    <Detector />
    {tracks.map((track, index) => {
      const [position, direction] = track as [[number, number, number], [number, number, number]]
      const start = new Vector3(...position)
      const end = start.clone().addScaledVector(new Vector3(...direction).normalize(), 2.3)
      return <Line key={`track-${index}`} points={[start, end]} color="#82a4bd" lineWidth={0.8} transparent opacity={0.48} />
    })}
    {muons.map((muon, index) => {
      const [, , position, phi, eta] = muon as [number, number, [number, number, number], number, number]
      const start = new Vector3(...position)
      const direction = new Vector3(Math.cos(phi), Math.sin(phi), Math.sinh(eta)).normalize()
      const end = start.clone().addScaledVector(direction, 3.5)
      return <Line key={`muon-${index}`} points={[start, end]} color={index === 0 ? '#76e6d5' : '#ffca75'} lineWidth={2.4} />
    })}
    {clusters.slice(0, 900).map((cluster, index) => {
      const [, position] = cluster as [number, [number, number, number]]
      return <mesh key={`cluster-${index}`} position={position}>
        <sphereGeometry args={[0.035, 6, 6]} />
        <meshBasicMaterial color="#f2a66c" />
      </mesh>
    })}
    <OrbitControls makeDefault enableDamping />
  </>
}

function App() {
  const [events, setEvents] = React.useState<EventSummary[]>([])
  const [selected, setSelected] = React.useState(0)
  const [eventData, setEventData] = React.useState<EventData | null>(null)
  const [error, setError] = React.useState('')
  const current = events[selected]

  React.useEffect(() => {
    fetch('/api/events').then((response) => {
      if (!response.ok) throw new Error('Processed events are unavailable. Run the data pipeline first.')
      return response.json()
    }).then((data) => setEvents(data.events)).catch((reason: Error) => setError(reason.message))
  }, [])

  React.useEffect(() => {
    if (!current) return
    setEventData(null)
    fetch(`/api/events/${current.id}`).then((response) => {
      if (!response.ok) throw new Error('Could not load this event.')
      return response.json()
    }).then(setEventData).catch((reason: Error) => setError(reason.message))
  }, [current])

  const move = (offset: number) => setSelected((index) => (index + offset + events.length) % events.length)

  return <main className="app-shell">
    <header className="topbar"><a className="brand" href="/">QUARK<span>PARK</span></a><span className="dataset-label">CMS · 2010 · 7 TeV</span></header>
    {error && <div className="notice">{error}</div>}
    <section className="viewer-layout">
      <div className="scene-panel">
        <div className="scene-heading"><div><p className="kicker">COLLISION EVENT</p><h1>{current ? `Run ${current.run} / Event ${current.event}` : 'Loading event data'}</h1></div><span className="event-count">{events.length ? `${selected + 1} / ${events.length}` : '—'}</span></div>
        <div className="canvas-wrap">{eventData ? <Canvas camera={{ position: [6, 5, 6], fov: 42 }}><color attach="background" args={['#0c1420']} /><EventScene event={eventData} /></Canvas> : <div className="loading">{error ? 'Data unavailable' : 'Loading collision...'}</div>}</div>
        <div className="scene-footer"><span><i className="legend muon-a" />Muon track</span><span><i className="legend track" />Reconstructed tracks</span><span><i className="legend cluster" />Calorimeter clusters</span><span className="schematic">Detector layers schematic</span></div>
        <div className="controls"><button disabled={!events.length} onClick={() => move(-1)}>← Previous</button><button disabled={!events.length} onClick={() => move(1)}>Next →</button><span>Drag to rotate · Scroll to zoom</span></div>
      </div>
      <aside className="event-card"><p className="kicker">DIMUON MEASUREMENTS</p><h2>Event details</h2>{current?.analysis ? <>
        <div className="mass-value">{current.analysis.invariantMassGeV.toFixed(2)} <small>GeV</small></div><p className="mass-caption">Invariant mass</p>
        <div className="muon-list">{current.analysis.muons.map((muon, index) => <div className="muon-row" key={index}><span className={`muon-dot dot-${index}`} /><div><strong>Muon {index + 1} <span>{muon.charge > 0 ? '+' : '−'}</span></strong><small>pT {muon.pt.toFixed(2)} GeV · η {muon.eta.toFixed(2)} · φ {muon.phi.toFixed(2)}</small></div></div>)}</div>
      </> : <p className="muted">Waiting for matching CSV measurements.</p>}</aside>
    </section>
  </main>
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
