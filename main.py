import os
import json
from dotenv import load_dotenv
from groq import Groq
from system_prompt import SYSTEM_PROMPT
from executor import run_script
from llm import agent_debugger
from patcher import main as patcher_main
from pathlib import Path

SCRIPT_PATH = "../Test bug/bug.py"

if __name__ == "__main__":
    # Exécute le script et récupère stdout/stderr
    command = ["python.exe", SCRIPT_PATH]
    stdout, stderr = run_script(command)

    # Lit le code source
    with open(SCRIPT_PATH, "r", encoding="utf-8") as f:
        code_source = f.read()

    # Appelle le LLM pour générer le patch
    patch_json = agent_debugger(code_source, stdout, stderr)
    print("Patch JSON généré par le LLM :")
    print(patch_json)

    # Écrit le patch dans un fichier temporaire
    patch_file = Path("patch.json")
    patch_file.write_text(json.dumps(patch_json, ensure_ascii=False, indent=2), encoding="utf-8")

    # Passe le fichier à patcher.py
    patcher_main(["--patch-file", str(patch_file), SCRIPT_PATH])
