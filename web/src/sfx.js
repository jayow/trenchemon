// Battle sound effects, made in the browser with Web Audio (no sound files).
let ctx = null
let muted = localStorage.getItem('muted') === '1'

export const isMuted = () => muted
export function setMuted(m) {
  muted = m
  localStorage.setItem('muted', m ? '1' : '0')
}

// Browsers only allow audio after a tap or click, so the first call from a click unlocks it.
function ac() {
  if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)()
  if (ctx.state === 'suspended') ctx.resume()
  return ctx
}

function out(vol, at, dur) {
  const c = ac()
  const g = c.createGain()
  g.gain.setValueAtTime(0.0001, at)
  g.gain.exponentialRampToValueAtTime(vol, at + 0.01)
  g.gain.exponentialRampToValueAtTime(0.0001, at + dur)
  g.connect(c.destination)
  return g
}

function tone(type, f0, f1, dur, vol, delay = 0) {
  const c = ac()
  const at = c.currentTime + delay
  const o = c.createOscillator()
  o.type = type
  o.frequency.setValueAtTime(f0, at)
  o.frequency.exponentialRampToValueAtTime(f1, at + dur)
  o.connect(out(vol, at, dur))
  o.start(at)
  o.stop(at + dur + 0.05)
}

function noise(dur, vol, filter, f0, f1, delay = 0) {
  const c = ac()
  const at = c.currentTime + delay
  const buf = c.createBuffer(1, Math.ceil(c.sampleRate * dur), c.sampleRate)
  const d = buf.getChannelData(0)
  for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1
  const src = c.createBufferSource()
  src.buffer = buf
  const f = c.createBiquadFilter()
  f.type = filter
  f.frequency.setValueAtTime(f0, at)
  f.frequency.exponentialRampToValueAtTime(f1, at + dur)
  src.connect(f)
  f.connect(out(vol, at, dur))
  src.start(at)
}

const play = (fn) => (...a) => { if (!muted) try { fn(...a) } catch { /* audio not available */ } }

export const sfx = {
  select: play(() => tone('square', 660, 990, 0.08, 0.08)),
  tear: play(() => noise(0.06, 0.28, 'highpass', 2200 + Math.random() * 1500, 5000)),
  rip: play(() => { for (let i = 0; i < 9; i++) noise(0.05, 0.3, 'highpass', 1800 + i * 300, 4500, i * 0.045); noise(0.4, 0.2, 'bandpass', 600, 3500) }),
  whoosh: play(() => noise(0.35, 0.35, 'bandpass', 400, 2400)),
  flip: play(() => { noise(0.05, 0.3, 'highpass', 2500, 4000); noise(0.05, 0.25, 'highpass', 2500, 4000, 0.07) }),
  tick: play(() => tone('square', 1300, 1250, 0.025, 0.03)),
  jab: play(() => { tone('sine', 220, 70, 0.15, 0.5); noise(0.08, 0.35, 'lowpass', 3000, 600) }),
  hit: play(() => { tone('sine', 160, 38, 0.3, 0.9); noise(0.18, 0.5, 'lowpass', 2200, 300) }),
  crumble: play(() => { for (let i = 0; i < 7; i++) noise(0.12, 0.25, 'lowpass', 900, 200, i * 0.07 + Math.random() * 0.03) }),
  clank: play(() => { tone('triangle', 620, 600, 0.25, 0.25); tone('triangle', 930, 900, 0.25, 0.18, 0.02) }),
  charge: play(() => { tone('sawtooth', 110, 440, 0.5, 0.06); noise(0.5, 0.12, 'bandpass', 300, 1800) }),
  gong: play(() => { tone('triangle', 220, 200, 0.9, 0.35); tone('sine', 440, 430, 0.6, 0.15) }),
  dig: play(() => { noise(0.2, 0.4, 'bandpass', 300, 1200); tone('sawtooth', 220, 440, 0.18, 0.12) }),
  vs: play(() => { noise(0.4, 0.3, 'bandpass', 300, 3000); tone('sine', 120, 40, 0.5, 0.9, 0.35); noise(0.25, 0.4, 'lowpass', 1800, 200, 0.35) }),
  win: play(() => [523, 659, 784, 1047].forEach((f, i) => tone('square', f, f, i === 3 ? 0.5 : 0.13, 0.12, i * 0.12))),
  lose: play(() => [392, 330, 262, 196].forEach((f, i) => tone('sawtooth', f, f * 0.97, i === 3 ? 0.6 : 0.16, 0.1, i * 0.16))),
  ko: play(() => { tone('sine', 90, 30, 0.8, 1); noise(0.5, 0.5, 'lowpass', 1500, 100) }),
}
