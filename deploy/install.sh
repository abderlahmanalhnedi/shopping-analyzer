#!/usr/bin/env bash
# Installiert oder aktualisiert die Web-App. Läuft als root in einem
# Debian-12/13-Container, normalerweise über deploy/create-lxc.sh.
set -Eeuo pipefail
trap 'echo "FEHLER in install.sh, Zeile $LINENO" >&2' ERR

APP=/opt/shopping-analyzer
STATE=/var/lib/shopping-analyzer
APP_USER=shopping
REPO="${REPO:-https://github.com/abderlahmanalhnedi/shopping-analyzer}"
BRANCH="${BRANCH:-webapp}"
export DEBIAN_FRONTEND=noninteractive LC_ALL=C.UTF-8

[[ $EUID -eq 0 ]] || { echo "Bitte als root ausführen." >&2; exit 1; }

echo "== Pakete installieren"
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  ca-certificates curl git python3 python3-venv nginx-light \
  firefox-esr firefox-esr-l10n-de fonts-dejavu-core \
  tigervnc-standalone-server matchbox-window-manager novnc websockify >/dev/null

echo "== Benutzer und Verzeichnisse"
id "$APP_USER" >/dev/null 2>&1 || useradd --system --home-dir "$STATE" --shell /usr/sbin/nologin "$APP_USER"
install -d -o "$APP_USER" -g "$APP_USER" "$APP"
install -d -m 700 -o "$APP_USER" -g "$APP_USER" "$STATE" "$STATE/firefox-profile"
as_app() { runuser -u "$APP_USER" -- env HOME="$STATE" "$@"; }

echo "== Programm laden ($BRANCH)"
cd "$APP"
if [[ -d .git ]]; then
  as_app git fetch -q origin "$BRANCH"
  as_app git merge -q --ff-only FETCH_HEAD
else
  as_app git clone -q --branch "$BRANCH" "$REPO" .
fi
[[ -x venv/bin/python ]] || as_app python3 -m venv venv
as_app venv/bin/pip install -q --no-cache-dir -r deploy/requirements.txt
install -m 600 -o "$APP_USER" -g "$APP_USER" deploy/firefox-user.js "$STATE/firefox-profile/user.js"

echo "== Dienste einrichten"
unit() { # Name, Beschreibung, Startbefehl
  cat > "/etc/systemd/system/shopping-$1.service" <<UNIT
[Unit]
Description=Shopping Analyzer: $2
After=network-online.target ${4:-}
Wants=network-online.target ${4:-}

[Service]
User=$APP_USER
WorkingDirectory=$APP
Environment=HOME=$STATE SHOPPING_STATE_DIR=$STATE DISPLAY=:1 LANG=C.UTF-8 PYTHONUNBUFFERED=1
ExecStart=$3
Restart=always
RestartSec=3
UMask=0077
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
UNIT
}
unit login "Anmeldung" "$APP/venv/bin/python -m webapp.login_server"
unit web "Web-App" "$APP/venv/bin/streamlit run web_app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --server.enableCORS false --server.enableXsrfProtection false --server.fileWatcherType none --browser.gatherUsageStats false --client.toolbarMode minimal"
unit display "Bildschirm" "/usr/bin/Xtigervnc :1 -rfbport 5901 -localhost -SecurityTypes None -geometry 1280x800 -depth 24 -AlwaysShared"
unit browser "Firefox" "/bin/sh $APP/deploy/browser.sh" shopping-display.service
unit novnc "Browser-Ansicht" "/usr/bin/websockify --web /usr/share/novnc 127.0.0.1:6080 127.0.0.1:5901" shopping-display.service

cat > /etc/systemd/system/shopping-update.service <<UNIT
[Unit]
Description=Shopping Analyzer: neue Kassenbons abrufen
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=$APP_USER
WorkingDirectory=$APP
Environment=HOME=$STATE SHOPPING_STATE_DIR=$STATE LANG=C.UTF-8
# Firefox lädt die Lidl-Seite beim Start neu und erneuert so die Anmeldung
# (nicht, solange jemand die Lidl-Seite geöffnet hat)
ExecStartPre=+/bin/sh -c 'ss -Htn state established "sport = :5901" | grep -q . || systemctl restart shopping-browser.service'
ExecStartPre=/usr/bin/sleep 45
ExecStart=$APP/venv/bin/python -m webapp.jobs auto
UMask=0077
NoNewPrivileges=true
UNIT
cat > /etc/systemd/system/shopping-update.timer <<UNIT
[Unit]
Description=Shopping Analyzer: viermal am Tag aktualisieren

[Timer]
OnCalendar=*-*-* 03,09,15,21:30
RandomizedDelaySec=30min
Persistent=true

[Install]
WantedBy=timers.target
UNIT

cat > /etc/systemd/system/shopping-deals.service <<UNIT
[Unit]
Description=Shopping Analyzer: Angebote an Home Assistant und Bring! geben
After=network-online.target
Wants=network-online.target
# erst aktiv, wenn die Verbindung zu Home Assistant eingerichtet ist
ConditionPathExists=$STATE/homeassistant.json

[Service]
Type=oneshot
User=$APP_USER
WorkingDirectory=$APP
Environment=HOME=$STATE SHOPPING_STATE_DIR=$STATE LANG=C.UTF-8
ExecStart=$APP/venv/bin/python -m webapp.deals send
Restart=on-failure
RestartSec=20min
UMask=0077
NoNewPrivileges=true
UNIT
cat > /etc/systemd/system/shopping-deals.timer <<UNIT
[Unit]
Description=Shopping Analyzer: Angebote am Sonntag und Mittwoch prüfen

[Timer]
OnCalendar=Sun,Wed *-*-* 18:10
RandomizedDelaySec=10min
Persistent=true

[Install]
WantedBy=timers.target
UNIT

install -m 644 deploy/nginx.conf /etc/nginx/sites-available/shopping-analyzer
ln -sf ../sites-available/shopping-analyzer /etc/nginx/sites-enabled/shopping-analyzer
rm -f /etc/nginx/sites-enabled/default
nginx -t -q

SERVICES=(shopping-login shopping-web shopping-display shopping-browser shopping-novnc)
systemctl daemon-reload
systemctl enable -q "${SERVICES[@]}" nginx shopping-update.timer shopping-deals.timer
systemctl restart "${SERVICES[@]}" nginx
systemctl restart shopping-update.timer shopping-deals.timer

echo "== Prüfen"
ok=0
for _ in {1..30}; do
  if curl -fsS http://127.0.0.1/login >/dev/null 2>&1 \
     && curl -fsS http://127.0.0.1:8501/_stcore/health >/dev/null 2>&1 \
     && curl -fsS http://127.0.0.1:6080/vnc.html >/dev/null 2>&1; then ok=1; break; fi
  sleep 2
done
sleep 5
for s in "${SERVICES[@]}" nginx; do
  if ! systemctl is-active -q "$s"; then
    ok=0; echo "Dienst $s läuft nicht:"; journalctl -u "$s" -n 20 --no-pager
  fi
done
(( ok )) || { echo "Die Web-App ist nicht vollständig gestartet." >&2; exit 1; }
echo "Alle Dienste laufen."
