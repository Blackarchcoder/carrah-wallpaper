#!/bin/bash
cd "$(dirname "$0")"
if ! command -v brew >/dev/null 2>&1; then
  echo "Installing Homebrew (enter your Mac password if prompted)..."
  /bin/bash -c "$(curl -fsSL https://githubusercontent.com)"
  eval "$(/opt/homebrew/bin/brew shellenv 2>/dev/null || /usr/local/bin/brew shellenv 2>/dev/null)"
fi
brew install python mpv ffmpeg yt-dlp
python3 -m pip install --break-system-packages PyQt6 || pip3 install PyQt6
cat << 'RUNEOF' > "$HOME/Desktop/CARRAH.command"
#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
cd "$(dirname "$0")"
python3 "$HOME/Applications/Carrah-1.0.5-macOS/app.py" >/dev/null 2>&1 &
RUNEOF
mkdir -p "$HOME/Applications"
cp -R "$(pwd)" "$HOME/Applications/Carrah-1.0.5-macOS"
chmod +x "$HOME/Desktop/CARRAH.command"
python3 "$HOME/Applications/Carrah-1.0.5-macOS/app.py" >/dev/null 2>&1 &
