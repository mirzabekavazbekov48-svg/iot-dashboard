import shutil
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
CODING_MODEL = "ollama_chat/qwen2.5-coder:7b"

DATABASE = Path("knowledge.json")
CONTEXT = Path("rag_context.md")

CHUNK_SIZE = 1200
TOP_K = 2
MAX_ATTEMPTS = 3

# Application source files, dependencies & MQTT parameters (Task 3)
APP_FILES = ["app.py", "templates/index.html", "test_app.py"]
DEPENDENCIES = ["Flask", "paho-mqtt", "pytest"]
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

# Step-by-step development prompts for 3B local model (Task 3)
PROMPT_TEMPLATES = {
    "app.py": (
        "Write ONLY app.py for a Flask IoT dashboard.\n"
        "Requirements:\n"
        "- Define app = Flask(__name__), lock = threading.Lock()\n"
        "- Define TOPICS = ['arduino/thermo', 'arduino/distance', 'arduino/knob', 'arduino/movement', 'arduino/buttons']\n"
        "- Define sensor_data = {t: None for t in TOPICS} and mqtt_connected = False\n"
        "- Define handle_mqtt_message(topic, payload): if topic not in sensor_data return; parse JSON with json.loads(payload) inside try/except (ValueError, TypeError); update sensor_data[topic] under with lock:\n"
        "- Define 5-arg callbacks on_connect(client, userdata, flags, rc, props) setting mqtt_connected = True and calling client.subscribe([(t, 0) for t in TOPICS]), on_disconnect(client, userdata, flags, rc, props) setting mqtt_connected = False, and on_message(client, userdata, msg) calling handle_mqtt_message(msg.topic, msg.payload.decode('utf-8', errors='replace'))\n"
        "- Create app.mqttc = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2), assign callbacks, and inside try/except call app.mqttc.connect_async('192.168.232.253', 1883, 60) and app.mqttc.loop_start()\n"
        "- Route GET / returns render_template('index.html')\n"
        "- Route GET /api/sensors returns jsonify({'connected': mqtt_connected, 'sensors': sensor_data}) under with lock:\n"
        "- Run app.run(host='0.0.0.0', port=5000) under if __name__ == '__main__':"
    ),
    "templates/index.html": "Write self-contained HTML5 in templates/index.html with inline <style> and inline <script> (do NOT create app.js). Show id=status and 5 sensor cards (arduino/thermo, arduino/distance, arduino/knob, arduino/movement, arduino/buttons) updated every 1000ms via fetch('/api/sensors') using JSON.stringify for objects.",
    "test_app.py": (
        "Write ONLY pytest unit tests in test_app.py.\n"
        "CRITICAL RULES:\n"
        "- NEVER import requests, NEVER call connect(), NEVER open network sockets.\n"
        "- Import app, sensor_data, handle_mqtt_message from app.\n"
        "- Use client = app.test_client() for HTTP tests and response.get_json() (NOT response.json()).\n"
        "- Write 5 tests:\n"
        "  1. test_valid_mqtt_message: call handle_mqtt_message('arduino/thermo', '{\"value\": 24.5}') and assert sensor_data['arduino/thermo'] == {'value': 24.5}\n"
        "  2. test_invalid_json_message: call handle_mqtt_message('arduino/thermo', 'not-json') and prev = sensor_data['arduino/thermo'], call handle_mqtt_message('arduino/thermo', 'not-json'), and assert sensor_data['arduino/thermo'] == prev\n"
        "  3. test_unsupported_topic: call handle_mqtt_message('arduino/unknown', '{\"x\": 1}') and assert 'arduino/unknown' not in sensor_data\n"
        "  4. test_index_route: assert app.test_client().get('/').status_code == 200\n"
        "  5. test_api_sensors_route: r = app.test_client().get('/api/sensors'); assert r.status_code == 200; data = r.get_json(); assert 'connected' in data and 'sensors' in data"
    ),
}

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
            "r0 = c.get('/'); assert r0.status_code == 200 and b'/api/sensors' in r0.data; "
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
    rc = subprocess.run(cmd, env=env).returncode
    stray = Path("path/to/templates/index.html")
    if stray.exists():
        shutil.move(str(stray), "templates/index.html")
        shutil.rmtree("path", ignore_errors=True)
    Path("app.js").unlink(missing_ok=True)
    if Path("path/to/templates/index.html").exists(): shutil.move("path/to/templates/index.html", "templates/index.html"); shutil.rmtree("path", ignore_errors=True)
    return rc


def generate_code(task, error_feedback=""):
    extra_note = f"\nFix these errors from previous run:\n{error_feedback}" if error_feedback else ""
    if "index.html" in task.lower():
        steps = [("templates/index.html", ["app.py"], f"User task: {task}\n{PROMPT_TEMPLATES['templates/index.html']}")]
    else:
        steps = [
            ("app.py", [], f"User task: {task}\n{PROMPT_TEMPLATES['app.py']}{extra_note}"),
            ("templates/index.html", ["app.py"], f"User task: {task}\n{PROMPT_TEMPLATES['templates/index.html']}"),
            ("test_app.py", ["app.py"], f"User task: {task}\n{PROMPT_TEMPLATES['test_app.py']}{extra_note}"),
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

    error_feedback = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"\nAttempt {attempt}/{MAX_ATTEMPTS}")
        code = generate_code(task, error_feedback)
        if code != 0:
            print("Aider execution failed.")
            return

        code, output = test_project()
        if code == 0:
            print("\nAll automated checks passed.")
            break

        error_feedback = output[-2500:]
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
