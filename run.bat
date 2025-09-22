@echo off
cd C:\Users\alawl\Desktop\Game Dev Projects\PartyGameAI
title Terminal for Party Game AI web
echo Starting Flask server with watchdog auto-reload...
watchmedo auto-restart ^
  --directory=. ^
  --pattern="*.p*
