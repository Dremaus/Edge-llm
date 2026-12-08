#!/usr/bin/env bash
# Produkcyjny smoke test Versus: tylko odczyt, bez tokenów.
# Użycie: ./scripts/prod-smoke.sh [BASE_URL]
# Domyślnie: https://dremauslab.pl/versus
set -uo pipefail

BASE_URL="${1:-${BASE_URL:-https://dremauslab.pl/versus}}"
BASE_URL="${BASE_URL%/}"

if ! command -v curl >/dev/null 2>&1; then
    printf 'FAIL  brak curl w PATH\n' >&2
    exit 2
fi

case "$BASE_URL" in
    http://*|https://*) ;;
    *)
        printf 'FAIL  BASE_URL musi zaczynać się od http:// lub https://\n' >&2
        exit 2
        ;;
esac

ORIGIN="$(printf '%s' "$BASE_URL" | sed -E 's#^(https?://[^/]+).*#\1#')"
BASE_PATH="$(printf '%s' "$BASE_URL" | sed -E 's#^https?://[^/]+##')"
ROBOTS_DISALLOW="${BASE_PATH%/}/"
[ "$ROBOTS_DISALLOW" = "/" ] && ROBOTS_DISALLOW="/"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

failures=0

pass() {
    printf 'PASS  %s\n' "$*"
}

fail() {
    printf 'FAIL  %s\n' "$*"
    failures=$((failures + 1))
}

http_get() {
    local url="$1"
    local body="$2"
    local headers="$3"
    local status
    status="$(curl --silent --show-error --location --max-time 20 --connect-timeout 5 \
        --dump-header "$headers" --output "$body" --write-out '%{http_code}' "$url" 2>/dev/null)"
    [ -n "$status" ] || status="000"
    printf '%s' "$status"
}

http_post_json() {
    local url="$1"
    local body="$2"
    local headers="$3"
    local status
    status="$(curl --silent --show-error --location --max-time 20 --connect-timeout 5 \
        --request POST --header 'Content-Type: application/json' \
        --data '{"model":"auto","messages":[{"role":"user","content":"prod-smoke"}]}' \
        --dump-header "$headers" --output "$body" --write-out '%{http_code}' "$url" 2>/dev/null)"
    [ -n "$status" ] || status="000"
    printf '%s' "$status"
}

header_value() {
    local name="$1"
    local file="$2"
    grep -i "^${name}:" "$file" 2>/dev/null | tr -d '\r' | head -n1 | cut -d: -f2- | sed 's/^[[:space:]]*//'
}

printf 'Versus prod smoke: %s\n\n' "$BASE_URL"

# --- strona i znaczniki -------------------------------------------------
INDEX_BODY="$TMP_DIR/index.html"
INDEX_HEADERS="$TMP_DIR/index.headers"
INDEX_CODE="$(http_get "$BASE_URL/" "$INDEX_BODY" "$INDEX_HEADERS")"
if [ "$INDEX_CODE" = "200" ]; then
    pass "GET / = 200"
else
    fail "GET / = $INDEX_CODE (oczekiwano 200)"
fi

if grep -Fq 'id="live-region"' "$INDEX_BODY"; then
    pass "HTML zawiera id=live-region"
else
    fail "HTML nie zawiera id=live-region"
fi

if grep -Fq 'id="skip-link"' "$INDEX_BODY"; then
    pass "HTML zawiera id=skip-link"
else
    fail "HTML nie zawiera id=skip-link"
fi

# --- nagłówki bezpieczeństwa ------------------------------------------
CSP="$(header_value 'content-security-policy' "$INDEX_HEADERS")"
if [ -n "$CSP" ]; then
    pass "nagłówek Content-Security-Policy obecny"
else
    fail "brak nagłówka Content-Security-Policy"
fi
if grep -Fq "style-src 'self'" <<< "$CSP"; then
    pass "CSP: style-src 'self'"
else
    fail "CSP bez style-src 'self'"
fi
if grep -Fq "'unsafe-inline'" <<< "$CSP"; then
    fail "CSP zawiera 'unsafe-inline'"
else
    pass "CSP bez 'unsafe-inline'"
fi

if grep -Eiq '^strict-transport-security:[[:space:]]*max-age=[0-9]+' "$INDEX_HEADERS"; then
    pass "HSTS obecny"
else
    fail "brak HSTS"
fi

