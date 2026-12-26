#!/bin/bash
# Install only application-owned files into the existing user project.
set -euo pipefail
if [ "$(id -u)" -eq 0 ]; then echo "Run this installer as your normal desktop user, not sudo." >&2; exit 1; fi
src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
dest="$HOME/predator-control"
cd "$src"
/usr/bin/python3 - <<'PY'
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw
print("GTK and Libadwaita available")
PY
mkdir -p "$dest"
dest="$(cd -- "$dest" && pwd -P)"
src="$(cd -- "$src" && pwd -P)"
stamp="$(date +%Y%m%d-%H%M%S)"
backup="$dest/backups/$stamp"
for f in main.py hardware/__init__.py hardware/backend.py ui/__init__.py ui/dashboard.py services/predator-control-profile README.md SECURITY.md; do
    # A clone directly in the destination needs no source-file copies.
    [ -f "$src/$f" ] || { echo "Missing source file: $f" >&2; exit 1; }
    [ "$src" != "$dest" ] || continue
    if [ -e "$dest/$f" ]; then
        mkdir -p "$backup/$(dirname "$f")"
        cp -a "$dest/$f" "$backup/$f"
    fi
    install -D -m 0644 "$src/$f" "$dest/$f"
done
chmod +x "$dest/main.py" "$dest/services/predator-control-profile"
mkdir -p "$HOME/.local/share/applications"
desktop="$HOME/.local/share/applications/predator-control.desktop"
if [ -f "$desktop" ]; then mkdir -p "$backup"; cp -a "$desktop" "$backup/predator-control.desktop"; fi
cat > "$desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Predator Control Center
Comment=Monitor and adjust Acer laptop settings
Exec=/usr/bin/python3 "$dest/main.py"
Icon=computer-symbolic
Terminal=false
Categories=System;Settings;
EOF
echo "Installed in $dest"
echo "Existing files backed up in $backup (if replaced)."
echo "No drivers, GNOME shortcuts, boot services or privileged settings were changed."
echo "To enable hardware-mode changes, review then run:"
echo "sudo install -D -o root -g root -m 0755 '$dest/services/predator-control-profile' /usr/local/libexec/predator-control-profile"
echo "Close the old placeholder window and launch: /usr/bin/python3 '$dest/main.py'"
