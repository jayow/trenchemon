import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, socketUrl, rawLabel } from './api.js'
import { sfx, isMuted, setMuted } from './sfx.js'

const TABS = ['Home', 'Collection', 'Deck', 'Battle', 'Shop', 'Quests', 'Ranks', 'Fair', 'How to play']
const TIER_LABEL = { legendary: 'Legendary', epic: 'Epic', rare: 'Rare', uncommon: 'Uncommon', common: 'Common' }

export default function App({ ready, authed, login, logout, dev, x }) {
  const [tab, setTab] = useState('Home')
  const [me, setMe] = useState(null)
  const [rules, setRules] = useState(null)
  const [reveal, setReveal] = useState(null) // {title, cards}
  const [err, setErr] = useState('')
  const [demo, setDemo] = useState(false) // start the guided practice when the Battle tab opens

  const refresh = useCallback(async () => {
    try { setMe(await api('/me')) } catch (e) { setErr(e.message) }
  }, [])

  useEffect(() => { api('/rules').then(setRules).catch(() => {}) }, [])
  useEffect(() => {
    if (!authed) { setMe(null); return }
    const ref = new URLSearchParams(location.search).get('ref')
    api('/join', ref ? { ref } : {})
      .then((r) => { setMe(r.profile); if (r.starter) setReveal({ title: 'Your starter pack', cards: r.starter }) })
      .catch((e) => setErr(e.message))
  }, [authed])

  // X is read from Privy by the server: after linking, or when the account already has X (logged in with X).
  useEffect(() => {
    if (me && x && (x.links || (x.linked && !me.x_handle))) api('/x/sync', {}).then(refresh).catch(() => {})
  }, [x?.links, x?.linked, !!me])

  const run = (fn) => async (...a) => {
    setErr('')
    try { await fn(...a) } catch (e) { setErr(e.message) }
    refresh()
  }
  const startDemo = () => { setDemo(true); setTab('Battle') }
  const ctx = { me, rules, refresh, run, setReveal, setTab, startDemo, x }

  if (!ready) return <div className="splash">Loading…</div>
  if (!authed) return <Landing login={login} rules={rules} dev={dev} />

  return (
    <div className="app">
      <header className="top">
        <div className="brand" onClick={() => setTab('Home')}><img src="/brand/logo.webp" alt="Trenchemon" /></div>
        {me && (
          <div className="meters">
            <span className="pill gem" title="Gems">💎 {me.gems}</span>
            <span className="pill" title="Energy">⚡ {me.energy.energy}/{me.energy.max}</span>
            <span className="pill" title="Streak">🔥 {me.streak}</span>
          </div>
        )}
        <UserMenu me={me} logout={logout} openProfile={() => setTab('Profile')} />
      </header>
      <nav className="tabs">
        {TABS.map((t) => <button key={t} className={t === tab ? 'on' : ''} onClick={() => setTab(t)}>{t}</button>)}
      </nav>
      {err && <div className="error" onClick={() => setErr('')}>{err}</div>}
      <main>
        {!me ? <p className="muted">Loading your trench…</p> : (
          <>
            {tab === 'Home' && <Home {...ctx} />}
            {tab === 'Collection' && <Collection {...ctx} />}
            {tab === 'Deck' && <Deck {...ctx} />}
            {tab === 'Battle' && <Battle {...ctx} demo={demo} setDemo={setDemo} />}
            {tab === 'Shop' && <Shop {...ctx} />}
            {tab === 'Quests' && <Quests {...ctx} />}
            {tab === 'Ranks' && <Ranks />}
            {tab === 'Profile' && <Profile {...ctx} />}
            {tab === 'Fair' && <Fair />}
            {tab === 'How to play' && <HowTo rules={rules} startDemo={startDemo} />}
          </>
        )}
      </main>
      {reveal && <Reveal {...reveal} rules={rules} onClose={() => setReveal(null)} />}
      <Footer />
    </div>
  )
}

function Landing({ login, rules, dev }) {
  return (
    <div className="landing">
      <div className="hero">
        <h1><img className="hero-logo" src="/brand/logo.webp" alt="Trenchemon" /></h1>
        <img className="hero-digby" src="/brand/digby-win.webp" alt="" />
        <p className="tag">Battle Card Game</p>
        <p>Every Solana token on CoinGecko is a card. Open free packs, build a 5 card deck, and battle with live market data.</p>
        <button className="cta" onClick={login}>{dev ? 'Dev login' : 'Connect to play'}</button>
        <p className="muted small">Wallet, email or X. New players get a free starter pack and {rules?.numbers.STARTER_GEMS ?? 100} Gems.</p>
      </div>
      <Footer />
    </div>
  )
}

function Footer() {
  return (
    <footer>
      <div>Data provided by <a href="https://www.coingecko.com" target="_blank" rel="noreferrer">CoinGecko</a>. On-chain data provided by <a href="https://www.geckoterminal.com" target="_blank" rel="noreferrer">GeckoTerminal</a>.</div>
      <div className="muted">Just a game: cards and Gems have no value and can't be transferred. Nothing here is financial advice. Missing data from CoinGecko always loses that round.</div>
    </footer>
  )
}

// ---------- cards ----------

// Card art is brand/card frames (1478 x 2263 px). Everything on top is placed in those pixels, as % of the card.
const CW = 1478, CH = 2263
const box = (x, y, w, h) => ({ left: `${(x / CW) * 100}%`, top: `${(y / CH) * 100}%`, width: `${(w / CW) * 100}%`, height: `${(h / CH) * 100}%` })
// 'Artificial Intelligence (AI)' -> 'AI' so long CoinGecko category names stay readable on the plate
const shortTrait = (t) => (t ? (t.match(/\(([^)]+)\)/)?.[1] || t) : 'None')
const PLATE_TOPS = [1045, 1227, 1408, 1591, 1775, 1955]
const PLATE_COLS = [[170, 396, 703], [781, 998, 1315]] // label from, value from, value to
// font size in % of card width (cqw) that fits `text` in `px` card pixels
const fit = (text, px, max) => Math.min(max, ((px / CW) * 100) / (Math.max(String(text).length, 1) * 0.46))

// $0.0000017 -> $0.0₅17 (count of zeros after the decimal point as a subscript)
function Value({ stat, v }) {
  if (stat === 'price' && v > 0 && v < 0.0001) {
    const e = Math.floor(Math.log10(v))
    const zeros = -e - 1
    const digits = Math.round(v / 10 ** (e - 1))
    return <>$0.0<sub>{zeros}</sub>{digits}</>
  }
  return rawLabel(stat, v)
}
const valueText = (stat, v) => (stat === 'price' && v > 0 && v < 0.0001 ? '$0.0000' : rawLabel(stat, v))

