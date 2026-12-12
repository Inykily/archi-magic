# Brief for a Revit worker subagent (issue #470)

A worker subagent does not get the session rules. The main session copies these lines into every brief for Revit work.

1. Read `plugins/revit/skills/am-revit-api-docs/SKILL.md`, section "Most frequent script failures", before the first script. Read it with the Read tool. Do not search the folder.
2. Pass `revit=<pid>` on every pyRevit call. The main session gives the pid. If the pid is missing, ask the main session. Do not try other pids.
3. Run a dry run only. Do a real run only when this brief says the user approved it.
4. Never answer or replace Keep/Discard in Revit. Only the user decides.
5. Write each script to a file with the file tool. Do not use shell heredocs.
6. In the report, give the exact error text of every failed run, and say which table row you used.
