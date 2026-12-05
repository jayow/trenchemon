import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, socketUrl, rawLabel } from './api.js'

const TABS = ['Home', 'Collection', 'Battle', 'Shop', 'Quests', 'Ranks', 'Profile', 'Fair', 'How to play']
const TIER_LABEL = { legendary: 'Legendary', epic: 'Epic', rare: 'Rare', uncommon: 'Uncommon', common: 'Common' }

export default function App({ ready, authed, login, logout, dev }) {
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

  const run = (fn) => async (...a) => {
    setErr('')
    try { await fn(...a) } catch (e) { setErr(e.message) }
    refresh()
  }
  const startDemo = () => { setDemo(true); setTab('Battle') }
  const ctx = { me, rules, refresh, run, setReveal, setTab, startDemo }

  if (!ready) return <div className="splash">Loading…</div>
  if (!authed) return <Landing login={login} rules={rules} dev={dev} />

  return (
    <div className="app">
      <header className="top">
        <div className="brand" onClick={() => setTab('Home')}><span className="logo">◆</span> Trenchemon</div>
        {me && (
          <div className="meters">
            <span className="pill gem" title="Gems">💎 {me.gems}</span>
            <span className="pill" title="Energy">⚡ {me.energy.energy}/{me.energy.max}</span>
            <span className="pill" title="Streak">🔥 {me.streak}</span>
          </div>
        )}
        <button className="ghost" onClick={logout}>Log out</button>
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
        <div className="logo big">◆</div>
        <h1>Trenchemon</h1>
        <p className="tag">Battle Card Game: Gotta Pump 'em all</p>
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

export function Card({ card, rules, focus, onClick, selected, dim, small, highlight, coach }) {
  if (!card) return null
  const stats = rules ? Object.keys(rules.stats) : []
  const glow = card.pulled_tier && card.tier && card.pulled_tier !== card.tier
  return (
    <div className={`card tier-${card.tier} ${small ? 'small' : ''} ${selected ? 'sel' : ''} ${coach ? 'coach' : ''} ${dim ? 'dim' : ''} ${onClick ? 'click' : ''}`} onClick={onClick}>
      {coach && <div className="badge coach-badge">Coach pick</div>}
      <div className="card-top">
        <span className="tier">{TIER_LABEL[card.tier]}</span>
        {card.mint_no && <span className="mint">#{card.mint_no}</span>}
      </div>
      <img src={card.image} alt="" loading="lazy" />
      <div className="sym">{card.symbol}</div>
      {!small && <div className="name">{card.name}</div>}
      {card.delisted && <div className="badge red">Delisted</div>}
      {glow && <div className="badge">Pulled as {TIER_LABEL[card.pulled_tier]}</div>}
      {focus && card.raw && (
        <div className="focus">
          <b className={card.raw[focus] == null ? 'nodata' : ''}>{rawLabel(focus, card.raw[focus])}</b>
          <span>{rules?.stats[focus]?.label}</span>
        </div>
      )}
      {!small && !focus && card.raw && (
        <div className="vals">
          {stats.map((s) => (
            <div key={s} className={`val ${highlight?.includes(s) ? 'hl' : ''}`} title={rules.stats[s].help}>
              <span>{rules.stats[s].label}</span>
              <em className={card.raw[s] == null ? 'nodata' : ''}>{rawLabel(s, card.raw[s])}</em>
            </div>
          ))}
        </div>
      )}
      {!small && card.traits?.length > 0 && <div className="traits">{card.traits.slice(0, 3).map((t) => <span key={t}>{t}</span>)}</div>}
    </div>
  )
}

function Reveal({ title, cards, rules, onClose }) {
  const [shown, setShown] = useState(0)
  useEffect(() => {
    if (shown < cards.length) { const t = setTimeout(() => setShown(shown + 1), 450); return () => clearTimeout(t) }
  }, [shown, cards.length])
  return (
    <div className="modal" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()}>
        <h2>{title}</h2>
        <div className="grid">
          {cards.map((c, i) => i < shown ? <Card key={c.uid} card={c} rules={rules} /> : <div key={c.uid} className="card back" />)}
        </div>
        <button className="cta" onClick={onClose}>Nice</button>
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

function Battle({ me, rules, refresh, demo, setDemo }) {
  const cards = useCollection([])
  const [deck, setDeck] = useState([])
  const [trump, setTrump] = useState('')
  const [phase, setPhase] = useState('build') // build | queued | match | end
  const [state, setState] = useState(null)
  const [last, setLast] = useState(null)
  const [rewards, setRewards] = useState(null)
  const [emote, setEmote] = useState(null)
  const [useTrump, setUseTrump] = useState(false)
  const [error, setError] = useState('')
  const [clock, setClock] = useState(0)
  const ws = useRef(null)

  useEffect(() => {
    let alive = true
    socketUrl().then((url) => {
      if (!alive) return
      const s = new WebSocket(url)
      ws.current = s
      s.onopen = () => { if (demo) { setDemo(false); s.send(JSON.stringify({ type: 'demo' })) } }
      s.onmessage = (ev) => {
        const msg = JSON.parse(ev.data)
        if (msg.type === 'queued') setPhase('queued')
        if (msg.type === 'match') { setState(msg.state); setPhase('match'); setLast(null); setClock(Date.now()) }
        if (msg.type === 'picked') setState(msg.state)
        if (msg.type === 'round') { setState(msg.state); setLast(msg.result); setUseTrump(false); setClock(Date.now() + 2500) }
        if (msg.type === 'end') { setState(msg.state); setRewards(msg.rewards); setPhase('end'); refresh() }
        if (msg.type === 'emote') { setEmote(msg); setTimeout(() => setEmote(null), 2500) }
        if (msg.type === 'error') { setError(msg.error); setPhase((p) => (p === 'queued' ? 'build' : p)) }
      }
    })
    return () => { alive = false; ws.current?.close() }
  }, [])

  const send = (m) => ws.current?.readyState === 1 && ws.current.send(JSON.stringify(m))
  const playable = (cards || []).filter((c) => !c.delisted)
  const toggle = (uid) => setDeck((d) => d.includes(uid) ? d.filter((x) => x !== uid) : d.length < 5 ? [...d, uid] : d)
  const autoDeck = () => setDeck([...playable].sort((a, b) => TIER_RANK[a.tier] - TIER_RANK[b.tier] || b.uid - a.uid).slice(0, 5).map((c) => c.uid))

  if (!cards || !rules) return <p className="muted">Loading…</p>

  if (phase === 'build' || phase === 'queued') {
    return (
      <div>
        <div className="row">
          <h2>Build your deck ({deck.length}/5)</h2>
          <button className="ghost" onClick={autoDeck} title="Picks your 5 rarest cards">Auto pick</button>
          <button className="ghost" onClick={() => send({ type: 'demo' })} title="Free match with a coach. No energy, no rewards.">Guided practice</button>
          {me.stables.length > 0 && (
            <select value={trump} onChange={(e) => setTrump(e.target.value)} title="Stablecoin trump: boosts one card once, then it's used up">
              <option value="">No trump</option>
              {me.stables.map((s) => <option key={s.coin_id} value={s.coin_id}>{s.symbol.toUpperCase()} +{rules.trump[s.tier].boost * 100}% (x{s.qty})</option>)}
            </select>
          )}
          <button className="cta" disabled={deck.length !== 5 || phase === 'queued' || me.energy.energy < 1}
            onClick={() => { setError(''); setRewards(null); send({ type: 'queue', deck, trump: trump || null }) }}>
            {phase === 'queued' ? 'Finding opponent…' : me.energy.energy < 1 ? 'No energy' : 'Battle (1 ⚡)'}
          </button>
        </div>
        {!me.tutorial_done && <p className="note">First match is a practice round against an easy bot.</p>}
        {error && <div className="error">{error}</div>}
        {playable.length < 5 && <p className="muted">You need at least 5 playable cards. Open a pack first.</p>}
        <div className="grid">{playable.map((c) => <Card key={c.uid} card={c} rules={rules} selected={deck.includes(c.uid)} onClick={() => toggle(c.uid)} />)}</div>
      </div>
    )
  }

  const st = state
  const stat = st.stats[Math.min(st.round, st.stats.length - 1)]
  const low = st.round === st.low_round && !st.finished
  const mine = st.me.hand
  const iPicked = st.waiting_for_opponent
  return (
    <div className="arena">
      <div className="scorebar">
        <span>You <b>{st.score[st.you]}</b></span>
        <div className="stats">
          {st.stats.map((s, i) => <span key={s} className={`chip ${i === st.round && !st.finished ? 'now' : ''} ${i < st.round ? 'done' : ''} ${i === st.low_round ? 'low' : ''}`} title={i === st.low_round ? 'Lowest value wins this round' : 'Highest value wins'}>{i + 1}. {rules.stats[s].label}{i === st.low_round ? ' ↓ lowest' : ''}</span>)}
        </div>
        <span><b>{st.score[1 - st.you]}</b> {st.opponent.name}</span>
      </div>
      {emote && <div className="emote">{emote.by === st.you ? 'You' : st.opponent.name}: {emote.text}</div>}
      {st.opponent.deck && (
        <div className="opp">
          {st.opponent.deck.map((c) => <Card key={c.uid} card={c} rules={rules} small focus={stat} dim={st.opponent.played.includes(c.uid)} />)}
        </div>
      )}
      {last && (
        <div className="flip">
          <h3>Round {last.round}: {rules.stats[last.stat].label}{last.low ? ' (lowest wins)' : ''}</h3>
          <div className="vs">
            <Flip c={last.cards[st.you]} win={last.winner === st.you} stat={last.stat} low={last.low} />
            <span>vs</span>
            <Flip c={last.cards[1 - st.you]} win={last.winner === 1 - st.you} stat={last.stat} low={last.low} />
          </div>
          <p>{last.winner === null ? 'Tie: nobody wins the round' : last.winner === st.you ? 'You win the round' : 'They win the round'}</p>
        </div>
      )}
      {phase === 'end' ? (
        <div className="panel center">
          <h2>{st.winner === 'you' ? 'You win!' : st.winner === 'draw' ? 'Draw: nobody wins' : 'You lose'}</h2>
          {st.demo && <p>Practice done. Now build your own deck of 5 and play for real: wins pay {rules.numbers.WIN_GEMS} Gems and a chance at a free card.</p>}
          {rewards?.gems && <p>+{rewards.gems} 💎</p>}
          {rewards?.card && <><p>Card drop!</p><Card card={rewards.card} rules={rules} /></>}
          <button className="cta" onClick={() => { if (st.demo) localStorage.setItem('demoDone', '1'); setPhase('build'); setState(null); setLast(null) }}>{st.demo ? 'Build my deck' : 'Play again'}</button>
        </div>
      ) : (
        <>
          <div className="row">
            <h3>Round {st.round + 1}: {low ? <>play your <span className="lowword">LOWEST</span></> : 'play your best'} {rules.stats[stat].label} card</h3>
            <Timer key={st.round} start={clock} seconds={st.demo ? rules.numbers.DEMO_PICK_SECONDS : rules.numbers.PICK_SECONDS} />
            {st.me.trump && !st.me.trump_used && (
              <label className="toggle"><input type="checkbox" checked={useTrump} onChange={(e) => setUseTrump(e.target.checked)} /> Trump {st.me.trump.symbol} {low ? '−' : '+'}{st.me.trump.boost * 100}%</label>
            )}
            <button className="ghost" onClick={() => send({ type: 'leave' })}>{st.demo ? 'Quit practice' : 'Leave (counts as a loss)'}</button>
          </div>
          {low && <div className="warn">↓ Lowest wins this round: the smallest {rules.stats[stat].label} value takes it. Missing data still loses.</div>}
          {st.demo && st.coach && !iPicked && <Coach st={st} rules={rules} />}
          <p className="muted small">{rules.stats[stat].help}. {iPicked ? 'Waiting for opponent…' : 'Pick a card.'}</p>
          <div className="grid hand">
            {mine.map((c) => <Card key={c.uid} card={c} rules={rules} focus={stat} coach={st.demo && !iPicked && c.uid === st.coach} onClick={iPicked ? undefined : () => send({ type: 'pick', uid: c.uid, trump: useTrump })} />)}
          </div>
          <Emotes me={me} rules={rules} send={send} />
        </>
      )}
    </div>
  )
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

function Flip({ c, win, stat, low }) {
  return (
    <div className={`flipcard ${win ? 'win' : ''}`}>
      <img src={c.image} alt="" />
      <b>{c.symbol}</b>
      <div className={`big ${c.value == null ? 'nodata' : ''}`}>{rawLabel(stat, c.value)}</div>
      {c.trump && <small>was {rawLabel(stat, c.raw)} · {c.trump} {low ? '−' : '+'}{c.boost * 100}%</small>}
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

function Profile({ me, rules, run }) {
  const link = `${location.origin}/?ref=${me.ref_code}`
  const equip = (slot, item) => run(async () => api('/equip', { slot, item }))
  const owned = me.cosmetics.filter((k) => !rules?.emotes[k])
  return (
    <div className={`profile banner-${me.equipped.banner || 'none'}`}>
      <section className={`panel frame-${me.equipped.frame || 'none'}`}>
        <h2>{me.name}</h2>
        {me.equipped.title && <p className="title">{rules?.titles[me.equipped.title]?.name}</p>}
        <p className="muted small">{me.wallet}</p>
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
