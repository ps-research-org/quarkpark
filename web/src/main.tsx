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

type DatasetOption = {
  id: string
  title: string
  experiment: string
  year: number
  energyTeV: number
  displayAvailable: boolean
}

function DetectorContext() {
  return <group rotation={[Math.PI / 2, 0, 0]}>
    <mesh>
      <cylinderGeometry args={[2.3, 2.3, 4.6, 16, 1, true]} />
      <meshBasicMaterial color="#5e99a8" wireframe transparent opacity={0.18} />
    </mesh>
    {[1.15, 1.72, 2.3].map((radius) => [-2.3, 2.3].map((z) => <mesh key={`ring-${radius}-${z}`} position={[0, z, 0]} rotation={[-Math.PI / 2, 0, 0]}>
      <torusGeometry args={[radius, 0.009, 6, 64]} />
      <meshBasicMaterial color="#70b8c2" transparent opacity={0.24} />
    </mesh>))}
    <mesh><cylinderGeometry args={[0.012, 0.012, 4.9, 8]} /><meshBasicMaterial color="#648a9d" transparent opacity={0.24} /></mesh>
  </group>
}

function EventScene({ event }: { event: EventData }) {
  const collections = event.Collections ?? {}
  const tracks = collections.Tracks_V2 ?? []
  const muons = collections.GlobalMuons_V1 ?? []
  const clusters = collections.CaloClusters_V1 ?? []
  const vertices = (collections.Vertices_V1 ?? []).filter((vertex) => vertex[0] === 1 && vertex[1] === 0)
  const primaryVertex = vertices[0]
  const firstTrack = tracks[0]?.[0] as [number, number, number] | undefined
  const collisionPosition = (primaryVertex?.[2] as [number, number, number] | undefined) ?? firstTrack ?? [0, 0, 0]

  return <>
    <ambientLight intensity={0.7} />
    <DetectorContext />
    {vertices.map((vertex, index) => {
      const position = vertex[2] as [number, number, number]
      const isPrimary = index === 0
      return <group key={`vertex-${index}`} position={position}>
        <mesh><sphereGeometry args={[isPrimary ? 0.028 : 0.024, 12, 12]} /><meshBasicMaterial color={isPrimary ? '#ffffff' : '#c390ff'} /></mesh>
        <mesh><sphereGeometry args={[isPrimary ? 0.065 : 0.05, 12, 12]} /><meshBasicMaterial color={isPrimary ? '#70d7ca' : '#b57cf1'} transparent opacity={0.14} /></mesh>
      </group>
    })}
    {!vertices.length && <group position={collisionPosition}><mesh><sphereGeometry args={[0.028, 12, 12]} /><meshBasicMaterial color="#ffffff" /></mesh></group>}
    {tracks.map((track, index) => {
      const [position, direction] = track as [[number, number, number], [number, number, number]]
      const start = new Vector3(...position)
      const end = start.clone().addScaledVector(new Vector3(...direction).normalize(), 2.3)
      return <Line key={`track-${index}`} points={[start, end]} color="#82a4bd" lineWidth={0.8} transparent opacity={0.52} />
    })}
    {muons.map((muon, index) => {
      const [, , position, phi, eta] = muon as [number, number, [number, number, number], number, number]
      const start = new Vector3(...position)
      const direction = new Vector3(Math.cos(phi), Math.sin(phi), Math.sinh(eta)).normalize()
      const end = start.clone().addScaledVector(direction, 3.5)
      return <Line key={`muon-${index}`} points={[start, end]} color={index === 0 ? '#76e6d5' : '#ffbd65'} lineWidth={3.2} />
    })}
    {clusters.slice(0, 400).map((cluster, index) => {
      const [, position] = cluster as [number, [number, number, number]]
      return <mesh key={`cluster-${index}`} position={position}>
        <sphereGeometry args={[0.022, 6, 6]} />
        <meshBasicMaterial color="#f2a66c" />
      </mesh>
    })}
    <OrbitControls makeDefault enableDamping />
  </>
}

