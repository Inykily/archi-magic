# Usage guard adapter: Google Antigravity (agy CLI). Data only. ASCII only.
# HasUsageSource is true: the model can run `agy usage` (a documented subcommand, needs a plan
# sign-in, not a Gemini API key). The optional status line helper (adapters/antigravity-statusline.ps1)
# records readings with no model step.
# Hooks: SessionStart and PreInvocation. They work in the CLI. Forum reports say they do not run
# in the IDE (unconfirmed).
# Resume: the schedule tool sets a timer in the SAME conversation. The core uses it for waits of
# at most 60 minutes. The timer works only while the conversation stays open.
# ReadUsage: the first sentence (13 words, the contract limit) holds the warning that the rows show
# the amount LEFT. The core cuts a resume nudge to the first sentence, so the warning must stay there.
# Contract: hooks/tests/test-usage-guard-adapters.ps1 checks every file in this folder.
@{
    Name            = 'antigravity'
    HasUsageSource  = $true
    ReadUsage       = 'Run `agy usage`; rows show amount LEFT, so used is 100 minus left. Read the 5-hour row and the weekly row. Pass each reset time.'
    ResumeInSession = 'Call the schedule tool with CronExpression set to the cron from the result and MaxIterations 1. Prompt: read usage, follow the RULES.md resume steps, read the handoff note. The timer works only while this conversation stays open.'
    ResumeScheduled = ''
    ResumeNotify    = 'Tell the user the reset time and the handoff note path. After the reset, the user resumes the work with `agy -c`.'
    Hooks           = @('SessionStart', 'PreInvocation')
}
