#!/bin/bash
# Builds ShowList.app and ShowList.dmg on a Mac.
# Run it from Terminal:   bash build.command
cd "$(dirname "$0")" || exit 1

fail() {
  echo
  echo " The build stopped: $1"
  echo " Copy the messages above and send them to whoever gave you ShowList."
  echo
  read -r -p " Press Return to close… " _
  exit 1
}

echo
echo " Building ShowList for Mac – this takes 5-10 minutes the first time."
echo

# ---- find a Python 3.8+ that has Tk 8.6 (the python.org installer includes it)
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3.9 python3; do
  if command -v "$c" >/dev/null 2>&1 && \
     "$c" -c "import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 8) and tkinter.TkVersion >= 8.6 else 1)" >/dev/null 2>&1; then
    PY="$c"; break
  fi
done
[ -n "$PY" ] || fail "Python from python.org was not found. Install it from https://www.python.org/downloads/ (see README_MAC.md, step 2), then run this again."
echo " Using $($PY --version) at $(command -v $PY)"

# ---- private copy of the libraries ShowList needs
if [ ! -d .venv ]; then
  "$PY" -m venv .venv || fail "couldn't create the build environment"
fi
# shellcheck disable=SC1091
source .venv/bin/activate || fail "couldn't start the build environment"
python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements.txt pyinstaller || fail "couldn't download the libraries (check the internet connection)"
python privacy_check.py || fail "the privacy check found personal information (listed above)"

# ---- build the app
pyinstaller --noconfirm --clean --windowed --name ShowList --icon showlist.icns \
  --osx-bundle-identifier com.showlist.app --collect-all playwright ShowList.pyw || fail "PyInstaller couldn't build the app"

# ---- make the .dmg (drag ShowList into Applications)
rm -rf dmg ShowList.dmg
mkdir dmg && cp -R dist/ShowList.app dmg/ && ln -s /Applications dmg/Applications
hdiutil create -volname ShowList -srcfolder dmg -ov -format UDZO ShowList.dmg >/dev/null || fail "couldn't make ShowList.dmg"
rm -rf dmg

echo
echo " Done!  ShowList.dmg is in this folder:"
echo "   $(pwd)/ShowList.dmg"
echo " Double-click it and drag ShowList into Applications."
echo
open -R ShowList.dmg 2>/dev/null
read -r -p " Press Return to close… " _
