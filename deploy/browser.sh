#!/bin/sh
# Fenstermanager (jedes Fenster im Vollbild) und Firefox auf dem VNC-Bildschirm
matchbox-window-manager -use_titlebar no &
exec firefox-esr --no-remote --profile "$SHOPPING_STATE_DIR/firefox-profile"
