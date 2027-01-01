# Web-App auf Proxmox

Alles läuft in einem LXC-Container und wird im Browser bedient, auch die Anmeldung bei Lidl Plus.

## Installieren und aktualisieren

Als root auf dem Proxmox-Host, nicht im Container:

```bash
curl -fsSLO https://raw.githubusercontent.com/abderlahmanalhnedi/shopping-analyzer/webapp/deploy/create-lxc.sh
bash create-lxc.sh --dry-run   # zeigt nur den Plan
bash create-lxc.sh             # führt ihn aus, erneut ausführen = aktualisieren
```

Danach die angezeigte Adresse öffnen, **sofort** ein Passwort festlegen, bei Lidl Plus anmelden und die Kassenbons abrufen.

Anpassen über Umgebungsvariablen, zum Beispiel `IPCONF=192.168.1.50/24,gw=192.168.1.1 STORAGE=local-lvm bash create-lxc.sh`.

## Aufbau

| Dienst | Aufgabe |
| --- | --- |
| `nginx` | einziger offener Port (80), prüft bei jeder Anfrage die Anmeldung |
| `shopping-login` | Passwort und Sitzung |
| `shopping-web` | Dashboard und Seite „Kassenbons holen“ (Streamlit) |
| `shopping-display`, `shopping-browser`, `shopping-novnc` | Firefox für die Lidl-Anmeldung, bedient über `/lidl` |
| `shopping-update.timer` | ruft viermal am Tag neue Kassenbons ab |
| `shopping-deals.timer` | prüft sonntags und mittwochs den Lidl-Prospekt und gibt passende Angebote an Home Assistant (Bring!) |

- Kassenbons: `/opt/shopping-analyzer/lidl_receipts.json`
- Passwort-Hash, Firefox-Profil mit Lidl-Anmeldung, Protokoll: `/var/lib/shopping-analyzer`
- Passwort zurücksetzen: `rm /var/lib/shopping-analyzer/password.json`, dann die Seite neu öffnen
- Protokolle: `journalctl -u 'shopping-*'`

## Sicherheit

Der Container enthält eine angemeldete Lidl-Sitzung. Die App spricht im Heimnetz HTTP ohne Verschlüsselung. Für den Zugriff von außen nur über HTTPS und zusätzlich geschützt freigeben (z. B. Cloudflare Access oder Authentik), nicht per Portfreigabe im Router. Backups des Containers enthalten die Lidl-Anmeldung ebenfalls.

## Rückgängig machen

`pct stop <ID>` und `pct destroy <ID>` löschen den Container samt allen Daten.
