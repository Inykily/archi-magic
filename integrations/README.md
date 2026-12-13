# Provider quota guards

The shared quota policy blocks a new turn below 20% remaining. Provider
adapters must supply a recent, machine-readable provider quota snapshot. The
guard does not estimate quota from token counts or make unauthenticated
requests to provider services.

## Claude Code

Claude Code exposes plan rate limits to its status line and supports a native
`UserPromptSubmit` blocking hook. The optional adapter joins those two native
interfaces: its status line script stores the latest five-hour and seven-day
remaining percentage for that session; its prompt hook reads only a recent
snapshot. See [Claude setup and limits](claude/README.md).

Run the installer only after reviewing the script. It safely merges the user
settings file and preserves unrelated hooks. It adds a status line only when no
status line already exists. If a custom status line exists, the installer
preserves it and documents how to call the snapshot helper from that script.
Claude workspace trust still applies to command hooks.

## Gemini CLI

Gemini CLI has native `BeforeAgent` hooks, but the documented hook payload has
no quota or remaining-usage field. `/stats model` displays quota inside the
interactive CLI, but Google does not document a stable machine-readable
snapshot interface for hooks or a public personal-quota API. The CLI's
internal quota retrieval is not a supported adapter interface. This
repository therefore does not install a Gemini quota hook or infer remaining
quota from session token counts. See [Gemini limitations](gemini/README.md).
