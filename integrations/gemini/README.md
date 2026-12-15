# Gemini CLI quota guard status

Gemini CLI has a native `BeforeAgent` hook that can deny a submitted turn. The
current documented hook input contains a session ID, transcript path, working
directory, event name, timestamp, and prompt. It has no remaining-quota field.

Google documents `/stats model` as the interactive way to inspect token usage
and quota information. It does not document a stable machine-readable quota
snapshot for hooks or a public account-quota endpoint. The quota service in the
CLI implementation is internal. A local request counter would miss other CLI
sessions, IDE use, and other products sharing the account quota.

This repository therefore does not install a Gemini hook that guesses at the
20% threshold. The shared policy can accept a normalized
`quota_snapshot.remaining_percent` and `quota_snapshot.reset_at` from a future
documented adapter, but Gemini's native hook currently does not provide that
data. The existing CLI hook configuration remains unchanged.

References:

- [Gemini CLI hook reference](https://github.com/google-gemini/gemini-cli/blob/main/docs/hooks/reference.md)
- [Gemini CLI quotas and pricing](https://github.com/google-gemini/gemini-cli/blob/main/docs/resources/quota-and-pricing.md)
- [Gemini CLI FAQ](https://github.com/google-gemini/gemini-cli/blob/main/docs/resources/faq.md)
