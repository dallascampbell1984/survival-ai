"""
title: Survival AI Management Tools
description: Search and download survival documents, manage AI models, and check system status. Designed for offline grid-down use.
author: survival-ai
version: 1.2.0
requirements: duckduckgo-search,requests
"""

import json
import os
import subprocess
import shutil
from pathlib import Path
import requests

CATALOG_PATH  = os.path.expanduser("~/survival-ai/catalog.json")
TIERS_PATH    = os.path.expanduser("~/survival-ai/tiers.json")
DOCS_PATH     = os.path.expanduser("~/survival-docs")
TOKEN_PATH    = os.path.expanduser("~/survival-ai/.webui_token")
WEBUI_URL     = "http://localhost:3000"


def _get_token() -> str | None:
    if os.path.exists(TOKEN_PATH):
        return open(TOKEN_PATH).read().strip()
    return None


def _headers() -> dict:
    t = _get_token()
    return {"Authorization": f"Bearer {t}"} if t else {}


def _index_document(file_path: str, display_name: str) -> str:
    """Upload a PDF to Open WebUI and add it to the Survival Reference knowledge base."""
    token = _get_token()
    if not token:
        return f"Saved to {file_path}. Open WebUI → Knowledge → Upload to index manually."

    try:
        # Step 1: upload file
        with open(file_path, "rb") as f:
            r = requests.post(
                f"{WEBUI_URL}/api/v1/files/",
                headers=_headers(),
                files={"file": (os.path.basename(file_path), f, "application/pdf")},
                timeout=60,
            )
        if r.status_code not in (200, 201):
            return f"Saved to {file_path}. Index failed (HTTP {r.status_code}) — add manually."

        file_id = r.json().get("id")

        # Step 2: find or create the "Survival Reference" knowledge collection
        col_id = None
        kr = requests.get(f"{WEBUI_URL}/api/v1/knowledge/", headers=_headers())
        if kr.status_code == 200:
            for col in kr.json():
                if col.get("name") == "Survival Reference":
                    col_id = col["id"]
                    break

        if not col_id:
            cr = requests.post(
                f"{WEBUI_URL}/api/v1/knowledge/create",
                headers=_headers(),
                json={"name": "Survival Reference",
                      "description": "Offline survival, medical, and wilderness reference documents"},
            )
            if cr.status_code in (200, 201):
                col_id = cr.json().get("id")

        if col_id and file_id:
            requests.post(
                f"{WEBUI_URL}/api/v1/knowledge/{col_id}/file/add",
                headers=_headers(),
                json={"file_id": file_id},
            )
            return "Indexed into 'Survival Reference' knowledge base. ✅"

        return f"Saved to {file_path}. File uploaded but collection linking failed — visible in Files."

    except Exception as e:
        return f"Saved to {file_path}. Indexing error: {e}. Add manually."


