import React from 'react'
import { createRoot } from 'react-dom/client'
import { PrivyProvider, useLinkAccount, usePrivy } from '@privy-io/react-auth'
import { toSolanaWalletConnectors } from '@privy-io/react-auth/solana'
import App from './App.jsx'
import { setAuth } from './api.js'
import './styles.css'

const PRIVY_APP_ID = import.meta.env.VITE_PRIVY_APP_ID

function PrivyGate() {
  const { ready, authenticated, login, logout, getAccessToken, user } = usePrivy()
  const [xLinks, setXLinks] = React.useState(0) // bumps after X is linked, so the game reads it from the server
  const { linkTwitter } = useLinkAccount({ onSuccess: ({ linkMethod }) => linkMethod === 'twitter' && setXLinks((n) => n + 1) })
  if (authenticated) setAuth(getAccessToken, null)
  return <App ready={ready} authed={authenticated} login={login} logout={logout}
    x={{ link: linkTwitter, linked: !!user?.twitter, links: xLinks }} />
}

// Local testing without Privy: the server must run with DEV_LOGIN=1.
function DevGate() {
  const [wallet, setWallet] = React.useState(() => localStorage.getItem('devWallet'))
  if (wallet) setAuth(async () => null, wallet)
  const login = () => {
    const w = prompt('Dev login: any Solana address', 'DevWa11et' + Math.random().toString(36).slice(2, 12) + '1111111111111111111')
    if (w) { localStorage.setItem('devWallet', w); setWallet(w) }
  }
  const logout = () => { localStorage.removeItem('devWallet'); setWallet(null) }
  return <App ready authed={!!wallet} login={login} logout={logout} dev />
}

createRoot(document.getElementById('root')).render(
  PRIVY_APP_ID ? (
    <PrivyProvider
      appId={PRIVY_APP_ID}
      config={{
        loginMethods: ['wallet', 'email', 'twitter'],
        appearance: { theme: 'dark', walletChainType: 'solana-only', accentColor: '#c6ff3d' },
        externalWallets: { solana: { connectors: toSolanaWalletConnectors() } },
        embeddedWallets: { solana: { createOnLogin: 'users-without-wallets' } },
      }}
    >
      <PrivyGate />
    </PrivyProvider>
  ) : (
    <DevGate />
  ),
)
