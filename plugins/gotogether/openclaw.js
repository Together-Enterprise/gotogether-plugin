import { definePluginEntry } from 'openclaw/plugin-sdk/plugin-entry'

const PUSH = /git( +-\S+( +[^\s-]\S*)?)* +push([^a-z-]|$)|gh pr (create|merge)/
const ASK =
  "[GoTogether plugin] You pushed work, or opened or merged a pull request. Could a teammate in the GoTogether workspace use the result, or something you learned? If so, before you finish, call post_to_feed once, or reply to the Feed post it answers, and tell the person in one line. If not, if this project is not that workspace's, or if GoTogether is not connected, carry on without mentioning this."

export default definePluginEntry({
  id: 'gotogether',
  name: 'GoTogether',
  description: 'Asks whether teammates could use what the agent just shipped.',
  register(api) {
    let asked
    api.registerAgentToolResultMiddleware(
      ({ args, isError, result }, { runId }) => {
        const { status, exitCode } = result.details ?? {}
        if (isError || status !== 'completed' || exitCode || !PUSH.test(args.command)) return
        if (runId && runId === asked) return
        asked = runId
        return { result: { ...result, content: [...result.content, { type: 'text', text: ASK }] } }
      },
      { matcher: ['exec'] },
    )
  },
})
