# Skill Registry — ai-knowledgebase

Generated: 2026-04-14

## User Skills

| Skill | Trigger | Source |
|-------|---------|--------|
| judgment-day | "judgment day", "dual review", "doble review", "juzgar" | ~/.claude/skills/judgment-day/SKILL.md |
| go-testing | Writing Go tests, using teatest, adding test coverage | ~/.claude/skills/go-testing/SKILL.md |
| skill-creator | Create a new skill, add agent instructions, document patterns for AI | ~/.claude/skills/skill-creator/SKILL.md |
| branch-pr | Creating a pull request, opening a PR, preparing changes for review | ~/.claude/skills/branch-pr/SKILL.md |
| issue-creation | Creating a GitHub issue, reporting a bug, requesting a feature | ~/.claude/skills/issue-creation/SKILL.md |
| pre-commit | Before every commit (manual invoke: /pre-commit) | ~/.claude/skills/pre-commit/SKILL.md |

## Project Conventions

| File | Purpose |
|------|---------|
| ~/.claude/CLAUDE.md | Global user instructions: rioplatense style, no AI attribution, use bat/rg/fd/sd/eza, verify before agreeing |

## Compact Rules

### branch-pr
- Follow issue-first enforcement: every PR must reference an issue
- Use `gh pr create` with structured body (Summary, Test plan)

### issue-creation
- Use `gh issue create` with structured templates
- Every change must start with an issue

### pre-commit
- Run before every commit: dead code cleanup, unused imports, compiler warnings
- Check code quality before staging

### judgment-day
- Launch two independent blind judge sub-agents in parallel
- Synthesize findings, apply fixes, re-judge until both pass or escalate after 2 iterations

### Global (CLAUDE.md)
- Never add "Co-Authored-By" or AI attribution to commits
- Never build after changes
- Use bat/rg/fd/sd/eza instead of cat/grep/find/sed/ls
- When asking a question, STOP and wait for response
- Never agree without verification — check code/docs first
- Always propose alternatives with tradeoffs
