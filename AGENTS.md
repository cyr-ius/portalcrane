# AGENTS.md

Instructions for AI agents operating in this repository.

## Purpose

This document defines the rules and workflow that AI agents must follow when analyzing, modifying, testing, or deploying this repository.

The objective is to:

- quickly understand the project structure;
- prepare a consistent local development environment;
- apply the required development standards;
- run the appropriate validation checks;
- avoid common dependency and implementation mistakes.

## Agent behavior

Before making any change, AI agents must:

1. Read and understand the relevant source files.
2. Identify existing architectural patterns and conventions.
3. Get the development standards of the technologies you touch from the `security-review`
   MCP server (see [Before writing code](#before-writing-code)) and apply them.
4. Make the smallest possible change required.
5. Run the appropriate verification commands.
6. Clearly report performed changes and validation results.

AI agents must not:

- introduce new dependencies without justification;
- replace existing technologies or patterns without approval;
- manually modify generated files;
- ignore existing conventions;
- bypass failing validation checks;
- create duplicated implementations when an existing component can be extended.

## Project

- Project name for the `security-review` MCP server: `portalcrane`.
- Always use this name in `save_security_report`.

## Before writing code

- Call `get_development_standards` with the files you are going to change
  (or the technologies of the change).
- Apply these standards. Report any deviation with its reason.
- Do not copy the standards here: the server provides them up to date.

## Before saying a task is done

1. Call `scan_code` on each changed file. Check each lead in the code.
2. Call `list_checklists`, then `get_review_checklist` for:
   - the language of each changed file and `*`;
   - `api` if routes or endpoints change;
   - `config` if a Dockerfile, a YAML or configuration file changes;
   - `cicd` if a CI/CD pipeline changes.
3. If a manifest, a lockfile or an SBOM changes, call `scan_dependencies` on each one
   and walk through the `dependencies` checklist.
4. Call `save_security_report` once: project `portalcrane`,
   `review_type` `security-review`, branch and commit, `checklist_results` and `scan_rules` filled in.
5. Fix the findings of the severity given by `get_review_checklist` or `scan_code`
   (`fix_min_severity`); if none is given, the `critical` and `high` ones. Then propose them
   as `fixed`.
6. Never change a status. Use `propose_finding_status` with a reason.

This review is mandatory, whatever the size of the change, when the `security-review`
MCP server is connected (its prompts and tools appear in your session).

If the `security-review` server does not answer, say so. Never claim the review was done.
At a minimum, run the scan with the CLI on the repository
(`security-review-ci scan-code . --project portalcrane --exclude node_modules/ --exclude frontend/node_modules/`,
with `SECREVIEW_CONTROLLER_URL` and a `ci` token in `SECREVIEW_CI_TOKEN`) and report the results;
if no Controller can be reached, say so too. You may download `security-review-ci` from the
Controller server.

## Specific to this repository

- Add your test commands and local exceptions here.
- In case of conflict with the standards of the server, this file wins.

## Deployment

### Branches and versions

| Branch           | Role                                                                                                                                                             |
| ---------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `dev`            | Development branch: **the default branch for coding**                                                                                                            |
| `feat/<subject>` | Reserved for **major breaking changes** (refactoring, API or schema changes, work spanning several days); created from `dev` and merged back into `dev` via a PR |
| `main`           | Production branch: only receives merges from `dev`; direct commits are never permitted                                                                           |

- Perform your work on `dev`, unless it involves a major breaking change. In that case, create a
  `feat/<subject>` branch from `dev`. If in doubt, ask.
- Never commit directly to `main`.
- **A version = an `X.Y.Z` tag on `main` (no `v` prefix), created by Release Please**
  (`release-please.yml`, `release-please-config.json`). Do not update the version manually;
  Release Please calculates it automatically. Procedure:

1. Merge `dev` into `main`.
2. Release Please opens (or updates) the release PR, which includes `CHANGELOG.md` and the
   version number in `version.txt`, `backend/pyproject.toml`, `backend/uv.lock`,
   `frontend/package.json` and `frontend/package-lock.json`.
3. Merging this PR creates the tag and a draft GitHub release, then triggers `publish.yml` for
   that tag (`workflow_dispatch`: a tag created with the workflow token does not trigger
   workflows by itself). `publish.yml` runs the checks (`ci.yml`), verifies that the tag matches
   the version of `backend/pyproject.toml` and `frontend/package.json`, builds and pushes the
   Docker image (GHCR and Docker Hub, via `docker.yml`), then publishes the GitHub release.
   After a release, `release-please.yml` merges `main` into `dev`: pull the latest `dev`
   (`git pull`) before working on it. Pushing a tag by hand also triggers `publish.yml`.

- Semantic versioning is derived from Conventional Commits: `X` for a breaking change
  (e.g. removing or renaming an API endpoint, a setting or an environment variable), marked by a
  `!` (e.g. `feat!:`) or a `BREAKING CHANGE:` footer; `Y` for a new feature (`feat:`); `Z` for a
  fix (`fix:`). The wrong type gives a wrong version number.
- **An agent never creates or pushes a tag, merges into `main`, or merges a Release Please pull
  request without an explicit request**: publishing a version is irreversible.

### GitHub operations

The `gh` CLI is **not installed** in the development environment; do not try to use it.

- **git (push, fetch, pull)**: use **SSH**. The `origin` remote is set to HTTPS without
  credentials; use the SSH URL instead, for example
  `git push git@github.com:cyr-ius/portalcrane.git dev`
  (or `git remote set-url --push origin git@github.com:cyr-ius/portalcrane.git`).
- **GitHub API (pull requests, issues, reviews, comments, releases)**: use the
  **GitHub MCP connector**.
- If SSH is unavailable, the connector can also push files (`push_files`). This creates a
  separate commit; check that the content is identical with `git fetch` then
  `git diff HEAD origin/<branch>`, then realign your local branch on `origin/<branch>`.
- If no git identity is configured, use the identity of previous commits for this commit only
  (`git -c user.name=... -c user.email=... commit`), without changing your global or local
  configuration.