export function Card({ card, rules, focus, onClick, selected, dim, small, highlight, coach, mystery }) {
  if (!card) return null
  const stats = rules ? Object.keys(rules.stats) : []
  const glow = card.pulled_tier && card.tier && card.pulled_tier !== card.tier
  const plates = card.raw ? stats.map((s) => ({ key: s, label: rules.stats[s].label, v: card.raw[s], help: rules.stats[s].help })) : []
  if (card.raw) plates.push({ key: 'traits', label: 'Traits', text: shortTrait(card.traits?.[0]) })
  const sym = card.symbol || ''
  return (
    <div className={`card tier-${card.tier} ${small ? 'small' : ''} ${selected ? 'sel' : ''} ${coach ? 'coach' : ''} ${dim ? 'dim' : ''} ${onClick ? 'click' : ''} ${focus ? 'has-focus' : ''}`}
      onClick={onClick} title={card.name}>
      <img className="frame" src={`/cards/frame-${card.tier}.webp`} alt="" />
      <img className="logo-art" style={box(414, 191, 644, 644)} src={card.image} alt="" loading="lazy" />
      <img className="frame" src="/cards/banner.webp" alt="" />
      <div className="cname" style={{ ...box(301, 730, 900, 160), fontSize: `${fit(sym, 860, 10.5)}cqw` }}>{sym}</div>
      {!small && plates.map((p, i) => {
        const [a, b, c] = PLATE_COLS[Math.floor(i / 6)]
        const top = PLATE_TOPS[i % 6]
        const txt = p.text ?? valueText(p.key, p.v)
        return (
          <div key={p.key} title={p.help}
            className={`plate ${highlight?.includes(p.key) ? 'hl' : ''} ${focus === p.key ? 'focus' : ''} ${p.v === null && !p.text ? 'nodata' : ''}`}
            style={box(a, top, c - a, 120)}>
            <span className="plabel" style={{ width: `${((b - a) / (c - a)) * 100}%`, fontSize: `${fit(p.label.toUpperCase(), b - a - 24, 4.2)}cqw` }}>{p.label}</span>
            <span className="pval" style={{ fontSize: `${fit(txt, c - b - 30, 7)}cqw` }}>{p.text ?? <Value stat={p.key} v={p.v} />}</span>
          </div>
        )
      })}
      {small && focus && card.raw && (
        <div className={`bigval ${card.raw[focus] == null && !mystery ? 'nodata' : ''}`}>
          <b>{mystery ? '?' : <Value stat={focus} v={card.raw[focus]} />}</b>
          <span>{rules?.stats[focus]?.label}</span>
        </div>
      )}
      {!small && <div className="ctier" style={box(191, 2104, 600, 60)}>{TIER_LABEL[card.tier]}</div>}
      {!small && card.mint_no && <div className="cmint" style={box(687, 2104, 600, 60)}>Mint #{card.mint_no}</div>}
      <div className="badges">
        {coach && <div className="badge coach-badge">Coach pick</div>}
        {card.delisted && <div className="badge red">Delisted</div>}
        {glow && <div className="badge">Pulled as {TIER_LABEL[card.pulled_tier]}</div>}
      </div>
    </div>
  )
}

export function CardBack() {
  return <div className="card back"><img className="frame" src="/cards/back.webp" alt="" /></div>
}

const TIER_POWER = { common: 0, uncommon: 1, rare: 2, epic: 3, legendary: 4 }
const REDUCED = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
// Tear line just under the top crimp: small random zigzag, rising slightly to the right like a real hand tear.
const TEAR_Y = 11
const TEAR = Array.from({ length: 41 }, (_, i) => {
  const x = i * 2.5
  const y = TEAR_Y - x * 0.012 + Math.sin(i * 2.3) * 0.45 + Math.sin(i * 0.7) * 0.35
  return [x, +y.toFixed(2)]
})
const TEAR_BODY = `polygon(${TEAR.map(([x, y]) => `${x}% ${y}%`).join(', ')}, 100% 100%, 0 100%)`
const TEAR_EDGE = `polygon(${TEAR.map(([x, y]) => `${x}% ${y}%`).join(', ')}, ${[...TEAR].reverse().map(([x, y]) => `${x}% ${y + 1.4}%`).join(', ')})`
// The torn strip is split into segments, each nested in the one to its right and hinged at their shared point,
// so small rotations add up into a curl that runs from the left corner to the right, like peeling foil.
const SEGS = 8
const SEG_PTS = 40 / SEGS
const segClip = (k) => {
  const pts = TEAR.slice(k * SEG_PTS, (k + 1) * SEG_PTS + 1)
  return `polygon(${pts[0][0]}% 0, ${pts.at(-1)[0]}% 0, ${[...pts].reverse().map(([x, y]) => `${x}% ${y}%`).join(', ')})`
}
function TearStrip({ k = SEGS - 1, peeled }) {
  const hinge = TEAR[(k + 1) * SEG_PTS]
  return (
    <div className={`tear-seg ${k < peeled ? 'on' : ''}`} style={{ '--k': k, transformOrigin: `${hinge[0]}% ${hinge[1]}%` }}>
      <img src="/pack/pack.webp" alt="" draggable={false} style={{ clipPath: segClip(k) }} />
      {k > 0 && <TearStrip k={k - 1} peeled={peeled} />}
    </div>
  )
}

// Pack opening: tap the sealed pack, the top strip tears off from left to right, the cards peek up out of
// the open pack, then they deal out face down and flip one by one with a rarity glow.
function Reveal({ title, cards, rules, onClose }) {
  const [stage, setStage] = useState(REDUCED ? 'open' : 'sealed') // sealed > ripping > open
  const [shown, setShown] = useState(REDUCED ? cards.length : 0)
  const best = Math.max(...cards.map((c) => TIER_POWER[c.tier] ?? 0))
  const [peeled, setPeeled] = useState(0)   // strip segments torn so far by a swipe
  const drag = useRef(null)
  const rip = (swiped) => {
    if (stage !== 'sealed') return
    setStage('ripping')
    if (!swiped) setTimeout(() => sfx.rip(), 120)
    setTimeout(() => { sfx.whoosh(); setStage('open') }, 1900)
  }
  // Swipe across the pack to tear it, like a real pack (and Pokemon TCG Pocket): the tear follows the finger.
  const onDown = (e) => {
    if (stage !== 'sealed') return
    const r = e.currentTarget.querySelector('.pack').getBoundingClientRect()
    drag.current = { left: r.left, width: r.width, x0: e.clientX, moved: false }
    e.currentTarget.setPointerCapture?.(e.pointerId)
  }
  const onMove = (e) => {
    const d = drag.current
    if (!d || stage !== 'sealed') return
    if (Math.abs(e.clientX - d.x0) > 6) d.moved = true
    const n = Math.max(0, Math.min(SEGS, Math.floor(((e.clientX - d.left) / d.width) * SEGS + 0.5)))
    if (n > peeled) {
      sfx.tear()
      navigator.vibrate?.(8)
      setPeeled(n)
      if (n >= SEGS - 1) { drag.current = null; rip(true) }
    }
  }
  const onUp = () => {
    const d = drag.current
    drag.current = null
    if (stage !== 'sealed' || !d) return
    if (!d.moved) rip(false)                       // a tap tears it for you
    else if (peeled >= 3) { sfx.tear(); rip(true) } // let go past the middle: the tear finishes
    else setPeeled(0)                              // barely started: the strip falls back
  }
  useEffect(() => {
    if (stage !== 'open' || shown >= cards.length) return
    const t = setTimeout(() => {
      const r = TIER_POWER[cards[shown].tier] ?? 0
      r >= 3 ? sfx.gong() : sfx.flip()
      setShown(shown + 1)
    }, shown === 0 ? 700 : 520)
    return () => clearTimeout(t)
  }, [stage, shown, cards])
  const done = stage === 'open' && shown >= cards.length
  return (
    <div className="modal" onClick={done ? onClose : undefined}>
      <div className="modal-box reveal" onClick={(e) => e.stopPropagation()}>
        <h2>{title}</h2>
        {stage !== 'open' ? (
          <div className={`pack-stage ${stage} best-${best} ${peeled ? 'tearing' : ''}`} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp}>
            <div className="pack">
              <div className="pack-peek"><CardBack /></div>
              <img className="pack-piece body" style={{ clipPath: TEAR_BODY }} src="/pack/pack.webp" alt="Sealed booster pack" />
              <div className="pack-edge" style={{ clipPath: TEAR_EDGE }} />
              <div className="pack-piece top"><TearStrip peeled={peeled} /></div>
            </div>
            {stage === 'sealed' && <p className="pack-hint">Swipe across the top to rip it open</p>}
          </div>
        ) : (
          <div className="grid reveal-grid" onClick={() => !done && setShown(cards.length)}>
            {cards.map((c, i) => (
              <div key={c.uid} className={`flip tier-${c.tier} ${i < shown ? 'on' : ''}`} style={{ '--i': i }}>
                <div className="flip-inner">
                  <div className="flip-face back"><CardBack /></div>
                  <div className="flip-face front"><Card card={c} rules={rules} /></div>
                </div>
              </div>
            ))}
          </div>
        )}
        {done ? <button className="cta" onClick={onClose}>Nice</button>
          : stage === 'open' ? <button className="ghost" onClick={() => setShown(cards.length)}>Show all</button> : null}
      </div>
    </div>
  )
}

