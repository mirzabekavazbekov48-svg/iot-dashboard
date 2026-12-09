import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import requests
from bs4 import BeautifulSoup

# Configuration (Task 2 & Task 3)
OLLAMA_URL = "http://127.0.0.1:11434"
EMBED_MODEL = "nomic-embed-text"
CODING_MODEL = "ollama_chat/qwen2.5-coder:3b"

DATABASE = Path("knowledge.json")
CONTEXT = Path("rag_context.md")

CHUNK_SIZE = 1200
TOP_K = 2
MAX_ATTEMPTS = 3

# Application source files & MQTT parameters
APP_FILES = ["app.py", "templates/index.html", "test_app.py"]
MQTT_CONFIG = {
    "broker": "192.168.232.253",
    "port": 1883,
    "topics": [
        "arduino/thermo",
        "arduino/distance",
        "arduino/knob",
        "arduino/movement",
        "arduino/buttons",
    ],
}

# Technical documentation for IoT Dashboard (Task 2)
DOCUMENTATION = [
    "https://pypi.org/project/paho-mqtt/",
    "https://flask.palletsprojects.com/en/stable/quickstart/",
    "https://docs.python.org/3.12/library/json.html",
    "https://docs.python.org/3.12/library/threading.html",
    "https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch",
    "https://docs.pytest.org/en/stable/how-to/assert.html",
    "https://flask.palletsprojects.com/en/stable/testing/",
]

os.chdir(Path(__file__).resolve().parent)
os.environ["OLLAMA_API_BASE"] = OLLAMA_URL


def embed(texts):
    response = requests.post(
        OLLAMA_URL + "/api/embed",
        json={"model": EMBED_MODEL, "input": texts},
        timeout=300,
    )
    response.raise_for_status()
    return response.json()["embeddings"]


def build_knowledge():
    records = []
    headers = {"User-Agent": "Mozilla/5.0"}

    for url in DOCUMENTATION:
        print("Downloading:", url)
        response = requests.get(url, headers=headers, timeout=60)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        for tag in soup.select("script, style, nav, header, footer"):
            tag.decompose()

        main = soup.find("main") or soup.body
        text = main.get_text(" ", strip=True)

        chunks = [
            text[i : i + CHUNK_SIZE]
            for i in range(0, len(text), CHUNK_SIZE - 200)
        ]

        for start in range(0, len(chunks), 16):
            batch = chunks[start : start + 16]
            vectors = embed(["search_document: " + chunk for chunk in batch])
            for chunk, vector in zip(batch, vectors):
                records.append({"source": url, "text": chunk, "embedding": vector})

    DATABASE.write_text(json.dumps(records), encoding="utf-8")
    print("Indexed chunks:", len(records))


def retrieve(task):
    records = json.loads(DATABASE.read_text(encoding="utf-8"))
    query = np.array(embed(["search_query: " + task])[0])
    vectors = np.array([record["embedding"] for record in records])

    scores = (vectors @ query) / (
        np.linalg.norm(vectors, axis=1) * np.linalg.norm(query) + 1e-12
    )
    indexes = np.argsort(scores)[-TOP_K:][::-1]

    sections = ["# Retrieved Technical Documentation"]
    for index in indexes:
        record = records[index]
        print("Retrieved:", record["source"])
        sections.append("Source: " + record["source"] + "\n\n" + record["text"])

    CONTEXT.write_text("\n\n---\n\n".join(sections), encoding="utf-8")


def run(command):
    result = subprocess.run(
        command, capture_output=True, text=True, errors="replace"
    )
    output = result.stdout + result.stderr
    if output.strip():
        print(output)
    return result.returncode, output


def ensure_project_files():
    Path("templates").mkdir(exist_ok=True)
    starters = {
        "app.py": "# Flask IoT Dashboard\n",
        "templates/index.html": "<!doctype html>\n<html><body><h1>IoT Dashboard</h1></body></html>\n",
        "test_app.py": "# Pytest unit tests\n",
    }
    for file_path, content in starters.items():
        p = Path(file_path)
        if not p.exists() or p.stat().st_size == 0:
            p.write_text(content, encoding="utf-8")


