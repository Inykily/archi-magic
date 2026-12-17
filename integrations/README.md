# Provider quota guards

The Codex guard blocks a new turn below 20% remaining. Provider adapters
must supply a recent, machine-readable provider quota snapshot. A guard does
not estimate quota from token counts. It makes no unauthenticated requests
to provider services.

## Claude Code

Claude Code uses the usage guard in `hooks/usage-guard/`. Its status line
helper records the five-hour and seven-day rate limits. Its hook asks for a
usage check and for a wrap-up near the limit. See
`hooks/usage-guard/RULES.md`. This folder has no second Claude guard.

## Codex

Codex has no adapter in `hooks/usage-guard/` yet. The optional Codex hook in
`codex/` reads the latest rate-limit event from the session transcript. It
blocks new prompts below 20% remaining and can queue one resume after the
reset. See [Codex setup and limits](codex/README.md).

## Gemini CLI

Gemini CLI has native `BeforeAgent` hooks, but the documented hook payload has
no quota or remaining-usage field. `/stats model` displays quota inside the
interactive CLI, but Google does not document a stable machine-readable
snapshot interface for hooks or a public personal-quota API. The CLI's
internal quota retrieval is not a supported adapter interface. This
repository therefore does not install a Gemini quota hook or infer remaining
quota from session token counts. See [Gemini limitations](gemini/README.md).
