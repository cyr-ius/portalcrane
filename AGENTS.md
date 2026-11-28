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
   MCP server (see [Coding conventions](#coding-conventions)) and apply them.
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

If the `security-review` server does not answer, say so. Never claim the review was done.

## Specific to this repository

- Add your test commands and local exceptions here.
- In case of conflict with the standards of the server, this file wins.

## Deployment

## Branches and Versions

| Branch           | Role                                                                                                                                                             |
| ---------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `dev`            | Development branch: **the default branch for coding**                                                                                                            |
| `feat/<subject>` | Reserved for **major breaking changes** (refactoring, API or schema changes, work spanning several days); created from `dev` and merged back into `dev` via a PR |
| `master`         | Production branch: only receives merges from `dev`; direct commits are never permitted                                                                           |

- Perform your work on `dev`, unless it involves a major breaking change. In that case, create a `feat/<subject>` branch from `dev`.
  If in doubt, ask.
- Never commit directly to `master`.
- **A version = a `vX.Y.Z` tag on `master`, created by Release Please**
  (`release-please.yml`, `release-please-config.json`). Do not update the version manually
  (e.g., via `uv version`); Release Please calculates it automatically. Procedure:

1. Merge `dev` into `master`.
2. Release Please opens (or updates) the release PR, which includes the `CHANGELOG.md` and the version number in
   `pyproject.toml`, `uv.lock`, `frontend/package.json`, and `frontend/package-lock.json`.
3. Merging this PR creates the tag and a draft GitHub release, then triggers
   `publish.yml` for that tag (`workflow_dispatch`—note that a tag created using the workflow token does not
   automatically trigger workflows). This process includes: linting and testing; verifying that the tag matches the `version`
   defined in `pyproject.toml`; publishing to PyPI (both `security-review` and the client-only `security-review-ci`);
   building and pushing Docker images (to GHCR and Docker Hub, via `docker.yml`); and finally, attaching the
   distributions to the GitHub release, which is then officially published. After a release, `release-please.yml` merges `master` into `dev`; be sure to pull the latest `dev` branch (`git pull`) before working on it. Manually pushing a tag will always trigger `publish.yml`.

- Semantic versioning is derived from Conventional Commits: `X` for a breaking change (e.g., removing or renaming a tool, prompt, CLI option, or parameter)—indicated by a `!` (e.g., `feat!:`) or a `BREAKING CHANGE:` footer; `Y` for a new feature (`feat:`); and `Z` for a fix (`fix:`). Choosing the wrong type will result in an incorrect version number.
- **An agent will never create or push a tag, merge into `master`, or merge a "Release Please" pull request without an explicit request**—publishing a version is irreversible (PyPI does not allow a version to be republished).

### GitHub Operations

The `gh` CLI is **not installed** in the development environment; do not attempt to
use it.

- **git (push, fetch, pull)**: Use **SSH**. The `origin` remote is currently set to HTTPS
  without credentials; please use the SSH URL instead—for example:
  `git push git@github.com:cyr-ius/security-review.git dev`
  (or `git remote set-url --push origin git@github.com:cyr-ius/security-review.git`).
- **GitHub API (pull requests, issues, reviews, comments, releases)**: Use the
  **GitHub MCP connector**.
- If SSH is unavailable, the connector can also push files (`push_files`). This creates
  a separate commit; verify that the content is identical using `git fetch` followed by
  `git diff HEAD origin/<branch>`, then realign your local branch with `origin/<branch>`.
- If no git identity is configured, use the identity from previous commits for this
  specific commit only (`git -c user.name=... -c user.email=... commit`), without
  modifying your global or local configuration.

## Security Review

This project uses its own MCP server to perform self-reviews. **If the `security-review` MCP server
is connected and responsive** (i.e., its prompts and tools appear in your session), a security
review of the changes is **mandatory** before marking a task as complete or opening a PR,
regardless of the size of the change:

1. Call `scan_code` on every modified file. Investigate each finding within the code.
2. Call `list_checklists`, followed by `get_review_checklist` for:

- the programming language of each modified file, as well as `*` (general checks);
- `api`, if any routes or endpoints are modified;
- `config`, if any Dockerfile, YAML file, or configuration file is modified;
- `cicd`, if any CI/CD pipeline is modified.

3. If a manifest, lockfile, or SBOM is modified, call `scan_dependencies` for each one
   and go through the `dependencies` checklist.
4. Call `save_security_report` exactly once, including the project name,
   `review_type` set to `security-review`, the current branch and commit, and the
   populated `checklist_results` and `scan_rules`.
5. Address any findings identified by `get_review_checklist` or `scan_code` (based on the
   `fix_min_severity` threshold) and propose them as `fixed`.
6. Never manually change a status; instead, use `propose_finding_status` and provide a rationale.

If the server is not connected or is unresponsive, state this explicitly—do not claim
to have performed the review. At a minimum, run the scan via the CLI against the repository. (`uv run security-review-ci scan-code . --project security-review-mcp --exclude tests/
--exclude src/security_review/rules/opengrep/ --exclude src/security_review/rules/default_rules.toml`,
using `SECREVIEW_CONTROLLER_URL` and a `ci` token provided via `SECREVIEW_CI_TOKEN`) and report the
results; if no controller can be reached, state that as well.
You are authorized to download `security-review-ci` from the Controller server.
