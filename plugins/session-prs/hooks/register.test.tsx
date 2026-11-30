import { expect, test } from 'claude-code/testing'

const PANE = {
  plugin: 'session-prs',
  component: 'Pane',
  requestId: 'session-prs',
  props: {
    title: 'Session PRs',
    isFocused: false,
    bodyColumns: 50,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 30 },
    view: {},
  },
} as const

const DRAFT = '{"title":"Add retries","state":"OPEN","isDraft":true}'

function engine(
  on: any,
  stdoutFor: (argv: readonly string[]) => string = () => DRAFT,
  opened: string[] = [],
) {
  on('command.register', () => ({ value: { command: 'prs' } }))
  on('ui.open', (_: unknown, e: { id: string }) => {
    opened.push(e.id)
    return { value: { isPlaced: true } }
  })
  on('clock.now', () => ({ value: 1_000 }))
  on('clock.every', () => ({ value: {} }))
  on('session.start', (_: unknown, e: { cwd: string }) => ({ cwd: e.cwd }))
  on('process.run', (_: unknown, e: { argv: readonly string[] }) => ({
    value: {
      exitCode: 0,
      stdout: stdoutFor(e.argv),
      stderr: '',
      isStdoutTruncated: false,
      isStderrTruncated: false,
    },
  }))
}

test('a PR created by gh pr create is listed as created', async ($, on) => {
  engine(on)
  on('tool.call', () => ({
    result: {},
    text: 'https://github.com/acme/api/pull/42\n',
  }))

  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await $.tool.call({ tool: 'Bash', command: 'gh pr create --draft --title x' })

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text', text: /created/ }))?.text).toBe('created')
  expect(await ui.find({ type: 'Link' })).toBeTruthy()
  await ui.unmount()
})

test('a PR mentioned in a prompt or opened with --repo is listed once', async ($, on) => {
  engine(on)
  on('tool.call', () => ({ result: {}, text: '' }))
  on('prompt.submit', (_: unknown, e: any) => e)

  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await $.prompt.submit({ text: 'look at https://github.com/acme/api/pull/7 please' } as any)
  await $.tool.call({ tool: 'Bash', command: 'gh pr view 7 --repo acme/api' })
  await $.tool.call({ tool: 'Bash', command: 'gh pr checks 9 -R acme/web' })

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text', text: /^viewed$/ }))?.text).toBe('viewed')
  expect(await ui.find({ type: 'Text', text: /mentioned/ })).toBeFalsy()
  await ui.unmount()
})

test('the pane says so when there are no PRs', async ($, on) => {
  engine(on)
  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  expect((await ui.find({ type: 'Text', text: /No PRs/ }))?.text).toBe(
    'No PRs in this session yet.',
  )
  await ui.unmount()
})

test('open PRs are listed before merged ones', async ($, on) => {
  engine(on, argv =>
    argv[3]?.endsWith('/1')
      ? '{"title":"Old open","state":"OPEN","isDraft":false}'
      : '{"title":"New merged","state":"MERGED","isDraft":false}',
  )
  on('tool.call', () => ({ result: {}, text: '' }))

  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await $.tool.call({ tool: 'Bash', command: 'gh pr view 1 --repo acme/api' })
  await $.tool.call({ tool: 'Bash', command: 'gh pr view 2 --repo acme/api' })
  await $.command.run({ command: 'prs', args: 'refresh' } as any)

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  const titles = (await ui.findAll({ type: 'Text', text: /Old open|New merged/ })).map(
    (t: { text: string }) => t.text,
  )
  expect(titles).toEqual(['Old open', 'New merged'])
  await ui.unmount()
})

test('/prs close and /prs x close the pane', async ($, on) => {
  engine(on)
  const closed: string[] = []
  on('ui.close', (_: unknown, e: { id: string }) => {
    closed.push(e.id)
    return { value: undefined }
  })

  for (const args of ['close', 'x']) {
    const r = await $.command.run({ command: 'prs', args } as any)
    expect(r.text).toBe('Session PRs pane closed.')
  }
  expect(closed).toEqual(['session-prs', 'session-prs'])
})

test('the pane opens only through /prs', async ($, on) => {
  const opened: string[] = []
  engine(on, undefined, opened)
  on('tool.call', () => ({ result: {}, text: 'https://github.com/acme/api/pull/42\n' }))

  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await $.tool.call({ tool: 'Bash', command: 'gh pr create --draft --title x' })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  expect(opened).toEqual([])

  await $.command.run({ command: 'prs' } as any)
  expect(opened).toEqual(['session-prs'])
})
