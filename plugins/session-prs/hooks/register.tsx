import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Pr, PrOrigin } from '../types'

const PANE = 'session-prs'
const TITLE = 'Session PRs'
const prs = atom({ plugin: 'session-prs', key: 'prs' } as const, [], {
  shape: 'prs-1',
})

const RANK: Record<PrOrigin, number> = { mentioned: 0, viewed: 1, created: 2 }
const REFRESH_MS = 5 * 60 * 1000
// Tool outputs can be megabytes; PR links past this point are not worth the regex time.
const SCAN_LIMIT = 200_000

const URL_RE = /https?:\/\/github\.com\/([\w.-]+)\/([\w.-]+)\/pull\/(\d+)/g
const API_RE = /repos\/([\w.-]+)\/([\w.-]+)\/pulls\/(\d+)/g
const GH_PR_CMD_RE = /\bgh\s+pr\s+\w+\s+(\d+)\b[^\n;&|]*?(?:--repo|-R)[\s=]+([\w.-]+)\/([\w.-]+)/g

type Found = { owner: string; repo: string; number: number }

function scan(text: string): Found[] {
  const s = text.length > SCAN_LIMIT ? text.slice(0, SCAN_LIMIT) : text
  const out: Found[] = []
  for (const re of [URL_RE, API_RE]) {
    for (const m of s.matchAll(re)) {
      out.push({ owner: m[1] ?? '', repo: m[2] ?? '', number: Number(m[3]) })
    }
  }
  for (const m of s.matchAll(GH_PR_CMD_RE)) {
    out.push({ owner: m[2] ?? '', repo: m[3] ?? '', number: Number(m[1]) })
  }
  return out
}

function statusRank(p: Pr): number {
  if (p.state === 'OPEN') return p.isDraft ? 1 : 0
  if (p.state === undefined) return 2
  return p.state === 'MERGED' ? 3 : 4
}

function urlOf(f: Found): string {
  return `https://github.com/${f.owner}/${f.repo}/pull/${f.number}`
}

async function remember($: EngineInterface, found: Found[], origin: PrOrigin) {
  if (found.length === 0) return
  const now = await $.clock.now()
  let added = false
  await update($, prs, list => {
    const next = [...list]
    for (const f of found) {
      const url = urlOf(f)
      const i = next.findIndex(p => p.url.toLowerCase() === url.toLowerCase())
      const cur = next[i]
      if (cur === undefined) {
        next.push({ ...f, url, origin, firstSeen: now })
        added = true
      } else if (RANK[origin] > RANK[cur.origin]) {
        next[i] = { ...cur, origin }
      }
    }
    return next.slice(-100)
  })
  if (added) void $.ui.open({ id: PANE, title: TITLE })
}

async function lookUp($: EngineInterface, force: boolean) {
  const now = await $.clock.now()
  const list = await read($, prs)
  const due = list.filter(
    p => force || p.checkedAt === undefined || now - p.checkedAt > REFRESH_MS,
  )
  for (const p of due) {
    let patch: Partial<Pr>
    try {
      const r = await $.process.run(
        ['gh', 'pr', 'view', p.url, '--json', 'title,state,isDraft'],
        { timeoutMs: 15_000 },
      )
      if (r.exitCode === 0) {
        const j = JSON.parse(r.stdout)
        patch = { title: j.title, state: j.state, isDraft: j.isDraft, lookupFailed: false }
      } else {
        patch = { lookupFailed: true }
      }
    } catch {
      patch = { lookupFailed: true }
    }
    await update($, prs, all =>
      all.map(one => (one.url === p.url ? { ...one, ...patch, checkedAt: now } : one)),
    )
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'prs',
      description: 'Show the PRs of this session in a side pane (/prs refresh, /prs clear, /prs close or x)',
    })
    if ((await read($, prs)).length > 0) void $.ui.open({ id: PANE, title: TITLE })
    $.clock.every(15_000, () => lookUp($, false))

    return next(e)
  })

  on('command.run', { command: 'prs' }, async ($, e) => {
    const arg = (e.args ?? '').trim()
    if (arg === 'clear') {
      await update($, prs, () => [])
      return { text: 'Session PR list cleared.' }
    }
    if (arg === 'close' || arg === 'x') {
      await $.ui.close({ id: PANE })
      return { text: 'Session PRs pane closed.' }
    }
    await $.ui.open({ id: PANE, title: TITLE })
    if (arg === 'refresh') {
      await lookUp($, true)
      return { text: 'Session PRs refreshed.' }
    }
    return { text: 'Session PRs pane opened.' }
  })

  on('prompt.submit', async ($, e, next) => {
    await remember($, scan(e.text), 'mentioned')
    return next(e)
  })

  on('turn.complete', async ($, e, next) => {
    await remember($, scan(e.answer), 'mentioned')
    return next(e)
  })

  on('tool.call', async ($, e, next) => {
    const ran = await next(e)
    const input = JSON.stringify(e)
    const output = 'text' in ran && typeof ran.text === 'string' ? ran.text : ''
    const isCreate =
      (e.tool === 'Bash' && /\bgh\s+pr\s+create\b/.test(e.command)) ||
      /create_pull_request/i.test(e.tool)
    if (isCreate && !('deny' in ran && ran.deny)) {
      await remember($, scan(output), 'created')
    }
    await remember($, scan(input + '\n' + output), 'viewed')

    return ran
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Link } = $.ui.resolve(e)
    const list = [...(await read($, prs))]
      .reverse()
      .sort((a, b) => statusRank(a) - statusRank(b))

    if (list.length === 0) {
      return (
        <Box flexDirection="column">
          <Text dimColor>No PRs in this session yet.</Text>
          <Text dimColor>PR links in prompts, answers and tool calls show up here.</Text>
        </Box>
      )
    }

    return (
      <Box flexDirection="column" gap={1}>
        {list.map(p => {
          const [label, color] = p.isDraft && p.state === 'OPEN'
            ? ['draft', 'inactive']
            : p.state === 'OPEN'
              ? ['open', 'success']
              : p.state === 'MERGED'
                ? ['merged', 'merged']
                : p.state === 'CLOSED'
                  ? ['closed', 'error']
                  : [p.lookupFailed ? '?' : '…', 'subtle']
          return (
            <Box flexDirection="column">
              <Box flexDirection="row" gap={1}>
                <Link href={p.url}>{`${p.repo}#${p.number}`}</Link>
                <Text color={color}>{label}</Text>
                <Text dimColor>{p.origin}</Text>
              </Box>
              {p.title !== undefined && <Text wrap="wrap" maxLines={2}>{p.title}</Text>}
            </Box>
          )
        })}
      </Box>
    )
  })
}
