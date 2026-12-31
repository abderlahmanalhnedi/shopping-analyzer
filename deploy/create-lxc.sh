#!/usr/bin/env bash
# Erstellt auf dem Proxmox-Host einen unprivilegierten Debian-LXC und
# installiert darin die Shopping-Analyzer-Web-App.
#
#   bash create-lxc.sh --dry-run   # zeigt nur den Plan
#   bash create-lxc.sh             # führt ihn aus
#
# Erneutes Ausführen aktualisiert einen vorhandenen Container.
# Optional: CTID, CT_HOSTNAME, STORAGE, BRIDGE, IPCONF, CORES, MEMORY, DISK
set -Eeuo pipefail

DRY_RUN=0
case "${1:-}" in
  --dry-run) DRY_RUN=1 ;;
  "") ;;
  *) echo "Unbekannte Option: $1" >&2; exit 2 ;;
esac

CT_HOSTNAME="${CT_HOSTNAME:-shopping-analyzer}"
BRIDGE="${BRIDGE:-vmbr0}"
IPCONF="${IPCONF:-dhcp}"          # oder z. B. 192.168.1.50/24,gw=192.168.1.1
CORES="${CORES:-2}"
MEMORY="${MEMORY:-3072}"
DISK="${DISK:-10}"
REPO="https://github.com/abderlahmanalhnedi/shopping-analyzer"
BRANCH="${BRANCH:-webapp}"
LOG="/var/log/shopping-analyzer-lxc.log"

log() { echo "[$(date '+%F %T')] $*"; }
die() { log "FEHLER: $*" >&2; exit 1; }
trap 'log "FEHLER in Zeile $LINENO. Vorhandene Container wurden nicht gelöscht." >&2' ERR

[[ $EUID -eq 0 ]] || die "Bitte als root auf dem Proxmox-Host ausführen."
for c in pct pvesm pveam pvesh; do
  command -v "$c" >/dev/null || die "$c fehlt, ist das der Proxmox-Host?"
done

# --- Nur lesen: Umgebung ermitteln ---
EXISTING="$(pct list | awk -v h="$CT_HOSTNAME" 'NR>1 && $NF==h {print $1; exit}')"
if [[ -n "$EXISTING" ]]; then
  CTID="$EXISTING"
  log "Plan: vorhandenen Container $CTID ($CT_HOSTNAME) aktualisieren."
else
  CTID="${CTID:-$(pvesh get /cluster/nextid)}"
  if [[ -z "${STORAGE:-}" ]]; then
    # aktiver Container-Speicher mit dem meisten freien Platz
    STORAGE="$(pvesm status --content rootdir | awk 'NR>1 && $3=="active" {print $6, $1}' | sort -rn | awk 'NR==1 {print $2}')"
  fi
  [[ -n "$STORAGE" ]] || die "Kein Speicher für Container gefunden."
  TSTORE="$(pvesm status --content vztmpl | awk 'NR>1 && $3=="active" && !s {s=$1} END {print s}')"
  [[ -n "$TSTORE" ]] || die "Kein Speicher für Templates gefunden."
  ip link show "$BRIDGE" >/dev/null 2>&1 || die "Bridge $BRIDGE existiert nicht."
  log "Plan: neuer Container $CTID ($CT_HOSTNAME), unprivilegiert"
  log "      $CORES Kerne, $MEMORY MB RAM, $DISK GB auf $STORAGE, $BRIDGE, IP $IPCONF"
  log "      Template-Speicher: $TSTORE"
fi
if (( DRY_RUN )); then log "Dry-Run: nichts geändert."; exit 0; fi

exec > >(tee -a "$LOG") 2>&1

# --- Container anlegen ---
if [[ -z "$EXISTING" ]]; then
  pveam update >/dev/null
  TEMPLATE="$(pveam available --section system | awk '$2 ~ /^debian-12-standard.*amd64/ {print $2}' | sort -V | tail -n1)"
  [[ -n "$TEMPLATE" ]] || die "Kein Debian-12-Template gefunden."
  if ! pveam list "$TSTORE" | grep -F "$TEMPLATE" >/dev/null; then
    log "Lade Template $TEMPLATE"
    pveam download "$TSTORE" "$TEMPLATE"
  fi
  pct create "$CTID" "$TSTORE:vztmpl/$TEMPLATE" \
    --hostname "$CT_HOSTNAME" --unprivileged 1 --features nesting=1 \
    --cores "$CORES" --memory "$MEMORY" --swap 512 \
    --rootfs "$STORAGE:$DISK" --net0 "name=eth0,bridge=$BRIDGE,ip=$IPCONF" \
    --timezone host --onboot 1 --description "Shopping Analyzer: $REPO"
fi
pct status "$CTID" | grep running >/dev/null || pct start "$CTID"

log "Warte auf Netzwerk im Container"
for i in {1..30}; do
  if pct exec "$CTID" -- getent hosts github.com >/dev/null 2>&1; then break; fi
  (( i < 30 )) || die "Container hat keine Internetverbindung."
  sleep 2
done

# --- Installation im Container ---
RAW="${REPO/github.com/raw.githubusercontent.com}/$BRANCH/deploy/install.sh"
pct exec "$CTID" -- bash -ec 'export DEBIAN_FRONTEND=noninteractive; apt-get update -qq; apt-get install -y -qq curl ca-certificates >/dev/null'
pct exec "$CTID" -- env REPO="$REPO" BRANCH="$BRANCH" bash -ec 'curl -fsSL "$1" -o /root/install.sh; bash /root/install.sh' _ "$RAW"

IP="$(pct exec "$CTID" -- hostname -I | awk '{print $1}')"
log "Fertig: Container $CTID. Jetzt http://$IP öffnen und das Passwort festlegen."
