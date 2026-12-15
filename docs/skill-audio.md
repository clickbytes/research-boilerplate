# Optional milestone audio

The lab-research skill can announce meaningful milestones with a local speech
backend. It is optional, requires no installation or network access, and does
not determine whether research made progress. Announce only a verified event,
such as “80 of 100 trials completed”; never derive progress from elapsed time.

Run `.agents/skills/lab-research/scripts/notify.py "Milestone text"`. On
Windows it uses the built-in PowerShell `System.Speech` synthesizer. On Linux,
configure an existing local speech command with `LAB_RESEARCH_NOTIFY_COMMAND`.
The command is split into arguments; `{message}` is replaced with the event
text. For example, configure an already available speech program and include
`{message}` in its arguments. The notifier never installs a backend.

Set `LAB_RESEARCH_NOTIFY_MUTE=1` to mute all announcements or pass `--mute` to
skip one. Successful events are remembered in
`~/.lab-research-notified.json` (override with `LAB_RESEARCH_NOTIFY_STATE`), so
the same event is not spoken twice. Missing or failing backends are silently
skipped; research work continues normally.

The fake-backend tests cover muted events, duplicate events, absent backend,
and an 80-of-100 event without making any claim that a trial outcome is good or
that 80% completion implies scientific progress.