class Tools:

    def search_catalog(self, query: str) -> str:
        """
        Search the curated catalog of survival documents available to download.
        Use this when the user asks about finding guides, references, or documents on any topic.
        Returns document names, descriptions, and IDs needed for downloading.
        :param query: keywords like "dental", "water", "snakebite", "foraging", "navigation", "mental health"
        :return: matching documents with IDs and descriptions
        """
        if not os.path.exists(CATALOG_PATH):
            return "Catalog not found. The survival-ai setup may not be complete."

        with open(CATALOG_PATH) as f:
            catalog = json.load(f)

        terms = query.lower().split()
        results = []

        for doc in catalog.get("documents", []):
            searchable = f"{doc['name']} {doc['description']} {doc['category']}".lower()
            if any(t in searchable for t in terms):
                dest = Path(DOCS_PATH) / f"{doc['id']}.pdf"
                status = "✅ installed" if dest.exists() else "⬇️ available"
                results.append(
                    f"{status} **{doc['name']}** (id: `{doc['id']}`)\n"
                    f"   {doc['description']}\n"
                    f"   ~{doc['size_mb']}MB · {doc['source']}"
                )

        if not results:
            return (
                f"Nothing in the catalog matches '{query}'.\n"
                "Try `web_search_docs` if you have internet, or try different keywords "
                "(e.g. 'plant' instead of 'foraging')."
            )

        return f"Found {len(results)} result(s) for '{query}':\n\n" + "\n\n".join(results)

    def download_document(self, document_id: str) -> str:
        """
        Download a document from the catalog by its ID and add it to the knowledge base.
        Always confirm the document name and ID with the user before calling this.
        Use search_catalog first to find the correct document_id.
        :param document_id: the document ID from search_catalog, e.g. "wtnd", "fm2176", "wtdentist"
        :return: download and indexing result
        """
        if not os.path.exists(CATALOG_PATH):
            return "Catalog not found."

        with open(CATALOG_PATH) as f:
            catalog = json.load(f)

        doc = next((d for d in catalog["documents"] if d["id"] == document_id), None)
        if not doc:
            return (
                f"ID '{document_id}' not found in catalog. "
                "Use search_catalog to find the correct ID."
            )

        os.makedirs(DOCS_PATH, exist_ok=True)
        dest = Path(DOCS_PATH) / f"{doc['id']}.pdf"

        if dest.exists():
            return (
                f"'{doc['name']}' is already downloaded.\n"
                "It should already be in the knowledge base. "
                "If not, let me know and I can re-index it."
            )

        try:
            r = requests.get(
                doc["url"],
                timeout=120,
                stream=True,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            r.raise_for_status()

            with open(dest, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    f.write(chunk)

            size_mb = dest.stat().st_size // (1024 * 1024)
            index_result = _index_document(str(dest), doc["name"])
            return f"Downloaded '{doc['name']}' ({size_mb}MB). {index_result}"

        except Exception as e:
            if dest.exists():
                dest.unlink()
            return f"Download failed for '{doc['name']}': {e}\nCheck your internet connection."

    def download_from_url(self, url: str, name: str) -> str:
        """
        Download a PDF from a specific URL and add it to the knowledge base.
        Use this for custom documents not in the catalog, or URLs found via web_search_docs.
        Always confirm the URL and name with the user before calling this.
        :param url: direct URL to a PDF file
        :param name: friendly display name for this document
        :return: download and indexing result
        """
        os.makedirs(DOCS_PATH, exist_ok=True)
        safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in name).strip()
        dest = Path(DOCS_PATH) / f"{safe}.pdf"

        try:
            r = requests.get(
                url,
                timeout=120,
                stream=True,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            r.raise_for_status()

            ctype = r.headers.get("content-type", "")
            if "pdf" not in ctype.lower() and not url.lower().endswith(".pdf"):
                return (
                    f"Warning: the server returned content-type '{ctype}', which may not be a PDF.\n"
                    "If you still want to download it, confirm and I'll proceed."
                )

            with open(dest, "wb") as f:
                for chunk in r.iter_content(chunk_size=65536):
                    f.write(chunk)

            size_mb = dest.stat().st_size // (1024 * 1024)
            index_result = _index_document(str(dest), name)
            return f"Downloaded '{name}' ({size_mb}MB). {index_result}"

        except Exception as e:
            if dest.exists():
                dest.unlink()
            return f"Download failed: {e}"

    def web_search_docs(self, query: str) -> str:
        """
        Search the web for relevant survival, medical, or preparedness PDF documents.
        Only use this when internet is available AND the catalog search returned nothing useful.
        Returns a list of results with URLs — ask the user which one to download before calling download_from_url.
        :param query: specific terms like "edible plants Utah desert PDF" or "altitude sickness treatment PDF"
        :return: list of found documents with titles, descriptions, and URLs
        """
        try:
            from duckduckgo_search import DDGS

            results = []
            with DDGS() as ddgs:
                for r in ddgs.text(f"{query} filetype:pdf", max_results=6):
                    title = r.get("title", "Unknown")
                    href  = r.get("href", "")
                    body  = r.get("body", "")[:120].strip()
                    if href:
                        results.append(
                            f"**{title}**\n"
                            f"   {body}\n"
                            f"   URL: `{href}`"
                        )

            if not results:
                return f"No PDFs found for '{query}'. Try different keywords or check your internet connection."

            return (
                f"Found {len(results)} result(s) for '{query}':\n\n"
                + "\n\n".join(results)
                + "\n\nWhich would you like me to download? I'll confirm before proceeding."
            )

        except ImportError:
            return "Web search unavailable (package not installed). Try: pip install duckduckgo-search"
        except Exception as e:
            return f"Search error: {e}. Check internet connection."

    def list_documents(self) -> str:
        """
        List all documents currently in the knowledge base.
        Use when the user asks what references are available, what's installed, or what you know about.
        :return: list of installed documents with sizes
        """
        if not os.path.exists(DOCS_PATH):
            return "No documents downloaded yet. Use search_catalog to find documents to add."

        pdfs = sorted(Path(DOCS_PATH).glob("*.pdf"))
        if not pdfs:
            return "No documents downloaded yet. Use search_catalog to browse available references."

        total_mb = sum(p.stat().st_size for p in pdfs) // (1024 * 1024)
        lines = [f"📚 **{len(pdfs)} document(s) in knowledge base** ({total_mb}MB total):\n"]
        for pdf in pdfs:
            mb = pdf.stat().st_size // (1024 * 1024)
            lines.append(f"  • {pdf.stem}  ({mb}MB)")

        return "\n".join(lines)

    def check_for_model_update(self) -> str:
        """
        Check if a better AI model is available for this hardware.
        Use when the user asks about updates, model quality, or upgrading the AI.
        Reports what is recommended but does NOT install automatically — always ask the user first.
        :return: hardware summary, current model, recommended model, and whether an update is available
        """
        try:
            # RAM
            with open("/proc/meminfo") as f:
                mem = {l.split(":")[0].strip(): l.split(":")[1].strip()
                       for l in f if ":" in l}
            total_gb = int(mem["MemTotal"].split()[0]) // (1024 * 1024)

            # GPU
            has_gpu = subprocess.run(
                ["nvidia-smi"], capture_output=True
            ).returncode == 0

            # Load tiers — try remote first
            tiers_data = None
            if os.path.exists(TIERS_PATH):
                with open(TIERS_PATH) as f:
                    tiers_data = json.load(f)

            remote_url = tiers_data.get("tiers_url") if tiers_data else None
            if remote_url:
                try:
                    r = requests.get(remote_url, timeout=8)
                    if r.status_code == 200:
                        tiers_data = r.json()
                        with open(TIERS_PATH, "w") as f:
                            json.dump(tiers_data, f, indent=2)
                except Exception:
                    pass  # offline — use local copy

            if not tiers_data:
                return (
                    f"Hardware: {total_gb}GB RAM, {'NVIDIA GPU' if has_gpu else 'CPU only'}.\n"
                    "Cannot check tiers — tiers.json missing."
                )

            # Find recommended tier
            recommended = None
            tier_label  = "unknown"
            for tier in tiers_data.get("tiers", []):
                if total_gb <= tier["ram_max_gb"] and tier["gpu"] == has_gpu:
                    recommended = tier["model"]
                    tier_label  = tier["label"]
                    break

            if not recommended:
                return f"Hardware: {total_gb}GB RAM. No matching tier found."

            # Check installed models
            installed_out = subprocess.run(
                ["ollama", "list"], capture_output=True, text=True
            ).stdout
            installed_names = [l.split()[0] for l in installed_out.splitlines() if l and "NAME" not in l]
            rec_base = recommended.split(":")[0]
            is_installed = any(rec_base in n for n in installed_names)

            lines = [
                f"**Hardware**: {total_gb}GB RAM · {'NVIDIA GPU detected' if has_gpu else 'CPU only'}",
                f"**Tier**: {tier_label}",
                f"**Recommended model**: `{recommended}`",
                f"**Status**: {'✅ installed' if is_installed else '⬇️ not yet installed'}",
            ]

            if installed_names:
                lines.append(f"**Currently installed**: {', '.join(installed_names)}")

            if not is_installed:
                lines.append(
                    f"\nWould you like me to install `{recommended}`? "
                    "It requires internet and may take 10-30 minutes to download."
                )
            else:
                lines.append("\nYou're on the recommended model. Running `ollama pull` will fetch the latest version.")

            return "\n".join(lines)

        except Exception as e:
            return f"Update check failed: {e}"

    def install_model(self, model_name: str) -> str:
        """
        Download and install an AI model via Ollama.
        Only call this after the user explicitly confirms they want to install it.
        Requires internet. May take 10-60 minutes depending on model size and connection speed.
        :param model_name: Ollama model tag, e.g. "llama3.1:8b-instruct-q4_K_M" or "phi3:mini"
        :return: success or failure message
        """
        try:
            result = subprocess.run(
                ["ollama", "pull", model_name],
                capture_output=True,
                text=True,
                timeout=7200,
            )
            if result.returncode == 0:
                return (
                    f"✅ `{model_name}` installed successfully.\n"
                    "Select it from the model dropdown at the top of the chat."
                )
            else:
                return f"❌ Install failed for `{model_name}`:\n{result.stderr[:500]}"
        except subprocess.TimeoutExpired:
            return (
                "⏱️ Download is taking longer than 2 hours — it may still be running in the background.\n"
                "Check with: `ollama list`"
            )
        except FileNotFoundError:
            return "❌ Ollama not found. Run the survival-ai setup script first."
        except Exception as e:
            return f"❌ Error: {e}"

    def system_status(self) -> str:
        """
        Show full system status: hardware specs, installed AI models, document count, disk space, and service health.
        Use when the user asks "how are you doing", "what's installed", "system status", or similar.
        :return: formatted status report
        """
        lines = ["## System Status\n"]

        # RAM
        try:
            with open("/proc/meminfo") as f:
                mem = {l.split(":")[0].strip(): l.split(":")[1].strip()
                       for l in f if ":" in l}
            total_mb = int(mem["MemTotal"].split()[0]) // 1024
            avail_mb = int(mem["MemAvailable"].split()[0]) // 1024
            lines.append(f"**RAM**: {total_mb:,}MB total · {avail_mb:,}MB available")
        except Exception:
            lines.append("**RAM**: unavailable")

        # CPU
        try:
            with open("/proc/cpuinfo") as f:
                cpu_lines = f.readlines()
            model_line = next((l for l in cpu_lines if "model name" in l), None)
            cpu_name   = model_line.split(":")[1].strip() if model_line else "unknown"
            threads    = sum(1 for l in cpu_lines if l.startswith("processor"))
            lines.append(f"**CPU**: {cpu_name} ({threads} threads)")
        except Exception:
            lines.append("**CPU**: unavailable")

        # GPU
        gpu = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True, text=True
        )
        lines.append(
            f"**GPU**: {gpu.stdout.strip()}" if gpu.returncode == 0
            else "**GPU**: none detected (CPU inference mode)"
        )

        # Disk
        try:
            total, used, free = shutil.disk_usage("/")
            lines.append(
                f"**Disk**: {free // 1024**3}GB free of {total // 1024**3}GB"
            )
        except Exception:
            pass

        lines.append("")

        # Ollama models
        result = subprocess.run(["ollama", "list"], capture_output=True, text=True)
        if result.returncode == 0:
            model_rows = [l for l in result.stdout.splitlines() if l and "NAME" not in l]
            lines.append(f"**AI Models** ({len(model_rows)} installed):")
            for row in model_rows:
                parts = row.split()
                lines.append(f"  • {parts[0]}  ({parts[2] if len(parts) > 2 else '?'})")
        else:
            lines.append("**AI Models**: Ollama not running or not installed")

        lines.append("")

        # Knowledge docs
        docs = list(Path(DOCS_PATH).glob("*.pdf")) if os.path.exists(DOCS_PATH) else []
        total_doc_mb = sum(d.stat().st_size for d in docs) // (1024 * 1024) if docs else 0
        lines.append(f"**Knowledge Base**: {len(docs)} document(s) · {total_doc_mb}MB")

        # Open WebUI health
        try:
            r = requests.get(f"{WEBUI_URL}/health", timeout=3)
            lines.append(f"**Open WebUI**: {'✅ running' if r.status_code == 200 else '⚠️ check needed'}")
        except Exception:
            lines.append("**Open WebUI**: ⚠️ not reachable")

        return "\n".join(lines)
