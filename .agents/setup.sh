#!/usr/bin/env bash
# Prepare Antigravity cloud sessions: OpenSpec CLI, Python dependencies, and
# local development settings so OpenSpec skills and Django tests work out of the box.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Same version that generated the skills in .agents/, .claude/, and .opencode/.
OPENSPEC_VERSION="1.14.2"

# Persist OPENSPEC_TELEMETRY=0 for non-interactive bash shells sourced via BASH_ENV.
if [ -f "${HOME}/.bashrc" ]; then
  sed -i '/case \$- in/,/esac/d' "${HOME}/.bashrc" 2>/dev/null || true
fi
grep -qxF 'export OPENSPEC_TELEMETRY=0' "${HOME}/.bashrc" 2>/dev/null \
  || echo 'export OPENSPEC_TELEMETRY=0' >> "${HOME}/.bashrc"
export OPENSPEC_TELEMETRY=0

if [ "$(openspec --version 2>/dev/null || true)" != "${OPENSPEC_VERSION}" ]; then
  npm install -g "@fission-ai/openspec@${OPENSPEC_VERSION}"
fi

(
  cd "${REPO_ROOT}/src"
  uv sync --locked
  if [ ! -f .env ]; then
    cp .env.example .env
  fi
)