def test_project():
    code, output = run([sys.executable, "-m", "py_compile", "app.py", "test_app.py"])
    if code != 0:
        return code, output

    code, output = run([sys.executable, "-m", "pytest", "-v"])
    if code != 0:
        return code, output

    return run(
        [
            sys.executable,
            "-c",
            "from app import app; "
            "c = app.test_client(); "
            "assert c.get('/').status_code == 200; "
            "r = c.get('/api/sensors'); "
            "assert r.status_code == 200 and isinstance(r.get_json(), dict)",
        ]
    )


def run_aider(target_file, message, extra_reads=None):
    env = {
        **os.environ,
        "LANG": "en_US.UTF-8",
        "LC_ALL": "en_US.UTF-8",
        "OLLAMA_API_BASE": OLLAMA_URL,
    }
    cmd = [
        "aider",
        "--model", CODING_MODEL,
        "--edit-format", "whole",
        "--map-tokens", "0",
        "--no-analytics",
        "--no-auto-commits",
        "--no-dirty-commits",
        "--no-detect-urls",
        "--yes-always",
        "--read", str(CONTEXT),
    ]
    for read_file in extra_reads or []:
        cmd.extend(["--read", read_file])
    cmd.extend(["--message", message, target_file])
    return subprocess.run(cmd, env=env).returncode


def generate_code(task):
    steps = [
        ("app.py", [], f"Implement ONLY app.py for this task:\n{task}"),
        ("templates/index.html", ["app.py"], f"Implement ONLY templates/index.html for this task:\n{task}"),
        ("test_app.py", ["app.py"], f"Implement ONLY pytest unit tests in test_app.py matching app.py for this task:\n{task}"),
    ]
    for target_file, reads, msg in steps:
        code = run_aider(target_file, msg, reads)
        if code != 0:
            return code
    return 0


def main():
    if "--index" in sys.argv:
        build_knowledge()
        return

    if "--retrieve" in sys.argv:
        query = " ".join(sys.argv[2:]) or "MQTT client subscribe threading Lock Flask JSON API"
        retrieve(query)
        return

    code, status = run(["git", "status", "--porcelain"])
    if code != 0 or status.strip():
        print("Start with a clean Git working tree.")
        return

    if not DATABASE.exists():
        build_knowledge()

    ensure_project_files()

    task = input("\nEnter development task: ")
    if not task.strip():
        return

    print("\nRetrieving documentation...")
    retrieve(task)

    mqtt_info = (
        f"MQTT Broker: {MQTT_CONFIG['broker']}:{MQTT_CONFIG['port']}, "
        f"Topics: {', '.join(MQTT_CONFIG['topics'])}."
    )
    prompt = f"{task}\n{mqtt_info}\nOutput complete working code."

    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"\nAttempt {attempt}/{MAX_ATTEMPTS}")
        code = generate_code(prompt)
        if code != 0:
            print("Aider execution failed.")
            return

        code, output = test_project()
        if code == 0:
            print("\nAll automated checks passed.")
            break

        prompt = (
            f"{task}\n{mqtt_info}\n"
            "Fix these test/syntax errors:\n"
            + output[-2500:]
        )
    else:
        print("Maximum correction attempts reached.")
        print("Changes were not pushed to GitHub.")
        return

    run(["git", "diff", "--", *APP_FILES])
    answer = input("\nCommit and push changes to GitHub? (y/n): ")
    if answer.lower() != "y":
        print("Changes remain local.")
        return

    commands = [
        ["git", "add", *APP_FILES, "requirements.txt", "Dockerfile", "Jenkinsfile", ".gitignore", "agent.py"],
        ["git", "commit", "-m", "RAG agent: " + task[:60]],
        ["git", "push", "origin", "main"],
    ]
    for command in commands:
        code, output = run(command)
        if code != 0:
            print("Git operation failed.")
            return

    print("Code pushed successfully.")
    print("Jenkins will detect the repository update.")


if __name__ == "__main__":
    main()
