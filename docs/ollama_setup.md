# Ollama setup (Windows)

Ollama runs the AI model on your own computer. Nothing is sent to the internet when the system is working.

## 1. Install
1. Download the installer from https://ollama.com/download (Windows).
2. Run `OllamaSetup.exe`. Ollama starts in the background (look for the llama icon near the clock).

## 2. Download the model (about 2 GB, needs internet once)
```powershell
ollama --version
ollama pull qwen2.5:3b
ollama list
```

## 3. Try it
```powershell
ollama run qwen2.5:3b "Say hello in one sentence"
```
Type `/bye` to leave the chat.

## 4. Check it from the project
```powershell
venv\Scripts\activate
python manage.py check_llm --quick   # is Ollama running and is the model installed?
python manage.py check_llm           # also sends two test questions and shows the speed
```
Or open the admin page **AI engine** in the sidebar and click **Run test**.

## Which model?
| Model | Size | Use |
|---|---|---|
| `qwen2.5:3b` (default) | ~2 GB | Daily use. Good instructions and JSON, many languages |
| `qwen2.5:7b` | ~4.7 GB | Better answers, but 2-3x slower on a CPU |
| `llama3.2:3b` | ~2 GB | Backup option |

Change the model by editing `OLLAMA_MODEL=` in `.env`, then run `ollama pull <name>`.

## Troubleshooting
| Problem | Fix |
|---|---|
| `ollama` is not recognised | Close and reopen PowerShell. If it still fails, reinstall Ollama |
| "Ollama is not running" | Open the Ollama app from the Start menu, or run `ollama serve` |
| "model ... is not installed" | `ollama pull qwen2.5:3b` |
| The first answer takes very long | The model is loading into memory. Later answers are faster |
| Answers time out | Raise `LLM_TIMEOUT` in `.env` (for example 240), close other heavy programs |
| Not enough disk space on C: | Set the Windows environment variable `OLLAMA_MODELS` to a folder on another drive, restart Ollama, pull again |

## Security notes
* Keep Ollama on its default address (127.0.0.1). Do **not** set `OLLAMA_HOST=0.0.0.0`: that would let other computers use your AI.
* The project refuses to start talking to any address that is not on this computer.
