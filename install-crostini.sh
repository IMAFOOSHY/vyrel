#!/usr/bin/env bash
#
# Vyrel — one-line installer for ChromeOS Crostini (and Ubuntu/Debian).
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/IMAFOOSHY/vyrel/main/install-crostini.sh | bash
#
# Or download and run:
#   chmod +x install-crostini.sh && ./install-crostini.sh
#
# What it does:
#   1. Installs Python 3, pip, venv, and tkinter via apt.
#   2. Creates a virtual environment at ~/.local/vyrel-venv.
#   3. pip-installs vyrel from the GitHub repo.
#   4. Adds a `vyrel` launcher to ~/.local/bin.
#   5. Registers a .desktop file so Vyrel appears in the app launcher.
#
# No root needed after the one apt-get step.
# Runs unchanged on Crostini, Debian, Ubuntu, and Pop!_OS.

set -euo pipefail

REPO="${VYREL_REPO:-IMAFOOSHY/vyrel}"
BRANCH="${VYREL_BRANCH:-main}"
VENV_DIR="${HOME}/.local/vyrel-venv"
BIN_DIR="${HOME}/.local/bin"
APPLICATIONS_DIR="${HOME}/.local/share/applications"

echo "==> Installing system packages (needs sudo)"
sudo apt-get update -q
sudo apt-get install -y python3 python3-pip python3-venv python3-tk

echo "==> Creating virtual environment at ${VENV_DIR}"
python3 -m venv "${VENV_DIR}"

echo "==> Installing vyrel from ${REPO}@${BRANCH}"
"${VENV_DIR}/bin/pip" install --quiet --upgrade pip
"${VENV_DIR}/bin/pip" install --quiet "git+https://github.com/${REPO}.git@${BRANCH}"

echo "==> Adding launcher at ${BIN_DIR}/vyrel"
mkdir -p "${BIN_DIR}"
cat > "${BIN_DIR}/vyrel" <<EOF
#!/usr/bin/env bash
exec "${VENV_DIR}/bin/vyrel" "\$@"
EOF
chmod +x "${BIN_DIR}/vyrel"

echo "==> Registering desktop launcher"
mkdir -p "${APPLICATIONS_DIR}"
cat > "${APPLICATIONS_DIR}/vyrel.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Vyrel
Comment=Beginner-friendly programming language
Exec=${BIN_DIR}/vyrel
Icon=utilities-terminal
Terminal=true
Categories=Development;Education;
EOF

# Ensure ~/.local/bin is on PATH (idempotent)
if ! grep -q 'HOME/.local/bin' "${HOME}/.bashrc" 2>/dev/null; then
    echo 'export PATH="${HOME}/.local/bin:${PATH}"' >> "${HOME}/.bashrc"
    echo "==> Added ~/.local/bin to PATH in ~/.bashrc (restart your shell)"
fi

echo ""
echo "==> Done."
echo ""
echo "  Run a file:    vyrel path/to/file.vyr"
echo "  Open the REPL: vyrel"
echo "  If 'vyrel' is not found, restart your terminal or run:"
echo "     source ~/.bashrc"
