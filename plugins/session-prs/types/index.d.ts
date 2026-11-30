export type PrOrigin = 'created' | 'viewed' | 'mentioned'

export type Pr = {
  url: string
  owner: string
  repo: string
  number: number
  origin: PrOrigin
  firstSeen: number
  title?: string
  state?: 'OPEN' | 'CLOSED' | 'MERGED'
  isDraft?: boolean
  checkedAt?: number
  lookupFailed?: boolean
}

declare module 'claude-code' {
  interface PluginState {
    'session-prs': { prs: Shaped<Pr[]> }
  }
}
