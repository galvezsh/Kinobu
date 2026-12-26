<!-- Managed by Kinobu: rewritten on every run and update. Do not edit it, changes are lost: add your own skills next to this one. -->
# Specs: what to build, written before the code

In this guide: How much to write · Which model for what · The files (`spec.md`, `plan.md`, `tasks.md`) · Ready to build? ·
Versions and docs · The loop · Apps with an AI model inside.

Code built from a loose request is guesswork, and a chat ends or gets summarised. A written spec
gives you the user's intent, small tasks that can each be checked, and a way for a new
conversation, or a lighter model, to carry on from the files alone.

**Precise before short.** The measure is not length: someone who never saw the conversation must be
able to build it without asking or guessing. Write all that needs and nothing else. What a short spec
leaves open comes back as a bug.

## How much to write

| Change | What to write |
|---|---|
| A typo, a small fix, a one-file script | The acceptance criteria in the conversation, then the user's yes |
| A feature | `spec.md` and `tasks.md`; `plan.md` only if it adds modules, data or dependencies |
| A new app, a large feature, a change of architecture | All three; a part that does not fit in a few lines of `plan.md` gets its own file (`<part>.md`: what it does, case by case) |

When the user brings their own spec, plan or format, keep it: fill only the gaps it leaves and
never reword what they wrote.

## Which model for what

Thinking and building do not need the same effort: a hole costs one line in the spec and an
afternoon in the code. Claude Code's commands (another agent: its nearest equivalent):

| Stage | Setup |
|---|---|
| Spec, plan, tasks, and the review at the end | `/model opus`, then `/effort xhigh` |
| Building the tasks | `/model opus`, then `/effort medium`; or `/model sonnet`, then `/effort high` |
| Building a task marked `[high]` | `/model opus`, then `/effort high` |

- It is advice for a new app or a large feature, never a condition: one line before writing the
  spec and one when it is ready to build. You cannot change your own model: the user types the
  commands. If they would rather not, go on with what there is and do not bring it up again.
- `/model fable` is for the hardest and longest jobs, when the user has it and says so: it costs more than `opus`.
- The whole build at `high` is a good choice too when the user has usage to spare, or leaves it
  working alone and some task is marked. Not at `xhigh`: it costs more and tends to add what the
  spec does not ask for. Never `max`: it costs much more and gives little.
- Give both commands each time, in that order: each model remembers its last effort.
- Only the effort changes and the conversation is short: go on in it. The model changes or the
  conversation is long: a new one, because a change of model reads all of it again. Once
  `CONTEXT.md` names the active spec and the next task, give the user the exact lines: `/clear`,
  the two commands, and "continue with the next task" in their language.

## The files

One folder per feature, `specs/NNN-short-name/` (`001-login`), kept in git, in English like
`CONTEXT.md`. Lists and tables, no prose. Code only where the exact text matters: names, signatures,
data shapes, commands, messages.

`spec.md`, what and why, with no technology in it:

```markdown
# <Feature>
Status: draft | approved | done
## Goal
Who needs it and why, in one or two lines.
## User stories
- As <someone>, I want <action>, so that <benefit>.
## Acceptance criteria
- AC1: When <trigger>, the app <response>.
- AC2: If <unwanted case>, the app <response>.
## Out of scope
## Decisions
- D1: <what was chosen>, because <why>; not <what was discarded>.
## Open questions
```

Each criterion is one behaviour that a test or a command can show; a criterion nobody can check
is rewritten. For each action, go through the cases that get forgotten and write the ones that can
happen: nothing there yet, wrong input, done twice, stopped halfway, no network or permission,
data from an earlier version. An open question is asked to the user, never answered by guessing.

`plan.md`, how: the architecture (or a pointer to `AGENTS.md`), the modules and files it
touches, the data, the interfaces (commands, endpoints, screens, function signatures), each new
dependency and why, the risks, and "Versions and docs" (below). Decisions that last go to
`AGENTS.md` too.

`tasks.md`, the steps in order:

```markdown
- [ ] T1: <one change> (AC1, AC2)
  - Files: <the ones it creates or changes>
  - Does: <names and signatures; what goes in and comes out; each unwanted case and its result>
  - Like: <a file here that already does something similar>, if there is one
  - Check: <test or command> → <what it must show>
```

A task is done in one go, leaves the program working, names the criteria it meets and how it is
checked. Its tests come with it, not at the end. No decision is left for whoever builds it.

`[high]`, at the end of its first line, goes only on a task where a mistake is costly or hard to see: security and permissions,
what runs as root, data that can be lost, money, things that happen at the same time. The rest
carry no mark. Put the marked ones together when the order allows it.

## Ready to build?

Before asking for the user's yes, read the files as if you had not been in the conversation:

- Every criterion has a task and a check, and no open question is left.
- No word hides a decision: "etc.", "if needed", "properly", "handle errors", "similar to".
- Every name, path, command, format and API it relies on was checked live or in its official docs.
- The files agree with each other: the same names, no task against a decision.

For a new app or a large feature, ask the user one question before their yes, and wait for the
answer: do they want another agent, which has not seen the conversation, to look for holes in the
spec (recommended), the `@APP_ID@-council` skill to debate whether it is a good idea, both or
neither? Never skip the question, and start neither without a yes. For the holes, give a subagent
the folder and nothing else: "list every question you would need answered, and every contradiction,
before building this". Its questions are the holes: close them.

## Versions and docs

Before planning code against a language, library or framework, bring what you know up to date:

1. The version installed in the project: `python3 --version`, `uv pip show NAME`, `npm ls NAME`,
   `NAME --version`. For a new dependency, the latest stable release.
2. Its official docs: find the page with WebSearch if needed; try the site's `/llms.txt` first.
3. Read them with WebFetch (or its `web-fetch` subagent, when you have no such tool) and a precise question, for example "the API for <task> in version
   <X>, and what changed or was deprecated since <Y>": WebFetch returns the answer, not the page.
   Official sources only (the project's site, its repository and changelog).
4. Note the result in `plan.md` under "Versions and docs": each version, the few API facts the
   tasks rely on, the links. It is done once per feature and again only when a dependency is
   added or upgraded; a later conversation reads it instead of fetching again.
5. A page that cannot be read: use the installed package's own docs or source, and say what
   could not be checked.

## The loop

1. **Think.** In a project that has code, look first for what already does this or part of it, and
   for all that uses what will change: the plan reuses it, or says why not. Ask until no open
   question is left, then write `spec.md`, `plan.md` and `tasks.md` and pass "Ready to build?". For a
   new app, the architecture goes into `AGENTS.md`.
2. **Agree.** Tell the user in their language and plain words what the app will and will not do,
   and wait for their yes: `Status: approved`. Commit it.
3. **Build, stop at a hole, review.** Those rules are in [SKILL.md](SKILL.md), "Building an approved
   spec": whoever builds has that file loaded, and not this one.

## Apps with an AI model inside

The spec also says what the model may do (its tools), what it must never do, what waits for the
user's approval, its limits (cost, time, steps) and the data it sees. Add `evals.md` or a test
file: example inputs, each with the expected answer or the rule it must follow. Run them after
every change to the prompts, the tools or the model.