// ---------- home ----------

function Home({ me, rules, run, setReveal, setTab, startDemo }) {
  const claim = run(async () => {
    const r = await api('/claim', {})
    if (r.streak_card) setReveal({ title: `Day ${r.streak} streak reward`, cards: [r.streak_card] })
  })
  const pack = run(async () => setReveal({ title: 'Pack opened', cards: await api('/shop/pack', {}) }))
  return (
    <div className="home">
      {!localStorage.getItem('demoDone') && (
        <section className="panel invite">
          <h2>New here? Try a guided practice</h2>
          <p>Play one free match with famous cards and a coach who explains every round. No energy, no risk.</p>
          <button className="cta" onClick={startDemo}>Start practice</button>
        </section>
      )}
      <section className="panel">
        <h2>Daily claim</h2>
        <p>{me.claimed_today ? 'Claimed today. Come back tomorrow to keep your streak.' : `Claim ${rules?.numbers.DAILY_GEMS} Gems and keep your streak alive.`}</p>
        <button className="cta" disabled={me.claimed_today} onClick={claim}>{me.claimed_today ? 'Claimed' : `Claim ${rules?.numbers.DAILY_GEMS} 💎`}</button>
        {me.next_streak_reward && <p className="muted small">Streak {me.streak}. Day {me.next_streak_reward.day}: free {TIER_LABEL[me.next_streak_reward.tier]} or better card.</p>}
      </section>
      <section className="panel">
        <h2>Open a pack</h2>
        <p>{rules?.numbers.PACK_PRICE} Gems for 5 fighters. Odds: {rules && Object.entries(rules.odds).map(([t, o]) => `${TIER_LABEL[t]} ${o}%`).join(', ')}.</p>
        <button className="cta" disabled={me.gems < (rules?.numbers.PACK_PRICE ?? 100)} onClick={pack}>Open pack ({rules?.numbers.PACK_PRICE} 💎)</button>
      </section>
      <section className="panel">
        <h2>Battle</h2>
        <p>Pick 5 cards, face a player or a Trench Bot. Win = {rules?.numbers.WIN_GEMS} Gems and a chance at a free card.</p>
        <button className="cta" onClick={() => setTab('Battle')}>Find a match</button>
      </section>
    </div>
  )
}

// ---------- collection ----------

function useCollection(deps) {
  const [cards, setCards] = useState(null)
  useEffect(() => { api('/collection').then(setCards).catch(() => setCards([])) }, deps)
  return cards
}

