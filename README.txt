SURVIVAL AI — SETUP INSTRUCTIONS
=================================

STEP 1 — Install Ubuntu 24.04 on this drive
  Boot from the Ubuntu installer USB, choose "Install Ubuntu",
  select this drive as the destination. Use default settings.
  Create user: survival / password of your choice.

STEP 2 — Copy these files
  After Ubuntu installs and reboots, copy this folder to the desktop
  OR run this one-liner (needs internet for 10 seconds):

  bash <(curl -fsSL https://raw.githubusercontent.com/dallascampbell1984/survival-ai/main/setup.sh)

STEP 3 — Run Setup AI
  Double-click "Setup AI" on the desktop.
  It will download the AI model (5-10 minutes, needs internet once).
  After that, everything works offline.

STEP 4 — Use it offline
  Double-click "Survival AI" on the desktop any time.
  No internet needed after setup.

FILES IN THIS FOLDER:
  setup.sh    — Run once to install Ollama + download the model
  chat.html   — The AI chat interface (opens in browser)
  README.txt  — This file

CHANGING THE MODEL:
  Run "Setup AI" again — it will ask if you want to keep the current model.

TOPICS IT KNOWS:
  - Water finding and purification (Central Utah)
  - Edible plants (prickly pear, pinyon, juniper, cattail...)
  - Snakebite / scorpion / spider treatment
  - Shelter, fire, navigation
  - Medical triage (START method) for groups
  - Altitude sickness (5,000-11,000 ft range)
  - Heat stroke, hypothermia, wound care, fractures
