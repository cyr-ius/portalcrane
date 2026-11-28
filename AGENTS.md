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

Development happens on `dev`. Releases go through Release Please with Conventional Commits
(`feat:`, `fix:`...): merge `dev` into `main`, then merge the release pull request; the
`X.Y.Z` tag runs `publish.yml` (checks, version check, Docker image on GHCR and Docker Hub,
GitHub release). Do not push version tags by hand and do not edit the versions of
`pyproject.toml` or `package.json`: Release Please updates them.
