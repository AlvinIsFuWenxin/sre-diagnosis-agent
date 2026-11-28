#!/usr/bin/env bash
# Start the local Langfuse. First run generates secrets into .env.langfuse (git-ignored) and the tracing
# settings in .env; later runs only start the containers.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
envf=.env.langfuse
if [ ! -f "$envf" ]; then
  umask 077
  {
    echo "LF_PG_PASSWORD=$(openssl rand -hex 16)"
    echo "LF_CH_PASSWORD=$(openssl rand -hex 16)"
    echo "LF_REDIS_PASSWORD=$(openssl rand -hex 16)"
    echo "LF_MINIO_PASSWORD=$(openssl rand -hex 16)"
    echo "LF_SALT=$(openssl rand -hex 16)"
    echo "LF_ENCRYPTION_KEY=$(openssl rand -hex 32)"
    echo "LF_NEXTAUTH_SECRET=$(openssl rand -hex 32)"
    echo "LF_USER_PASSWORD=$(openssl rand -hex 8)"
    echo "LF_PUBLIC_KEY=pk-lf-$(openssl rand -hex 12)"
    echo "LF_SECRET_KEY=sk-lf-$(openssl rand -hex 12)"
  } > "$envf"
fi
up() { timeout 900 docker compose -f docker-compose.langfuse.yml --env-file "$envf" up -d --wait --wait-timeout 300; }
# First boot: ClickHouse's setup server can still hold the ports; one restart fixes it.
if ! up; then
  docker restart sre-langfuse-clickhouse-1 >/dev/null
  up
fi
if ! grep -q '^SRE_AGENT_LANGFUSE_PUBLIC_KEY=' .env 2>/dev/null; then
  # shellcheck disable=SC1090
  . "./$envf"
  {
    echo "SRE_AGENT_LANGFUSE_PUBLIC_KEY=$LF_PUBLIC_KEY"
    echo "SRE_AGENT_LANGFUSE_SECRET_KEY=$LF_SECRET_KEY"
    echo "SRE_AGENT_LANGFUSE_HOST=http://127.0.0.1:3000"
  } >> .env
fi
echo "Langfuse: http://127.0.0.1:3000 (login local@example.com, password: grep LF_USER_PASSWORD .env.langfuse)"