function App() {
  const [datasets, setDatasets] = React.useState<DatasetOption[]>([])
  const [selectedDataset, setSelectedDataset] = React.useState('cern-cms-dimuon-2010-education')
  const [events, setEvents] = React.useState<EventSummary[]>([])
  const [selected, setSelected] = React.useState(0)
  const [eventData, setEventData] = React.useState<EventData | null>(null)
  const [error, setError] = React.useState('')
  const [playing, setPlaying] = React.useState(false)
  const current = events[selected]
  const activeDataset = datasets.find((dataset) => dataset.id === selectedDataset)

  React.useEffect(() => {
    fetch('/api/datasets').then((response) => {
      if (!response.ok) throw new Error('Could not load the dataset catalog.')
      return response.json()
    }).then((data) => setDatasets(data.datasets)).catch((reason: Error) => setError(reason.message))
  }, [])

  React.useEffect(() => {
    setEvents([])
    setSelected(0)
    setPlaying(false)
    fetch(`/api/datasets/${selectedDataset}/events`).then((response) => {
      if (!response.ok) throw new Error('This dataset has no prepared event display data yet.')
      return response.json()
    }).then((data) => setEvents(data.events)).catch((reason: Error) => setError(reason.message))
  }, [selectedDataset])

  React.useEffect(() => {
    if (!current) return
    const controller = new AbortController()
    fetch(`/api/datasets/${selectedDataset}/events/${current.id}`, { signal: controller.signal }).then((response) => {
      if (!response.ok) throw new Error('Could not load this event.')
      return response.json()
    }).then(setEventData).catch((reason: Error) => {
      if (reason.name !== 'AbortError') setError(reason.message)
    })
    return () => controller.abort()
  }, [current, selectedDataset])

  React.useEffect(() => {
    if (!playing || events.length < 2) return
    const timer = window.setInterval(() => setSelected((index) => (index + 1) % events.length), 1200)
    return () => window.clearInterval(timer)
  }, [playing, events.length])

  const move = (offset: number) => setSelected((index) => (index + offset + events.length) % events.length)

  return <main className="app-shell">
    <header className="topbar"><a className="brand" href="/"><span className="brand-mark">Q</span>QUARK<span className="brand-accent">PARK</span></a><label className="dataset-label"><span className="live-dot" /> DATASET <select value={selectedDataset} onChange={(event) => setSelectedDataset(event.target.value)}>{datasets.map((dataset) => <option key={dataset.id} value={dataset.id} disabled={!dataset.displayAvailable}>{dataset.experiment} · {dataset.year} · {dataset.energyTeV} TeV{dataset.displayAvailable ? '' : ' · viewer data needed'}</option>)}</select></label></header>
    {error && <div className="notice">{error}</div>}
    <section className="viewer-layout">
      <div className="scene-panel">
        <div className="scene-heading"><div><p className="kicker">EVENT DISPLAY <span>{activeDataset ? ` / ${activeDataset.experiment} ${activeDataset.year}` : ''}</span></p><h1>{current ? <>Run {current.run} <em>·</em> {current.event}</> : 'Loading event data'}</h1></div><span className="event-count"><b>{String(selected + 1).padStart(2, '0')}</b><i>/ {String(events.length).padStart(2, '0')}</i></span></div>
        <div className="canvas-wrap">{eventData ? <Canvas camera={{ position: [6, 5, 6], fov: 42 }}><color attach="background" args={['#0c1420']} /><EventScene event={eventData} /></Canvas> : <div className="loading">{error ? 'Data unavailable' : 'Loading collision...'}</div>}</div>
        <div className="scene-footer"><span><i className="legend muon-a" />Muon 1</span><span><i className="legend muon-b" />Muon 2</span><span><i className="legend track" />Other tracks</span><span><i className="legend vertex" />Additional vertices</span><span><i className="legend cluster" />Calorimeter clusters</span><span className="schematic">Detector outline schematic</span></div>
        <div className="controls"><button className="nav-button" disabled={!events.length} onClick={() => { setPlaying(false); move(-1) }}><span>←</span> Previous</button><button className="nav-button play-button" disabled={!events.length} onClick={() => setPlaying((value) => !value)}>{playing ? 'Ⅱ Pause' : '▶ Play'}</button><input aria-label="Select collision event" type="range" min="0" max={Math.max(0, events.length - 1)} value={selected} disabled={!events.length} onChange={(event) => { setPlaying(false); setSelected(Number(event.target.value)) }} style={{ '--progress': `${events.length > 1 ? (selected / (events.length - 1)) * 100 : 0}%` } as React.CSSProperties} /><button className="nav-button primary" disabled={!events.length} onClick={() => { setPlaying(false); move(1) }}>Next <span>→</span></button><span className="interaction-hint">1.2s per event · Drag to rotate</span></div>
      </div>
      <aside className="event-card"><p className="kicker">PHYSICS SUMMARY</p><h2>Dimuon candidate</h2>{current?.analysis ? <>
        <div className="mass-label">INVARIANT MASS</div><div className="mass-value">{current.analysis.invariantMassGeV.toFixed(2)} <small>GeV</small></div><p className="mass-caption">Two muons · opposite charge</p>
        <div className="muon-list">{current.analysis.muons.map((muon, index) => <div className="muon-row" key={index}><span className={`muon-dot dot-${index}`} /><div><strong>Muon {index + 1} <span>{muon.charge > 0 ? '+' : '−'}</span></strong><small>pT {muon.pt.toFixed(2)} GeV · η {muon.eta.toFixed(2)} · φ {muon.phi.toFixed(2)}</small></div></div>)}</div>
      </> : <p className="muted">Waiting for matching CSV measurements.</p>}</aside>
    </section>
  </main>
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
