#!/usr/bin/env bash
# ============================================================
# test_endpoints.sh — Prueba los 3 endpoints de Smoll URL
#
# Uso:
#   ./docs/endpoints/test_endpoints.sh          # usa defaults
#   ./docs/endpoints/test_endpoints.sh -u <url> # URL custom
#   ./docs/endpoints/test_endpoints.sh -p 8080  # puerto custom
#
# Requisitos: curl, jq
# ============================================================

set -euo pipefail

BASE_URL="http://localhost:8000"
LONG_URL="https://ejemplo.com/ruta/muy/larga/que/no/quieres/compartir"

# ── Parsear argumentos ──────────────────────────────────────
while getopts "u:p:h" opt; do
  case $opt in
    u) LONG_URL="$OPTARG" ;;
    p) BASE_URL="http://localhost:$OPTARG" ;;
    h)
      echo "Uso: $0 [-u url_larga] [-p puerto]"
      echo "  -u   URL larga a acortar (def: $LONG_URL)"
      echo "  -p   Puerto del servidor (def: 8000)"
      exit 0
      ;;
    *) exit 1 ;;
  esac
done

# ── Colores ─────────────────────────────────────────────────
VERDE='\033[0;32m'
AMARILLO='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color
SEPARADOR="────────────────────────────────────────────"

# ── Helper ──────────────────────────────────────────────────
ok()   { echo -e "${VERDE}✓${NC} $1"; }
info() { echo -e "${CYAN}→${NC} $1"; }
title() {
  echo
  echo -e "${AMARILLO}$SEPARADOR${NC}"
  echo -e "${AMARILLO}  $1${NC}"
  echo -e "${AMARILLO}$SEPARADOR${NC}"
}

# ── Verificar requisitos ────────────────────────────────────
if ! command -v curl &> /dev/null; then
  echo "ERROR: curl no está instalado"
  exit 1
fi

echo -e "${CYAN}Smoll URL — Test de Endpoints${NC}"
echo -e "${CYAN}URL base: ${NC}$BASE_URL"
echo -e "${CYAN}URL larga:${NC} $LONG_URL"
echo

# ============================================================
# 1. POST /api/v1/shorten — Crear short URL
# ============================================================
title "1. POST /api/v1/shorten — Crear short URL"

RESPONSE=$(curl -s -o /tmp/smoll_response.json -w "%{http_code}" \
  -X POST "$BASE_URL/api/v1/shorten" \
  -H "Content-Type: application/json" \
  -d "$(cat <<EOF
{
  "long_url": "$LONG_URL",
  "ttl_hours": 720
}
EOF
)")

if [ "$RESPONSE" = "201" ]; then
  ok "HTTP 201 Created"
else
  echo -e "${AMARILLO}⚠ HTTP $RESPONSE (se esperaba 201)${NC}"
fi

echo "Respuesta:"
cat /tmp/smoll_response.json | jq .
SHORT_CODE=$(cat /tmp/smoll_response.json | jq -r '.data.short_code')
echo -e "${VERDE}Short code:${NC} $SHORT_CODE"

# ============================================================
# 2. GET /{short_code} — Redirección
# ============================================================
title "2. GET /$SHORT_CODE — Redirección 302"

REDIRECT_URL=$(curl -s -o /dev/null -w "%{redirect_url}" \
  "$BASE_URL/$SHORT_CODE" \
  -L)

if [ -n "$REDIRECT_URL" ]; then
  ok "Redirección detectada"
  info "Destino: $REDIRECT_URL"
else
  echo -e "${AMARILLO}⚠ No se detectó redirección${NC}"
fi

# ============================================================
# 3. GET /api/v1/shorten/{short_code} — Estadísticas
# ============================================================
title "3. GET /api/v1/shorten/$SHORT_CODE — Estadísticas"

STATS_RESPONSE=$(curl -s -o /tmp/smoll_stats.json -w "%{http_code}" \
  "$BASE_URL/api/v1/shorten/$SHORT_CODE")

if [ "$STATS_RESPONSE" = "200" ]; then
  ok "HTTP 200 OK"
else
  echo -e "${AMARILLO}⚠ HTTP $STATS_RESPONSE (se esperaba 200)${NC}"
fi

echo "Respuesta:"
cat /tmp/smoll_stats.json | jq .

CLICKS=$(cat /tmp/smoll_stats.json | jq -r '.click_count')
echo -e "${VERDE}Clicks registrados:${NC} $CLICKS"

# ============================================================
# Resumen final
# ============================================================
title "Resumen"

echo -e "  ${CYAN}Short code:${NC}     $SHORT_CODE"
echo -e "  ${CYAN}URL original:${NC}   $LONG_URL"
echo -e "  ${CYAN}Clicks:${NC}         $CLICKS"
echo -e "  ${CYAN}Creado:${NC}         $(cat /tmp/smoll_stats.json | jq -r '.created_at')"
echo -e "  ${CYAN}Expira:${NC}          $(cat /tmp/smoll_stats.json | jq -r '.expires_at')"
echo
echo -e "${VERDE}¡Prueba completada!${NC}"
