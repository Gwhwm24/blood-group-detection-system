#!/usr/bin/env bash
# Start the offline Blood Group Detection System from Git Bash, WSL, or Linux/macOS.
set -Eeuo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

find_supported_python() {
  local candidate version
  for candidate in "${PYTHON_BIN:-}" python3.13 python3.12 python3.11 python3 python; do
    [[ -n "$candidate" ]] || continue
    command -v "$candidate" >/dev/null 2>&1 || continue
    version="$("$candidate" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
    case "$version" in
      3.11|3.12|3.13)
        printf '%s\n' "$candidate"
        return 0
        ;;
    esac
  done
  return 1
}

PYTHON_COMMAND="$(find_supported_python || true)"
if [[ -z "$PYTHON_COMMAND" ]]; then
  cat >&2 <<'MESSAGE'
Error: Python 3.11, 3.12, or 3.13 is required.
Python 3.15 is not supported by the project's Pillow/OpenCV image stack.
Install Python 3.13, then run this script again. You may also specify it explicitly:
  PYTHON_BIN=python3.13 bash start.sh
MESSAGE
  exit 1
fi

if [[ -x "$PROJECT_DIR/.venv/bin/python" ]]; then
  VENV_PYTHON="$PROJECT_DIR/.venv/bin/python"          # Linux, macOS, or WSL
elif [[ -x "$PROJECT_DIR/.venv/Scripts/python.exe" ]]; then
  VENV_PYTHON="$PROJECT_DIR/.venv/Scripts/python.exe"  # Git Bash on Windows
else
  echo "Creating a virtual environment with $PYTHON_COMMAND..."
  "$PYTHON_COMMAND" -m venv "$PROJECT_DIR/.venv"
  if [[ -x "$PROJECT_DIR/.venv/bin/python" ]]; then
    VENV_PYTHON="$PROJECT_DIR/.venv/bin/python"
  else
    VENV_PYTHON="$PROJECT_DIR/.venv/Scripts/python.exe"
  fi
fi

VENV_VERSION="$("$VENV_PYTHON" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
case "$VENV_VERSION" in
  3.11|3.12|3.13) ;;
  *)
    cat >&2 <<MESSAGE
Error: .venv was created with Python $VENV_VERSION, which this project does not support.
Delete it and run the launcher again after installing Python 3.13:
  rm -rf "$PROJECT_DIR/.venv"
MESSAGE
    exit 1
    ;;
esac

if ! "$VENV_PYTHON" -c "import cv2, numpy, pandas, reportlab, streamlit; from importlib.metadata import version; major, minor = map(int, version('streamlit').split('.')[:2]); assert (major, minor) >= (1, 37)" >/dev/null 2>&1; then
  echo "Installing missing project dependencies..."
  "$VENV_PYTHON" -m pip install --upgrade pip
  "$VENV_PYTHON" -m pip install -r "$PROJECT_DIR/requirements.txt"
fi

echo "Starting the local dashboard at http://127.0.0.1:8501"
exec "$VENV_PYTHON" -m streamlit run "$PROJECT_DIR/src/app.py" --server.address 127.0.0.1
