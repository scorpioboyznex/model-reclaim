#!/usr/bin/env bash
# model-reclaim installer — zero dependencies, Python 3.9+ stdlib only.
set -euo pipefail

REPO_RAW="https://raw.githubusercontent.com/scorpioboyznex/model-reclaim/main"
INSTALL_DIR="${MODEL_RECLAIM_HOME:-$HOME/.local/share/model-reclaim}"
BIN_DIR="${MODEL_RECLAIM_BIN:-$HOME/.local/bin}"

command -v python3 >/dev/null 2>&1 || {
  echo "model-reclaim needs python3 (3.9+). Install Python first." >&2
  exit 1
}

mkdir -p "$INSTALL_DIR" "$BIN_DIR"
curl -fsSL "$REPO_RAW/model_reclaim.py" -o "$INSTALL_DIR/model_reclaim.py"
chmod +x "$INSTALL_DIR/model_reclaim.py"

cat > "$BIN_DIR/model-reclaim" <<EOF
#!/usr/bin/env bash
exec python3 "$INSTALL_DIR/model_reclaim.py" "\$@"
EOF
chmod +x "$BIN_DIR/model-reclaim"

echo "✅ model-reclaim installed: $BIN_DIR/model-reclaim"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "⚠️  $BIN_DIR is not on your PATH. Add it, or run: $BIN_DIR/model-reclaim" ;;
esac
echo "Try it:  model-reclaim --demo   (synthetic fixture, touches nothing)"
echo "Then:    model-reclaim          (read-only scan of your real stores)"
