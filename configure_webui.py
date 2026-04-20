"""
configure_webui.py — Run once after Open WebUI starts.
Creates the admin account, saves the auth token, registers the survival tools,
sets the system prompt, and configures the default model.
"""

import json
import os
import time
import requests
from pathlib import Path

WEBUI_URL     = "http://localhost:3000"
SURVIVAL_DIR  = Path.home() / "survival-ai"
TOKEN_PATH    = SURVIVAL_DIR / ".webui_token"
TOOLS_PATH    = SURVIVAL_DIR / "tools.py"
PROMPT_PATH   = SURVIVAL_DIR / "system_prompt.txt"
TIERS_PATH    = SURVIVAL_DIR / "tiers.json"

ADMIN_NAME    = "Survival Admin"
ADMIN_EMAIL   = "admin@survival.local"
ADMIN_PASS    = "survival2024!"   # local only, no internet exposure


def wait_for_webui(timeout=90):
    print("Waiting for Open WebUI...")
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.get(f"{WEBUI_URL}/health", timeout=3)
            if r.status_code == 200:
                print("Open WebUI is ready.")
                return True
        except Exception:
            pass
        time.sleep(3)
        print(".", end="", flush=True)
    print("\nOpen WebUI did not start in time.")
    return False


def get_or_create_admin() -> str | None:
    """Create admin if not exists, return JWT token."""
    # Try signup (only works on first run when no users exist)
    r = requests.post(f"{WEBUI_URL}/api/v1/auths/signup", json={
        "name":     ADMIN_NAME,
        "email":    ADMIN_EMAIL,
        "password": ADMIN_PASS,
    })

    if r.status_code in (200, 201):
        token = r.json().get("token")
        print(f"Admin account created: {ADMIN_EMAIL}")
        return token

    # Already exists — sign in
    r = requests.post(f"{WEBUI_URL}/api/v1/auths/signin", json={
        "email":    ADMIN_EMAIL,
        "password": ADMIN_PASS,
    })

    if r.status_code == 200:
        print(f"Signed in as {ADMIN_EMAIL}")
        return r.json().get("token")

    print(f"Auth failed (signup: already exists, signin: {r.status_code}). Open WebUI may need manual setup.")
    return None


def save_token(token: str):
    SURVIVAL_DIR.mkdir(parents=True, exist_ok=True)
    TOKEN_PATH.write_text(token)
    TOKEN_PATH.chmod(0o600)
    print(f"Token saved to {TOKEN_PATH}")


def register_tools(token: str):
    if not TOOLS_PATH.exists():
        print(f"tools.py not found at {TOOLS_PATH} — skipping tool registration.")
        return

    tools_code = TOOLS_PATH.read_text()
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    # Check if already registered
    r = requests.get(f"{WEBUI_URL}/api/v1/tools/", headers=headers)
    if r.status_code == 200:
        existing = [t.get("id") for t in r.json()]
        if "survival_tools" in existing:
            # Update existing
            r = requests.post(f"{WEBUI_URL}/api/v1/tools/id/survival_tools/update",
                headers=headers,
                json={
                    "name":    "Survival AI Management Tools",
                    "content": tools_code,
                    "meta":    {"description": "Search/download documents, manage models, system status"},
                }
            )
            print(f"Tools updated: HTTP {r.status_code}")
            return

    # Create new
    r = requests.post(f"{WEBUI_URL}/api/v1/tools/create",
        headers=headers,
        json={
            "id":      "survival_tools",
            "name":    "Survival AI Management Tools",
            "content": tools_code,
            "meta":    {"description": "Search/download documents, manage models, system status"},
        }
    )
    if r.status_code in (200, 201):
        print("Survival tools registered.")
    else:
        print(f"Tool registration failed (HTTP {r.status_code}): {r.text[:200]}")


def set_system_prompt(token: str):
    if not PROMPT_PATH.exists():
        print(f"system_prompt.txt not found at {PROMPT_PATH} — skipping.")
        return

    prompt_text = PROMPT_PATH.read_text()
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    # Determine primary model from tiers
    primary_model = "llama3.1:8b-instruct-q4_K_M"
    if TIERS_PATH.exists():
        try:
            import subprocess
            data = json.loads(TIERS_PATH.read_text())
            mem_kb = int([l for l in open("/proc/meminfo") if "MemTotal" in l][0].split()[1])
            ram_gb = mem_kb // (1024 * 1024)
            has_gpu = subprocess.run(["nvidia-smi"], capture_output=True).returncode == 0
            for tier in data.get("tiers", []):
                if ram_gb <= tier["ram_max_gb"] and tier["gpu"] == has_gpu:
                    primary_model = tier["model"]
                    break
        except Exception:
            pass

    # Create a named model configuration with the system prompt
    r = requests.post(f"{WEBUI_URL}/api/v1/models/create",
        headers=headers,
        json={
            "id":          "survival-assistant",
            "name":        "Survival Assistant",
            "base_model_id": primary_model,
            "params": {
                "system": prompt_text,
            },
            "meta": {
                "description": "Offline survival assistant — Central Utah, group scenarios",
                "capabilities": {"tools": True},
            }
        }
    )

    if r.status_code in (200, 201):
        print("Survival Assistant model profile created.")
    else:
        # Older Open WebUI versions use a different endpoint
        r2 = requests.post(f"{WEBUI_URL}/api/v1/modelfiles/create",
            headers=headers,
            json={
                "tagname": "survival-assistant",
                "content": f"FROM {primary_model}\nSYSTEM \"\"\"{prompt_text}\"\"\""
            }
        )
        if r2.status_code in (200, 201):
            print("Survival Assistant model file created (legacy API).")
        else:
            print(f"Model profile creation failed. Set system prompt manually in Open WebUI → Models.")
            # Save prompt to clipboard-friendly location
            (SURVIVAL_DIR / "system_prompt_copy.txt").write_text(prompt_text)
            print(f"System prompt saved to {SURVIVAL_DIR}/system_prompt_copy.txt for manual paste.")


def main():
    if not wait_for_webui():
        print("Cannot configure — Open WebUI not running.")
        return

    token = get_or_create_admin()
    if not token:
        print("No auth token — manual Open WebUI setup required.")
        print(f"  Admin email:    {ADMIN_EMAIL}")
        print(f"  Admin password: {ADMIN_PASS}")
        return

    save_token(token)
    register_tools(token)
    set_system_prompt(token)

    print("")
    print("Configuration complete.")
    print(f"  Open WebUI: {WEBUI_URL}")
    print(f"  Login:      {ADMIN_EMAIL} / {ADMIN_PASS}")
    print("")
    print("In the chat, select 'Survival Assistant' from the model dropdown.")
    print("Ask the AI: 'What survival guides are available?' to get started.")


if __name__ == "__main__":
    main()