function Collection({ rules }) {
  const cards = useCollection([])
  const [q, setQ] = useState('')
  const [tier, setTier] = useState('')
  if (!cards) return <p className="muted">Loading…</p>
  const shown = cards.filter((c) => (!tier || c.tier === tier) && (!q || `${c.symbol} ${c.name} ${c.traits?.join(' ')}`.toLowerCase().includes(q.toLowerCase())))
  return (
    <div>
      <div className="row">
        <input placeholder="Search symbol, name or trait" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={tier} onChange={(e) => setTier(e.target.value)}>
          <option value="">All tiers</option>
          {Object.entries(TIER_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <span className="muted">{shown.length} of {cards.length} cards</span>
      </div>
      <div className="grid">{shown.map((c) => <Card key={c.uid} card={c} rules={rules} />)}</div>
    </div>
  )
}

// ---------- battle ----------

// ---------- deck ----------

const DECK_KEY = 'trenchDeck'
const loadDeck = () => { try { return { cards: [], trump: '', ...JSON.parse(localStorage.getItem(DECK_KEY)) } } catch { return { cards: [], trump: '' } } }
const saveDeck = (d) => localStorage.setItem(DECK_KEY, JSON.stringify(d))

// The saved deck, keeping only cards you still own and can play, and a trump you still have.
function validDeck(me, cards) {
  const d = loadDeck()
  const playable = (cards || []).filter((c) => !c.delisted)
  const byUid = Object.fromEntries(playable.map((c) => [c.uid, c]))
  return { playable, byUid, cards: d.cards.filter((u) => byUid[u]), trump: me.stables.some((s) => s.coin_id === d.trump) ? d.trump : '' }
}

function Deck({ me, rules, setTab }) {
  const cards = useCollection([])
  const [, redraw] = useState(0)
  if (!cards || !rules) return <p className="muted">Loading…</p>
  const { playable, byUid, cards: deck, trump } = validDeck(me, cards)
  const update = (d) => { saveDeck({ cards: deck, trump, ...d }); redraw((n) => n + 1) }
  const toggle = (uid) => update({ cards: deck.includes(uid) ? deck.filter((x) => x !== uid) : deck.length < 5 ? [...deck, uid] : deck })
  const auto = () => update({ cards: [...playable].sort((a, b) => TIER_RANK[a.tier] - TIER_RANK[b.tier] || b.uid - a.uid).slice(0, 5).map((c) => c.uid) })
  return (
    <div>
      <div className="row">
        <h2>Your deck ({deck.length}/5)</h2>
        <button className="ghost" onClick={auto} title="Picks your 5 rarest cards">Auto pick</button>
        {me.stables.length > 0 && (
          <select value={trump} onChange={(e) => update({ trump: e.target.value })} title="Stablecoin trump: boosts one card once, then it's used up">
            <option value="">No trump</option>
            {me.stables.map((s) => <option key={s.coin_id} value={s.coin_id}>{s.symbol.toUpperCase()} +{rules.trump[s.tier].boost * 100}% (x{s.qty})</option>)}
          </select>
        )}
        <button className="cta" disabled={deck.length !== 5} onClick={() => setTab('Battle')}>To battle</button>
      </div>
      <p className="muted small">Pick 5 cards. Your deck is saved, so next time you can go straight to Battle.</p>
      <div className="deckslots">
        {[0, 1, 2, 3, 4].map((i) => byUid[deck[i]]
          ? <Card key={deck[i]} card={byUid[deck[i]]} rules={rules} onClick={() => toggle(deck[i])} />
          : <div key={i} className="slot-empty">{i + 1}</div>)}
      </div>
      {playable.length < 5 && <p className="muted">You need at least 5 playable cards. Open a pack first.</p>}
      <div className="grid">{playable.map((c) => <Card key={c.uid} card={c} rules={rules} selected={deck.includes(c.uid)} onClick={() => toggle(c.uid)} />)}</div>
    </div>
  )
}

// ---------- battle ----------

function Battle({ me, rules, refresh, demo, setDemo, setTab }) {
  const cards = useCollection([])
  const [phase, setPhase] = useState('lobby') // lobby | queued | arena
  const [init, setInit] = useState(null)
  const [error, setError] = useState('')
  const [queuedFor, setQueuedFor] = useState(15)
  const ws = useRef(null)
  const subs = useRef(new Set())

  useEffect(() => {
    let alive = true
    socketUrl().then(({ url, auth }) => {
      if (!alive) return
      const s = new WebSocket(url)
      ws.current = s
      s.onopen = () => { s.send(auth); if (demo) { setDemo(false); s.send(JSON.stringify({ type: 'demo' })) } }
      s.onmessage = (ev) => {
        const msg = JSON.parse(ev.data)
        if (msg.type === 'queued') { setQueuedFor(msg.seconds); setPhase('queued') }
        if (msg.type === 'match') { setError(''); setInit(msg.state); setPhase('arena') }
        if (msg.type === 'error') { setError(msg.error); setPhase((p) => (p === 'queued' ? 'lobby' : p)) }
        subs.current.forEach((f) => f(msg))
      }
    })
    return () => { alive = false; ws.current?.close() }
  }, [])

  const send = (m) => ws.current?.readyState === 1 && ws.current.send(JSON.stringify(m))
  const subscribe = (f) => { subs.current.add(f); return () => subs.current.delete(f) }

  if (!cards || !rules) return <p className="muted">Loading…</p>
  if (phase === 'arena') {
    return <Arena key={init.id} init={init} me={me} rules={rules} send={send} subscribe={subscribe} refresh={refresh}
      onExit={(toDeck) => { setPhase('lobby'); setInit(null); if (toDeck) setTab('Deck') }} />
  }

  const { byUid, cards: deck, trump } = validDeck(me, cards)
  const stable = me.stables.find((s) => s.coin_id === trump)
  return (
    <div className="lobby">
      <div className="row">
        <h2>Battle</h2>
        <button className="ghost" onClick={() => setTab('Deck')}>Edit deck</button>
      </div>
      {deck.length === 5 ? (
        <>
          <div className="deckslots">{deck.map((u) => <Card key={u} card={byUid[u]} rules={rules} />)}</div>
          {stable && <p className="muted small">Trump: {stable.symbol.toUpperCase()} +{rules.trump[stable.tier].boost * 100}%</p>}
        </>
      ) : (
        <p className="note">You need a deck of 5 cards. <button className="cta" onClick={() => setTab('Deck')}>Build my deck</button></p>
      )}
      <div className="row">
        <button className="cta fight" disabled={deck.length !== 5 || phase === 'queued' || me.energy.energy < 1}
          onClick={() => { sfx.select(); setError(''); send({ type: 'queue', deck, trump: trump || null }) }}>
          {phase === 'queued' ? 'Finding opponent…' : me.energy.energy < 1 ? 'No energy' : 'Fight (1 ⚡)'}
        </button>
        <button className="ghost" onClick={() => { sfx.select(); send({ type: 'demo' }) }} title="Free match with a coach. No energy, no rewards.">Guided practice</button>
      </div>
      {!me.tutorial_done && <p className="note">First match is a practice round against an easy bot.</p>}
      {error && <div className="error">{error}</div>}
      {phase === 'queued' && <MatchFinder seconds={queuedFor} onCancel={() => { sfx.select(); send({ type: 'leave' }); setPhase('lobby') }} />}
    </div>
  )
}

const TIPS = [
  'Each card plays only once, so save your monster for the stat it rules.',
  'One round is flipped: the lowest value wins it. Tiny caps shine there.',
  'Their 5 cards are shown up top. Guess what they will throw next.',
  'Missing data always loses the round. Check a card before you bring it.',
  'Rekt counts how far a coin fell from its top. Old memes love this stat.',
  'Comeback is the bounce from the bottom. Survivors win it.',
  'Fame is how many people watch the coin on CoinGecko.',
  'Bring a stablecoin as a trump to boost one card, once per match.',
  'Values are real CoinGecko data, refreshed every day. Yesterday\'s pick may not win today.',
  'Pump 24H swings every day. A red card today can be a hero tomorrow.',
  'Holders counts wallets on Solana. Community coins punch above their size.',
  'Win a match for Gems and a chance at a free card.',
]

// Fullscreen while the server looks for an opponent: Digby digs, the clock runs, a tip changes every few seconds.
function MatchFinder({ seconds, onCancel }) {
  const [t, setT] = useState(0)
  const [tip, setTip] = useState(() => Math.floor(Math.random() * TIPS.length))
  useEffect(() => {
    const start = Date.now()
    const id = setInterval(() => setT(Math.floor((Date.now() - start) / 1000)), 250)
    const tipId = setInterval(() => setTip((i) => (i + 1 + Math.floor(Math.random() * (TIPS.length - 1))) % TIPS.length), 6000)
    return () => { clearInterval(id); clearInterval(tipId) }
  }, [])
  const left = Math.max(0, seconds - t)
  return (
    <div className="overlay finder">
      <div className="finder-box">
        <div className="finder-dig">
          <i className="finder-card c1" /><i className="finder-card c2" /><i className="finder-card c3" />
          <img src="/brand/digby-dig.webp" alt="" />
        </div>
        <h2 className="finder-title">Finding an opponent<span className="dots"><i>.</i><i>.</i><i>.</i></span></h2>
        <div className="finder-clock">{String(Math.floor(t / 60)).padStart(2, '0')}:{String(t % 60).padStart(2, '0')}</div>
        <p className="muted small">{left > 0 ? `A Trench Bot takes the seat in ${left}s if nobody shows up` : 'Calling in a Trench Bot…'}</p>
        <div className="finder-tip" key={tip}><b>Tip</b> {TIPS[tip]}</div>
        <button className="ghost" onClick={onCancel}>Cancel</button>
      </div>
    </div>
  )
}

const INTRO_MS = 2500 // server waits this long after the match starts (VS screen + round call)
const ROUND_MS = 8500 // server waits this long after each round (the clash)

function Arena({ init, me, rules, send, subscribe, refresh, onExit }) {
  const [st, setSt] = useState(init)
  const [step, setStep] = useState('vs') // vs | call | pick | clash | ko
  const [clash, setClash] = useState(null) // { r, stage } stage 0 fly in, 1 flip, 2 count, 3 impact
  const [hp, setHp] = useState(init.score) // round wins shown on the health bars
  const [seen, setSeen] = useState(init.log.length) // rounds whose clash has been shown
  const [end, setEnd] = useState(null)
  const [showRewards, setShowRewards] = useState(false)
  const [oppReady, setOppReady] = useState(false)
  const [myPick, setMyPick] = useState(null)
  const [useTrump, setUseTrump] = useState(false)
  const [clock, setClock] = useState(Date.now() + INTRO_MS)
  const [emote, setEmote] = useState(null)
  const [shake, setShake] = useState(false)
  const [muted, setMutedState] = useState(isMuted())
  const busy = useRef(false)
  const pendingEnd = useRef(null)
  const timers = useRef([])
  const later = (ms, fn) => timers.current.push(setTimeout(fn, ms))
  const you = st.you

  const callRound = () => {
    setStep('call'); sfx.gong(); later(550, sfx.dig)
    later(900, () => setStep('pick'))
  }

  const showEnd = (msg) => {
    setSt(msg.state); setEnd(msg); setStep('ko'); setHp(msg.state.score); setSeen(msg.state.log.length)
    const w = msg.state.winner
    sfx.ko(); later(500, w === 'you' ? sfx.win : sfx.lose)
    later(1400, () => setShowRewards(true))
    refresh()
  }

  const runClash = (r, state) => {
    const t0 = Date.now()
    busy.current = true
    // Full screen fight: cards land face down, flip with the stat hidden, trade 3 hits, then the values
    // count up and the winner lands the final blow.
    const go = (stage, ms, fx) => later(ms, () => { setClash((c) => ({ ...c, stage })); fx?.() })
    setStep('clash'); setClash({ r, stage: 0 }); sfx.whoosh()
    later(700, sfx.charge)
    go(1, 1200, sfx.flip)
    go(2, 2000, () => later(250, sfx.jab))
    go(3, 2800, () => later(250, sfx.jab))
    go(4, 3600, () => later(270, sfx.clank))
    go(5, 4400, sfx.charge)
    later(5800, () => {
      setClash((c) => ({ ...c, stage: 6 })); setHp(state.score); setSeen(r.round)
      const loser = r.winner === null ? null : r.cards[1 - r.winner]
      if (r.winner === null) sfx.clank()
      else { loser.value == null ? sfx.crumble() : sfx.hit(); setShake(true); later(450, () => setShake(false)) }
    })
    later(7600, () => {
      busy.current = false
      setClash(null); setOppReady(false); setMyPick(null); setUseTrump(false)
      if (pendingEnd.current) showEnd(pendingEnd.current)
      else if (!state.finished) { setClock(t0 + ROUND_MS); callRound() }
    })
  }

  const handler = useRef()
  handler.current = (msg) => {
    if (msg.type === 'picked') { setSt(msg.state); if (msg.by !== msg.state.you) setOppReady(true) }
    if (msg.type === 'round') { setSt(msg.state); runClash(msg.result, msg.state) }
    if (msg.type === 'end') { if (busy.current) pendingEnd.current = msg; else showEnd(msg) }
    if (msg.type === 'emote') { setEmote(msg); later(2500, () => setEmote(null)) }
  }
  useEffect(() => {
    const off = subscribe((m) => handler.current(m))
    sfx.vs()
    later(1600, callRound)
    return () => { off(); timers.current.forEach(clearTimeout) }
  }, [])

  const roundIdx = clash ? clash.r.round - 1 : Math.min(st.round, st.stats.length - 1)
  const stat = st.stats[roundIdx]
  const low = roundIdx === st.low_round
  const label = rules.stats[stat].label
  const canPick = step === 'pick' && !myPick && !st.finished
  const pick = (c) => { if (!canPick) return; setMyPick(c.uid); sfx.select(); send({ type: 'pick', uid: c.uid, trump: useTrump }) }
  const toggleMute = () => { setMuted(!muted); setMutedState(!muted) }
  const oppName = st.opponent.name
  const myName = st.me.name || 'You'

  const outcome = (side) => {
    if (!clash) return ''
    const st2 = clash.stage
    if (st2 === 2) return side === you ? 'atk' : 'hurt'
    if (st2 === 3) return side === you ? 'hurt' : 'atk'
    if (st2 === 4) return 'meet'
    if (st2 < 6) return ''
    const w = clash.r.winner
    if (w === null) return 'tie'
    if (w === side) return 'win'
    return clash.r.cards[side].value == null ? 'crumble' : 'lose'
  }
  const fullCard = (side, uid) => ((side === you ? st.me.deck : st.opponent.deck) || []).find((c) => c.uid === uid)

  let koWord = ''
  if (end) {
    const s = end.state
    koWord = s.forfeit != null ? (s.forfeit === you ? 'FORFEIT' : 'THEY FLED') : s.winner === 'draw' ? 'DRAW' : s.winner === 'you' ? (s.score[1 - you] === 0 ? 'FLAWLESS' : 'VICTORY') : 'REKT!'
  }

  return (
    <div className={`arena-screen ${shake ? 'shake' : ''}`}>
      <div className="hud">
        <Fighter name={myName} hits={hp[1 - you]} />
        <div className="hud-mid">
          {step === 'pick' ? <Timer key={st.round} start={clock} seconds={st.demo ? rules.numbers.DEMO_PICK_SECONDS : rules.numbers.PICK_SECONDS} /> : <span className="timer">{hp[you]} : {hp[1 - you]}</span>}
          <button className="icon" onClick={toggleMute} title={muted ? 'Sound off' : 'Sound on'}>{muted ? '🔇' : '🔊'}</button>
        </div>
        <Fighter name={oppName} hits={hp[you]} opp />
      </div>
      <div className="stats">
        {st.stats.map((s, i) => {
          const r = i < seen ? st.log[i] : null
          const res = r ? (r.winner === null ? 'tie' : r.winner === you ? 'won' : 'lost') : ''
          return (
            <span key={s} className={`chip ${i === roundIdx && !end && !r ? 'now' : ''} ${i === st.low_round ? 'low' : ''} ${res}`}>
              {i + 1}. {rules.stats[s].label}{i === st.low_round ? ' ↓' : ''}
              {r && <span className="chip-cards" title={`${r.cards[you].symbol} vs ${r.cards[1 - you].symbol}`}><img src={r.cards[you].image} alt="" />v<img src={r.cards[1 - you].image} alt="" /></span>}
            </span>
          )
        })}
      </div>
      {st.opponent.deck && (
        <div className="opp">
          {st.opponent.deck.map((c) => <Card key={c.uid} card={c} rules={rules} small focus={stat} dim={st.opponent.played.includes(c.uid)} />)}
        </div>
      )}

      <div className="stage">
        <Slot side="me" ready={!!myPick} />
        <div className="stage-vs">VS</div>
        <Slot side="opp" ready={oppReady} />
      </div>
      {clash && (
        <div className="overlay fight">
          <div className="hud">
            <Fighter name={myName} hits={hp[1 - you]} />
            <div className="fight-title"><b>ROUND {roundIdx + 1}</b><span className={low ? 'low' : ''}>{label}{low ? ' · LOWEST WINS' : ''}</span></div>
            <Fighter name={oppName} hits={hp[you]} opp />
          </div>
          <div className="stage">
            <Slot side="me" rules={rules} stat={stat} clash={clash} c={clash.r.cards[you]} full={fullCard(you, clash.r.cards[you].uid)} outcome={outcome(you)} sound />
            <div className={`stage-vs ${clash.stage >= 2 ? 'boom' : ''}`} key={clash.stage}>{clash.stage >= 2 && clash.stage !== 5 && (clash.stage < 6 || clash.r.winner !== null) && <i className="spark" />}VS</div>
            <Slot side="opp" rules={rules} stat={stat} clash={clash} c={clash.r.cards[1 - you]} full={fullCard(1 - you, clash.r.cards[1 - you].uid)} outcome={outcome(1 - you)} />
            {clash.stage >= 6 && (
              <div className={`verdict ${clash.r.winner === you ? 'good' : clash.r.winner === null ? '' : 'bad'}`}>
                {clash.r.winner === null ? 'TIE' : clash.r.winner === you ? 'ROUND WON' : 'ROUND LOST'}
              </div>
            )}
          </div>
        </div>
      )}
      {emote && <div className="emote">{emote.by === you ? 'You' : oppName}: {emote.text}</div>}

      {!end && (
        <div className="hand-zone">
          <div className="row">
            <b>Round {roundIdx + 1}: {low ? <>play your <span className="lowword">LOWEST</span></> : 'play your best'} {label} card</b>
            {st.me.trump && !st.me.trump_used && (
              <label className="toggle"><input type="checkbox" checked={useTrump} onChange={(e) => setUseTrump(e.target.checked)} /> Trump {st.me.trump.symbol} {low ? '−' : '+'}{st.me.trump.boost * 100}%</label>
            )}
            <button className="ghost" onClick={() => send({ type: 'leave' })}>{st.demo ? 'Quit practice' : 'Leave (counts as a loss)'}</button>
          </div>
          {st.demo && st.coach && canPick && <Coach st={st} rules={rules} />}
          <p className="muted small">{rules.stats[stat].help}. {myPick ? 'Locked in. Waiting for the opponent…' : canPick ? 'Pick a card.' : ''}</p>
          <div className={`grid hand ${canPick ? '' : 'locked'}`}>
            {st.me.hand.filter((c) => c.uid !== myPick).map((c) => <Card key={c.uid} card={c} rules={rules} focus={stat} coach={st.demo && canPick && c.uid === st.coach} onClick={canPick ? () => pick(c) : undefined} />)}
          </div>
          <Emotes me={me} rules={rules} send={send} />
        </div>
      )}

      {step === 'vs' && (
        <div className="overlay vs-screen">
          <div className="vs-side l"><img src="/brand/digby-pumped.webp" alt="" /><b>{myName}</b></div>
          <div className="vs-word">VS</div>
          <div className="vs-side r"><img className="shadow" src="/brand/digby-pumped.webp" alt="" /><b>{oppName}</b></div>
        </div>
      )}
      {step === 'call' && (
        <div className="overlay call">
          <div className="call-round">ROUND {roundIdx + 1}</div>
          <div className={`call-stat ${low ? 'low' : ''}`}>{label}{low ? ' · LOWEST WINS' : ''}</div>
          <div className="call-go">DIG!</div>
        </div>
      )}
      {step === 'ko' && end && (
        <div className="overlay ko">
          <div className={`ko-word ${end.state.winner === 'you' || end.state.winner === 'draw' ? 'good' : ''}`}>{koWord}</div>
          {end.state.winner === 'you'
            ? <img className="ko-digby" src="/brand/digby-win.webp" alt="" />
            : <img className="ko-digby" src={end.state.winner === 'draw' ? '/brand/digby-dig.webp' : '/brand/digby-rekt.webp'} alt="" />}
          <h2>{end.state.winner === 'you' ? 'You win!' : end.state.winner === 'draw' ? 'Draw: nobody wins' : 'You lose'} {end.state.score[you]} : {end.state.score[1 - you]}</h2>
          {showRewards && (
            <div className="ko-panel">
              {end.state.demo && <p>Practice done. Now build your own deck of 5 and play for real: wins pay {rules.numbers.WIN_GEMS} Gems and a chance at a free card.</p>}
              <ol className="recap">
                {end.state.log.map((r, i) => (
                  <li key={i} className={r.winner === null ? 'tie' : r.winner === you ? 'won' : 'lost'}>
                    <span className="recap-stat">{i + 1}. {rules.stats[r.stat].label}{r.low ? ' ↓' : ''}</span>
                    <span><img src={r.cards[you].image} alt="" />{r.cards[you].symbol} <b>{rawLabel(r.stat, r.cards[you].value)}</b></span>
                    <span className="muted">vs</span>
                    <span><b>{rawLabel(r.stat, r.cards[1 - you].value)}</b> {r.cards[1 - you].symbol}<img src={r.cards[1 - you].image} alt="" /></span>
                  </li>
                ))}
              </ol>
              {end.rewards?.gems && <p className="big-gems">+{end.rewards.gems} 💎</p>}
              {end.rewards?.card && <><p>Card drop!</p><div className="ko-drop"><Card card={end.rewards.card} rules={rules} /></div></>}
              <button className="cta" onClick={() => { if (end.state.demo) localStorage.setItem('demoDone', '1'); onExit(end.state.demo) }}>{end.state.demo ? 'Build my deck' : 'Back to lobby'}</button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function Fighter({ name, hits, opp }) {
  // Health: 5 segments, one lost for every round the other side wins.
  return (
    <div className={`fighter ${opp ? 'opp' : ''}`}>
      <img className={`ava ${opp ? 'shadow' : ''}`} src="/apple-touch-icon.png" alt="" />
      <div className="fighter-info">
        <b>{name}</b>
        <div className="hp">{[0, 1, 2, 3, 4].map((i) => <i key={i} className={i < 5 - hits ? 'on' : 'off'} />)}</div>
      </div>
    </div>
  )
}

function Slot({ side, rules, stat, clash, c, full, outcome, ready, sound }) {
  if (!c) {
    return (
      <div className={`slot ${side}`}>
        {ready ? <div className="slot-card ready"><img src="/cards/back.webp" alt="" /></div> : <div className="slot-empty">?</div>}
      </div>
    )
  }
  const stage = clash.stage
  return (
    <div className={`slot ${side} ${outcome}`}>
      <div className={`slot-card ${stage === 0 ? 'fly' : ''} ${stage >= 1 ? 'flipped' : ''}`}>
        <div className="face back"><img src="/cards/back.webp" alt="" /></div>
        <div className="face front">{full ? <Card card={full} rules={rules} small focus={stat} mystery={stage < 6} /> : <div className="mini"><img src={c.image} alt="" /><b>{c.symbol}</b></div>}</div>
      </div>
      <div className={`count ${c.value == null ? 'nodata' : ''}`}>{stage >= 5 ? <Count stat={stat} v={c.value} sound={sound} /> : ' '}</div>
      {c.trump && stage >= 5 && <small className="muted">{c.trump} boost</small>}
    </div>
  )
}

function Count({ stat, v, sound }) {
  const [x, setX] = useState(0)
  useEffect(() => {
    if (v == null) return
    let raf, last = 0
    const t0 = performance.now()
    const step = (t) => {
      const k = Math.min(1, (t - t0) / 1000)
      setX(k === 1 ? v : v * (1 - (1 - k) ** 3))
      if (sound && k < 1 && t - last > 90) { sfx.tick(); last = t }
      if (k < 1) raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [v])
  return v == null ? 'no data' : rawLabel(stat, x)
}

const TIER_RANK = { legendary: 0, epic: 1, rare: 2, uncommon: 3, common: 4 }

function Coach({ st, rules }) {
  const stat = st.stats[st.round]
  const label = rules.stats[stat].label
  const low = st.round === st.low_round
  const card = st.me.hand.find((c) => c.uid === st.coach)
  const intro = [
    'Both of you pick a card at the same time, and each card plays only once. Their 5 cards are shown on top, so you can guess what they will play.',
    'Plan ahead: the 5 stats for this match are in the bar at the top. Keep each card for the stat it is best at.',
    'Some rounds are close. If you can\'t win a round, play your weakest card there and save the strong ones.',
    'Watch out: this round is flipped. The LOWEST value wins, so a small number is good here.',
    'Last round: one card left, so it plays itself.',
  ][st.round] || ''
  return (
    <div className="coachbox">
      <b>Coach</b>
      <p>{intro}</p>
      <p>This round is <b>{label}</b>: {rules.stats[stat].help.charAt(0).toLowerCase() + rules.stats[stat].help.slice(1)}. {low ? 'Lowest wins.' : 'Highest wins.'}</p>
      {card && <p>My pick: <b>{card.symbol}</b> with {rawLabel(stat, card.raw[stat])}. It's marked in your hand.</p>}
    </div>
  )
}

function Timer({ start, seconds }) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 250); return () => clearInterval(t) }, [])
  const left = Math.max(0, Math.ceil(seconds - Math.max(0, now - start) / 1000))
  return <span className={`timer ${left <= 5 ? 'low' : ''}`}>{left}s</span>
}

function Emotes({ me, rules, send }) {
  const owned = me.cosmetics.filter((k) => rules.emotes[k]).flatMap((k) => rules.emotes[k])
  if (!owned.length) return null
  return <div className="row emotes">{owned.map((e) => <button key={e} className="ghost" onClick={() => send({ type: 'emote', text: e })}>{e}</button>)}</div>
}

// ---------- shop ----------

function Shop({ me, rules, run, setReveal }) {
  const [shop, setShop] = useState(null)
  useEffect(() => { api('/shop').then(setShop) }, [])
  if (!shop) return <p className="muted">Loading…</p>
  const buy = (path, body) => run(async () => api(path, body))
  return (
    <div>
      <section className="panel">
        <h2>Packs and energy</h2>
        <div className="row">
          <button className="cta" onClick={run(async () => setReveal({ title: 'Pack opened', cards: await api('/shop/pack', {}) }))}>Pack of {shop.pack_size}: {shop.pack_price} 💎</button>
          <button className="ghost" onClick={buy('/shop/energy', {})}>Full energy refill: {shop.energy_price} 💎</button>
        </div>
      </section>
      <section className="panel">
        <h2>Stablecoin trumps</h2>
        <p className="muted">Bring one to a battle to make one card's value better once: higher, or lower in the lowest wins round. It's used up after you play it.</p>
        <div className="shop">
          {shop.stables.map((s) => (
            <div key={s.id} className={`item tier-${s.tier}`}>
              <img src={s.image} alt="" /><b>{s.symbol.toUpperCase()}</b><span>+{s.boost * 100}%</span>
              <button onClick={buy('/shop/stable', { coin_id: s.id })}>{s.price} 💎</button>
            </div>
          ))}
        </div>
      </section>
      <section className="panel">
        <h2>Cosmetics</h2>
        <div className="shop">
          {shop.cosmetics.map((c) => {
            const owned = me.cosmetics.includes(c.id)
            return (
              <div key={c.id} className="item">
                <div className={`swatch ${c.id}`} /><b>{c.name}</b><span>{c.kind.replace('_', ' ')}</span>
                <button disabled={owned} onClick={buy('/shop/cosmetic', { item: c.id })}>{owned ? 'Owned' : `${c.price} 💎`}</button>
              </div>
            )
          })}
        </div>
      </section>
    </div>
  )
}

// ---------- quests, ranks, profile, fairness, how to ----------

function Quests({ run }) {
  const [list, setList] = useState(null)
  const [code, setCode] = useState('')
  const load = () => api('/campaigns').then(setList)
  useEffect(() => { load() }, [])
  if (!list) return <p className="muted">Loading…</p>
  const claim = (id, body = {}) => run(async () => { await api('/campaigns/claim', { id, ...body }); await load() })
  return (
    <div className="quests">
      {list.map((c) => (
        <div key={c.id} className="panel">
          <h3>{c.name} <span className="pill gem">+{c.reward} 💎</span></h3>
          <p>{c.description}</p>
          {c.kind === 'task' && <div className="progress"><i style={{ width: `${(100 * c.progress) / c.target}%` }} /><span>{c.progress}/{c.target}</span></div>}
          {c.kind === 'social' && !c.claimed && <a className="ghost btn" href={c.param} target="_blank" rel="noreferrer">Open X</a>}
          {c.kind === 'promo' && !c.claimed && <input placeholder="Code" value={code} onChange={(e) => setCode(e.target.value)} />}
          <button className="cta" disabled={c.claimed || (c.kind === 'task' && c.progress < c.target)}
            onClick={claim(c.id, c.kind === 'promo' ? { code } : {})}>{c.claimed ? 'Claimed' : 'Claim'}</button>
          <p className="muted small">Ends {c.end.slice(0, 10)}</p>
        </div>
      ))}
    </div>
  )
}

function Ranks() {
  const [lb, setLb] = useState(null)
  useEffect(() => { api('/leaderboard').then(setLb) }, [])
  if (!lb) return <p className="muted">Loading…</p>
  const cols = [['wins', 'Most wins'], ['collection', 'Biggest collection'], ['recruiters', 'Top recruiters']]
  return (
    <div className="ranks">
      {cols.map(([k, label]) => (
        <section key={k} className="panel">
          <h2>{label}</h2>
          {lb[k].length === 0 ? <p className="muted">Nobody yet. Be first.</p> :
            <ol>{lb[k].map((r, i) => <li key={i}><span>{r.name}</span><b>{r.value}</b></li>)}</ol>}
        </section>
      ))}
    </div>
  )
}

// Top right corner: the player's name opens a menu with Profile and Log out.
function UserMenu({ me, logout, openProfile }) {
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    if (!open) return
    const close = (e) => { if (!box.current?.contains(e.target)) setOpen(false) }
    document.addEventListener('pointerdown', close)
    return () => document.removeEventListener('pointerdown', close)
  }, [open])
  const pick = (fn) => () => { setOpen(false); fn() }
  return (
    <div className="user-menu" ref={box}>
      <button className="ghost" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        {me?.name ?? 'Account'} ▾
      </button>
      {open && (
        <div className="user-menu-list" role="menu">
          <button role="menuitem" onClick={pick(openProfile)}>Profile</button>
          <button role="menuitem" onClick={pick(logout)}>Log out</button>
        </div>
      )}
    </div>
  )
}

function Profile({ me, rules, run, x }) {
  const link = `${location.origin}/?ref=${me.ref_code}`
  const [name, setName] = useState(me.name)
  const saveName = run(async () => api('/name', { name: name.trim() }))
  const equip = (slot, item) => run(async () => api('/equip', { slot, item }))
  const owned = me.cosmetics.filter((k) => !rules?.emotes[k])
  return (
    <div className={`profile banner-${me.equipped.banner || 'none'}`}>
      <section className={`panel frame-${me.equipped.frame || 'none'}`}>
        <h2>{me.name}</h2>
        {me.equipped.title && <p className="title">{rules?.titles[me.equipped.title]?.name}</p>}
        <p className="muted small">{me.wallet}</p>
        {me.x_handle && <p><a href={`https://x.com/${me.x_handle}`} target="_blank" rel="noreferrer">@{me.x_handle}</a></p>}
      </section>
      <section className="panel">
        <h2>Username</h2>
        <p className="muted small">Shown in battles and on the leaderboard. 3 to 16 letters, numbers or _.</p>
        <div className="row">
          <input value={name} maxLength={16} onChange={(e) => setName(e.target.value)} />
          <button className="cta" disabled={name.trim() === me.name} onClick={saveName}>Save</button>
        </div>
      </section>
      <section className="panel">
        <h2>X account</h2>
        {me.x_handle ? <p>Connected as <b>@{me.x_handle}</b>.</p>
          : x ? <><p className="muted small">Link your X account to your profile.</p><button className="cta" onClick={x.link}>Connect X</button></>
          : <p className="muted small">Connecting X needs a real login (not available in dev login).</p>}
      </section>
      <section className="panel">
        <h2>Refer friends</h2>
        <p>Friends get {rules?.numbers.REFERRAL_WELCOME} Gems. You get {rules?.numbers.REFERRAL_BONUS} Gems when they reach a 3 day streak, plus {rules && rules.numbers.REFERRAL_CUT * 100}% of the Gems they earn (up to {rules?.numbers.REFERRAL_CUT_DAILY_CAP} a day).</p>
        <div className="row"><input readOnly value={link} /><button className="ghost" onClick={() => navigator.clipboard.writeText(link)}>Copy</button></div>
        <p className="muted small">{me.referrals} joined, {me.referrals_qualified} reached a 3 day streak.</p>
      </section>
      <section className="panel">
        <h2>Titles</h2>
        <div className="row wrap">
          {rules && Object.entries(rules.titles).map(([k, t]) => {
            const has = me.titles.includes(k)
            return <button key={k} className={me.equipped.title === k ? 'cta' : 'ghost'} disabled={!has} title={t.how} onClick={equip('title', me.equipped.title === k ? null : k)}>{t.name}{has ? '' : ' (locked)'}</button>
          })}
        </div>
      </section>
      <section className="panel">
        <h2>Your cosmetics</h2>
        {owned.length === 0 ? <p className="muted">Nothing yet. See the Shop.</p> : (
          <div className="row wrap">
            {owned.map((k) => {
              const slot = k.startsWith('frame') ? 'frame' : k.startsWith('back') ? 'card_back' : 'banner'
              const on = me.equipped[slot] === k
              return <button key={k} className={on ? 'cta' : 'ghost'} onClick={equip(slot, on ? null : k)}>{k.replace(/_/g, ' ')}{on ? ' ✓' : ''}</button>
            })}
          </div>
        )}
      </section>
    </div>
  )
}

function Fair() {
  const [f, setF] = useState(null)
  const [mine, setMine] = useState(null)
  useEffect(() => { api('/fairness').then(setF); api('/fairness/mine').then(setMine).catch(() => setMine([])) }, [])
  if (!f) return <p className="muted">Loading…</p>
  return (
    <div>
      <section className="panel">
        <h2>Provably fair</h2>
        <p>Every card and every battle's stats come from <code>{f.formula}</code>.</p>
        <p>Today's seed is secret, but its hash is public now, so we can't change it. It is revealed tomorrow, and anyone can recompute every pull. The Solana blockhash means nobody, including us, knows a result in advance.</p>
      </section>
      <section className="panel">
        <h2>Seeds</h2>
        <table><thead><tr><th>Day</th><th>Seed hash (public in advance)</th><th>Seed (revealed next day)</th></tr></thead>
          <tbody>{f.seeds.map((s) => <tr key={s.day}><td>{s.day}</td><td><code>{s.seed_hash.slice(0, 20)}…</code></td><td><code>{s.seed ? s.seed.slice(0, 20) + '…' : 'secret until tomorrow'}</code></td></tr>)}</tbody></table>
      </section>
      <section className="panel">
        <h2>Your pulls</h2>
        {!mine?.length ? <p className="muted">No pulls yet.</p> :
          <table><thead><tr><th>Day</th><th>#</th><th>Kind</th><th>Blockhash</th><th>Check</th></tr></thead>
            <tbody>{mine.map((p) => <tr key={p.day + p.nonce}><td>{p.day}</td><td>{p.nonce}</td><td>{p.kind}</td><td><code>{p.blockhash.slice(0, 12)}…</code></td>
              <td>{p.verified === null ? 'after seed reveal' : p.verified ? '✓ verified' : '✗ mismatch'}</td></tr>)}</tbody></table>}
      </section>
    </div>
  )
}

function HowTo({ rules, startDemo }) {
  if (!rules) return null
  const n = rules.numbers
  return (
    <div className="howto">
      <section className="panel">
        <h2>How to play</h2>
        <p><button className="cta" onClick={startDemo}>Play the guided practice</button> <span className="muted">Free, with a coach. No energy, no rewards.</span></p>
        <ol>
          <li>Every Solana token listed on CoinGecko is a card. Rarity comes from how big it ever got and how many people watch it on CoinGecko.</li>
          <li>Build a deck of {n.DECK_SIZE} cards. Each battle draws {n.ROUNDS} stats at random and shows them all at the start.</li>
          <li>Each round, both players pick a card at the same time. The real CoinGecko values are compared: higher wins. Each card plays once.</li>
          <li>One round per match is flipped and marked ↓ lowest: the smallest value wins it. You see which one at the start.</li>
          <li>Win more rounds to win the match ({n.WIN_GEMS} Gems and a chance at a free card). Equal rounds is a draw.</li>
          <li>Trumps: bring one stablecoin to make one card's value better once (+20% means 20% higher, or 20% lower in the lowest round). It's used up.</li>
          <li>If nobody is found within {n.QUEUE_SECONDS} seconds, a Trench Bot takes the other seat.</li>
          <li>Energy: {n.ENERGY_MAX} battles, full refill every {n.ENERGY_REFILL_HOURS} hours.</li>
        </ol>
      </section>
      <section className="panel">
        <h2>The {Object.keys(rules.stats).length} stats</h2>
        <p className="muted">Values are real CoinGecko data, refreshed daily. Knowing the market is your edge. Missing data always loses the round.</p>
        <ul>{Object.entries(rules.stats).map(([k, s]) => <li key={k}><b>{s.label}</b>: {s.help}</li>)}</ul>
      </section>
    </div>
  )
}
