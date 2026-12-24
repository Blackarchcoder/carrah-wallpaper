#!/bin/bash
cd "$(dirname "$0")"
if ! command -v brew >/dev/null 2>&1; then
  echo "Installing Homebrew (enter your Mac password if prompted)..."
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
  eval "$(/opt/homebrew/bin/brew shellenv 2>/dev/null || /usr/local/bin/brew shellenv 2>/dev/null)"
fi
brew install python mpv ffmpeg yt-dlp 2>/dev/null || true

MAC_MAJOR=$(sw_vers -productVersion | cut -d. -f1)
if [ "${MAC_MAJOR:-12}" -lt 11 ]; then
  python3 -m pip install --user --upgrade pip >/dev/null 2>&1 || true
  python3 -m pip install --user --only-binary=:all: "PyQt5==5.15.10" yt-dlp
else
  python3 -m pip install --break-system-packages PyQt6 yt-dlp 2>/dev/null || python3 -m pip install --user PyQt6 yt-dlp
fi

mkdir -p "$HOME/Applications/CARRAH-macOS"
cp -R "$(pwd)/"* "$HOME/Applications/CARRAH-macOS/"
cat << 'RUNEOF' > "$HOME/Desktop/CARRAH.command"
#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/Library/Python/3.8/bin:$HOME/Library/Python/3.9/bin:$PATH"
python3 "$HOME/Applications/CARRAH-macOS/app.py" >/dev/null 2>&1 &
RUNEOF
chmod +x "$HOME/Desktop/CARRAH.command"
python3 "$HOME/Applications/CARRAH-macOS/app.py" >/dev/null 2>&1 &