if grep -Eiq '^x-frame-options:[[:space:]]*DENY' "$INDEX_HEADERS"; then
    pass "X-Frame-Options: DENY"
else
    fail "brak X-Frame-Options: DENY"
fi

if grep -Eiq '^referrer-policy:[[:space:]]*no-referrer' "$INDEX_HEADERS"; then
    pass "Referrer-Policy: no-referrer"
else
    fail "brak Referrer-Policy: no-referrer"
fi

if grep -Eiq '^permissions-policy:.*camera=\(\)' "$INDEX_HEADERS"; then
    pass "Permissions-Policy bez kamery"
else
    fail "brak Permissions-Policy camera=()"
fi

# --- health budki (kontrakt 0.1.1, opcjonalne corpus) ------------------
HEALTH_BODY="$TMP_DIR/booth-health.json"
HEALTH_HEADERS="$TMP_DIR/booth-health.headers"
HEALTH_CODE="$(http_get "$BASE_URL/v1/booth/health" "$HEALTH_BODY" "$HEALTH_HEADERS")"
if [ "$HEALTH_CODE" = "200" ]; then
    pass "GET /v1/booth/health = 200"
else
    fail "GET /v1/booth/health = $HEALTH_CODE (oczekiwano 200)"
fi

HEALTH_RE='^\{[[:space:]]*"status"[[:space:]]*:[[:space:]]*"ok"[[:space:]]*,[[:space:]]*"service"[[:space:]]*:[[:space:]]*"booth"([[:space:]]*,[[:space:]]*"corpus"[[:space:]]*:[[:space:]]*"(loading|ready|error)")?[[:space:]]*\}$'
if grep -Eq "$HEALTH_RE" "$HEALTH_BODY"; then
    pass "health JSON zgodny z kontraktem 0.1.1 (corpus opcjonalny)"
else
    fail "health JSON niezgodny z kontraktem 0.1.1: $(tr -d '\n' < "$HEALTH_BODY")"
fi

if grep -Fq '/' "$HEALTH_BODY"; then
    fail "health ujawnia ścieżkę"
else
    pass "health bez ścieżek"
fi

# --- brak tokenu musi dawać 401 --------------------------------------
STATUS_BODY="$TMP_DIR/github-status.json"
STATUS_HEADERS="$TMP_DIR/github-status.headers"
STATUS_CODE="$(http_get "$BASE_URL/v1/github/status" "$STATUS_BODY" "$STATUS_HEADERS")"
if [ "$STATUS_CODE" = "401" ]; then
    pass "GET /v1/github/status bez tokenu = 401"
else
    fail "GET /v1/github/status bez tokenu = $STATUS_CODE (oczekiwano 401)"
fi

CHAT_BODY="$TMP_DIR/chat.json"
CHAT_HEADERS="$TMP_DIR/chat.headers"
CHAT_CODE="$(http_post_json "$BASE_URL/v1/chat/completions" "$CHAT_BODY" "$CHAT_HEADERS")"
if [ "$CHAT_CODE" = "401" ]; then
    pass "POST /v1/chat/completions bez tokenu = 401"
else
    fail "POST /v1/chat/completions bez tokenu = $CHAT_CODE (oczekiwano 401)"
fi

# --- robots.txt -------------------------------------------------------
ROBOTS_BODY="$TMP_DIR/robots.txt"
ROBOTS_HEADERS="$TMP_DIR/robots.headers"
ROBOTS_CODE="$(http_get "$ORIGIN/robots.txt" "$ROBOTS_BODY" "$ROBOTS_HEADERS")"
if [ "$ROBOTS_CODE" = "200" ]; then
    pass "GET /robots.txt = 200"
else
    fail "GET /robots.txt = $ROBOTS_CODE (oczekiwano 200)"
fi

if grep -Fq 'User-agent: *' "$ROBOTS_BODY"; then
    pass "robots.txt zawiera User-agent: *"
else
    fail "robots.txt bez User-agent: *"
fi

if grep -Fq "Disallow: $ROBOTS_DISALLOW" "$ROBOTS_BODY"; then
    pass "robots.txt blokuje $ROBOTS_DISALLOW"
else
    fail "robots.txt nie blokuje $ROBOTS_DISALLOW"
fi

printf '\nWynik: %d błędów\n' "$failures"
if [ "$failures" -ne 0 ]; then
    exit 1
fi
exit 0
