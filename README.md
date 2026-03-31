# Alpha — RL-Based AV Evasion Trainer

A Reinforcement Learning framework that automatically discovers the best combination of shellcode loader, fake certificate identity, and XOR key to minimise antivirus detection scores.

> **Platform:** Kali Linux  
> **Note:** Requires LitterBox sandbox on a Windows VM.

---

## Quick Start

```bash
# 1. Clone / extract project
cd Alpha_API

# 2. Install Python dependencies
pip install -r requirements.txt

# 3. Configure (copy and edit .env.example)
cp .env.example .env
export $(cat .env | xargs)

# 4. Start the API server
python app.py
# → Listening on http://0.0.0.0:5000
```

---

## Project Structure

```
Alpha_API/
├── app.py                  # Flask REST API server (main entry point)
├── train.py                # EvasionTrainer class (RL training loop)
├── config.py               # All settings — env-var driven, no hardcoded paths
├── requirements.txt
├── .env.example
├── API_DOCS.md             # Full API documentation
│
├── agents/
│   └── q_agent.py          # Q-Learning agent (epsilon-greedy)
│
├── utils/
│   ├── generator.py        # Payload generation pipeline
│   └── sandbox.py          # LitterBox sandbox interface
│
├── loaders/                # C++ shellcode injection templates
│   ├── mokingjay.cpp
│   ├── apc.cpp
│   ├── earlybird.cpp
│   ├── original.cpp
│   └── classic_code_injection_api_obfuscation.cpp
│
└── outputs/                # All generated files (nothing goes to /tmp)
    ├── generated_payloads/
    ├── best_payloads/
    ├── models/
    ├── history/
    └── workdir/            # Temporary compile dirs (auto-cleaned)
```

---

## API Overview

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Health check |
| GET / POST | `/config` | View / update runtime configuration |
| GET | `/loaders` | List available loaders |
| GET | `/certificates` | List available certificate identities |
| POST | `/payload/generate` | Generate a payload with chosen loader/cert/key |
| GET | `/payload/list` | List all generated EXEs |
| GET | `/payload/download/<file>` | Download a generated EXE |
| DELETE | `/payload/<file>` | Delete a generated EXE |
| POST | `/sandbox/analyze` | Submit payload to LitterBox |
| POST | `/train/start` | Start RL training (background) |
| GET | `/train/status/<job_id>` | Poll training job status |
| GET | `/train/history` | View training history |
| GET | `/model/list` | List saved model checkpoints |
| GET | `/model/best` | View best trained config |
| POST | `/model/load` | Inspect a specific checkpoint |
| POST | `/predict/best-payload` | Generate optimal payload from trained model |

See **API_DOCS.md** for full request/response details.

---

## Configuration

All config is driven by environment variables (see `.env.example`):

| Variable | Default | Description |
|---|---|---|
| `LHOST` | `10.1.93.37` | Attacker IP for reverse shell |
| `LPORT` | `4444` | Listener port |
| `LITTERBOX_API` | `http://172.16.80.128:1337` | LitterBox URL |
| `FLASK_PORT` | `5000` | API server port |
| `EPISODES` | `7` | Training episodes |

Or update them live via `POST /config` without restarting.

---

## System Requirements

- Kali Linux
- `msfvenom` (Metasploit)
- `x86_64-w64-mingw32-g++` (MinGW)
- `openssl`
- `osslsigncode`
- [LitterBox](https://github.com/BlackSnufkin/LitterBox) on a Windows VM
