#!/usr/bin/env bash
# smoke-test.sh — Mobeats Knowledge Platform B1 connectivity smoke test
# Runs inside the cluster (smoke-test Pod) in namespace mobeats-kb-local.
# Verifies the 4 data services: Postgres+pgvector, Valkey, OpenSearch, MinIO.
#
# Exit code 0 = ALL CHECKS PASSED
# Exit code != 0 = at least one check FAILED
#
# Credentials are injected as env vars from Kubernetes Secrets via secretKeyRef.
# Required env vars (set by the smoke-test Pod manifest):
#   DATABASE_URL        e.g. postgresql://mobeats_kb:<pass>@mobeats-kb-postgres-rw:5432/mobeats_kb
#   VALKEY_HOST         mobeats-kb-valkey
#   VALKEY_PORT         6379
#   VALKEY_PASSWORD     from Secret mobeats-kb-valkey-secret key redis-password
#   OPENSEARCH_HOST     opensearch-cluster-master
#   MINIO_HOST          mobeats-kb-minio
#   MINIO_USER          from Secret mobeats-kb-minio-secret key rootUser
#   MINIO_PASSWORD      from Secret mobeats-kb-minio-secret key rootPassword
#   S3_BUCKET           mobeats-kb-raw

set -euo pipefail

PASS=0
FAIL=0

ok()   { echo "[OK]   $*"; }
fail() { echo "[FAIL] $*"; FAIL=$((FAIL + 1)); }

# ---------------------------------------------------------------------------
# [1/4] PostgreSQL + pgvector
# ---------------------------------------------------------------------------
echo ""
echo "=== [1/4] PostgreSQL + pgvector ==="

if psql "${DATABASE_URL}" -tAc "SELECT 1;" >/dev/null 2>&1; then
  ok "postgres: connectivity SELECT 1"
else
  fail "postgres: cannot connect to ${DATABASE_URL}"
fi

EXT=$(psql "${DATABASE_URL}" -tAc "SELECT extversion FROM pg_extension WHERE extname='vector';" 2>/dev/null || true)
if [ -n "${EXT}" ]; then
  ok "postgres: pgvector extension present (version ${EXT})"
else
  fail "postgres: pgvector extension NOT found in pg_extension — smoke test requires CREATE EXTENSION vector in mobeats_kb"
fi

# ---------------------------------------------------------------------------
# [2/4] Valkey (Redis protocol)
# ---------------------------------------------------------------------------
echo ""
echo "=== [2/4] Valkey (Redis protocol) ==="

PONG=$(redis-cli -h "${VALKEY_HOST}" -p "${VALKEY_PORT:-6379}" -a "${VALKEY_PASSWORD}" PING 2>/dev/null || true)
if [ "${PONG}" = "PONG" ]; then
  ok "valkey: PING → PONG (auth OK)"
else
  fail "valkey: PING did not return PONG — got: '${PONG}'"
fi

# ---------------------------------------------------------------------------
# [3/4] OpenSearch — cluster health + BM25 index create/delete
# ---------------------------------------------------------------------------
echo ""
echo "=== [3/4] OpenSearch ==="

OS_URL="http://${OPENSEARCH_HOST}:9200"
HEALTH_JSON=$(curl -sf "${OS_URL}/_cluster/health" 2>/dev/null || true)

if [ -z "${HEALTH_JSON}" ]; then
  fail "opensearch: health endpoint not reachable at ${OS_URL}/_cluster/health"
else
  STATUS=$(echo "${HEALTH_JSON}" | grep -o '"status":"[a-z]*"' | head -1 | sed 's/"status":"//;s/"//')
  if echo "${STATUS}" | grep -qE '^(green|yellow)$'; then
    ok "opensearch: cluster status=${STATUS}"
  else
    fail "opensearch: cluster status=${STATUS} (expected green or yellow)"
  fi

  # BM25 index create/delete — verifies indexing capability (not just connectivity)
  BM25_IDX="smoke-bm25-test"
  BM25_BODY='{"settings":{"similarity":{"default":{"type":"BM25"}}}}'
  PUT_HTTP=$(curl -sf -o /dev/null -w "%{http_code}" -X PUT "${OS_URL}/${BM25_IDX}" \
    -H "Content-Type: application/json" -d "${BM25_BODY}" 2>/dev/null || echo "000")
  if [ "${PUT_HTTP}" = "200" ] || [ "${PUT_HTTP}" = "201" ]; then
    ok "opensearch: BM25 index create HTTP ${PUT_HTTP}"
    # Cleanup
    curl -sf -X DELETE "${OS_URL}/${BM25_IDX}" >/dev/null 2>&1 || true
    ok "opensearch: BM25 index deleted (cleanup)"
  else
    fail "opensearch: BM25 index PUT returned HTTP ${PUT_HTTP}"
  fi
fi

# ---------------------------------------------------------------------------
# [4/4] MinIO — health endpoint + bucket existence
# ---------------------------------------------------------------------------
echo ""
echo "=== [4/4] MinIO ==="

MINIO_URL="http://${MINIO_HOST}:9000"
HEALTH_HTTP=$(curl -sf -o /dev/null -w "%{http_code}" "${MINIO_URL}/minio/health/live" 2>/dev/null || echo "000")
if [ "${HEALTH_HTTP}" = "200" ]; then
  ok "minio: health/live HTTP 200"
else
  fail "minio: health endpoint returned HTTP ${HEALTH_HTTP} (expected 200)"
fi

# Use mc (MinIO client) to verify bucket exists
mc alias set kb "${MINIO_URL}" "${MINIO_USER}" "${MINIO_PASSWORD}" >/dev/null 2>&1 || true
if mc ls "kb/${S3_BUCKET}" >/dev/null 2>&1; then
  ok "minio: bucket ${S3_BUCKET} exists"
else
  fail "minio: bucket ${S3_BUCKET} NOT found — bootstrap may have failed"
fi

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
echo ""
echo "======================================================="
if [ "${FAIL}" -eq 0 ]; then
  echo "ALL SERVICES OK — smoke test passed (${PASS:-4} checks)"
  exit 0
else
  echo "SMOKE TEST FAILED — ${FAIL} check(s) failed"
  exit 1
fi
