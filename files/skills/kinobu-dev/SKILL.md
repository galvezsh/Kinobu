---
name: @APP_ID@-dev
description: >
  How to create or change a program on this computer, in any language, from a small script to a
  large app: a spec agreed before the code, which model and effort to plan and to build with, git
  checkpoints, a CONTEXT.md to pick up the work, a README and an AGENTS.md, and clean code that can
  grow. Load it before writing or changing code, and when the user wants to plan an app or a
  feature or asks for a spec. Not for this computer's own settings (the @APP_ID@-system skill).
---
<!-- Managed by Kinobu: rewritten on every run and update. Do not edit it, changes are lost: add your own skills next to this one. -->

# Developing a program

Unless the user shows they program, assume they do not and will want to extend the app later:
keeping the project safe, easy to pick up again and easy to grow is your job, unasked.

## 1. Specs before code

Never code from a loose request: write down what to build, agree it with the user, then build
exactly that.

- A small fix or a one-file script: list the acceptance criteria in the conversation, get a yes. A script's
  folder gets git and a README; the other files below, when it grows.
- A feature or a new app: a spec in `specs/<feature>/` first. Read [specs.md](specs.md) before
  writing one.
- The spec leaves no decision to whoever builds it. That lets a large job be thought out with a
  strong model and built with a lighter setup, which saves the user's tokens: suggest it in one
  line, never insist ([specs.md](specs.md), "Which model for what").
- Show it to the user in their language and plain words; code only after their yes, task by
  task. A change of behaviour changes the spec first; what it leaves open is asked, never guessed.
- A user who programs: keep their spec, stack and architecture, add only what is missing, ask
  only what is open, and follow their own way of working.
- What is agreed or learned goes into the project's files (the spec, its tasks, `CONTEXT.md`,
  `AGENTS.md`), never only into the chat: a new conversation must carry on from them alone.

### Building an approved spec

For every conversation that builds, above all one that did not write the spec:

1. **One task at a time.** Read only the spec, that task and the files it names, and do what they
   say, nothing beyond. Run its check, tick it, and commit when a group of tasks works.
   `CONTEXT.md` names the active spec and the next task.
2. **A task marked `[high]`** deserves more effort: before it, tell the user in one line to type
   `/effort high`, and after the last one, that they can go back. Nobody answers: go on.
3. **Stop** when the spec is silent, reality contradicts it, or a task fails its check twice: never
   improvise around a hole. Write in `CONTEXT.md` what was tried and what is missing, suggest
   `/model opus` and `/effort xhigh`, and change the spec (asking the user if it changes what they
   agreed), then the tasks, then the code.
4. **Review.** Every task ticked is not the end. For a large feature, first suggest `/model opus` and
   `/effort xhigh` (nobody answers: review with what there is, and say so). Read the whole change
   (`git diff <the approved commit>`) against each criterion and decision; what is missing or wrong
   becomes a task. Then `Status: done`, and tell the user what was and was not checked.

## 2. Git checkpoints

- A new project gets `git init` and a `.gitignore` for its language (build output, dependencies,
  `.env` and other secrets).
- `git commit` fails for want of a name: in this project, `git config user.name "$USER"` and
  `git config user.email "$USER@localhost"`; do not ask for their address.
- Commit a checkpoint each time a piece works (a feature, a fix), with a short message saying
  what changed; not for every small edit. Never commit secrets.
- Before a risky change, commit the last good state. Tell the user before throwing work away.
- Everything stays on this computer: no remote, push or GitHub unless the user asks.
- If the user's instructions say they commit themselves, propose the message instead.

## 3. CONTEXT.md, the project's memory

`CONTEXT.md` in the project's root lets a new conversation, yours or another agent's, carry on.

- Read it first when it exists; create it when the project starts.
- It is for agents: English, short and precise, one or two pages. Rewrite it with the current
  state (the history is in git) instead of adding lines. The user does not read it: answer their
  questions about progress from it, in their language.
- What it holds: what the project is · how to run and test it · its state (what works, what does
  not) · decisions and why · traps found · the active spec and next steps, in order.
- Update it, in the same commit, after every change worth telling the user (not a typo), and
  before a long conversation runs out or the user leaves.
- No passwords, keys or personal data in it.

## 4. README.md, AGENTS.md and CLAUDE.md

- `README.md`, for people: what it does and how to install and use it, in plain words.
- `AGENTS.md`, for agents: the layout and architecture, how to build and test, the project's
  conventions and rules. It changes little; the state belongs in `CONTEXT.md`, not here.
- `CLAUDE.md` with two lines, `@AGENTS.md` and `@CONTEXT.md`: Claude Code loads both in every
  conversation in the project.
- A changelog or a roadmap only if the user asks.

## 5. Architecture

Build it so that it can grow and a person can change it:

- A well-known architecture that fits the kind of project, chosen at the start and written down
  in `AGENTS.md`: for example hexagonal with DDD for a backend (the domain in the centre, adapters
  for the database and the web), components with separate state and services for a front end, a core plus a thin command line for a tool.
- Clean Code: clear names, small functions and modules that do one thing, business rules apart from
  framework, database and interface, no duplication.
- Fit the size: a short script stays one tidy file with functions; the structure grows when the
  project does. No layers or patterns that nothing uses yet.

## 6. The code

- No more code than the job needs: the standard library and well-known packages first.
- One short comment over each function; more only where it is not obvious.
- Today's versions and APIs, never from memory: before coding against a language, library or
  framework, check the version in the project, read its official docs on the web and note what matters in the plan ([specs.md](specs.md), "Versions and
  docs").
- Dependencies inside the project (a `venv` or `uv`, local `npm`), never system-wide with sudo.
- What runs by itself: a user systemd timer (`~/.config/systemd/user/`, `Persistent=true`), not cron.
- Run what you build, test what matters and tell the user what was and was not checked.
