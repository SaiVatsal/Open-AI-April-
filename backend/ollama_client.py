import requests
import json
import subprocess
import time
import os
from backend.config import config_manager

OLLAMA_HOST = "http://localhost:11434"

class OllamaClient:
    def __init__(self):
        self.host = OLLAMA_HOST

    def log(self, msg):
        print(f"[Ollama] {msg}")

    def is_running(self):
        try:
            response = requests.get(f"{self.host}/api/tags", timeout=2)
            return response.status_code == 200
        except requests.exceptions.ConnectionError:
            return False

    def ensure_running(self):
        if self.is_running():
            return True

        self.log("Ollama is not running. Attempting to start Ollama server...")
        try:
            creation_flags = 0
            if os.name == 'nt':
                # CREATE_NO_WINDOW
                creation_flags = 0x08000000
                
            # Try to run "ollama serve"
            subprocess.Popen(
                ["ollama", "serve"], 
                stdout=subprocess.DEVNULL, 
                stderr=subprocess.DEVNULL, 
                creationflags=creation_flags
            )
            
            # Wait up to 10 seconds for it to start
            for i in range(10):
                time.sleep(1.0)
                if self.is_running():
                    self.log("Ollama server started successfully.")
                    return True
                self.log("Waiting for Ollama to start...")
            
            self.log("Ollama serve command launched, but still not responding. It may be downloading models or starting up slowly.")
            return False
        except Exception as e:
            self.log(f"Failed to start Ollama server: {e}")
            return False

    def list_models(self):
        """Returns list of local model names."""
        if not self.ensure_running():
            return []
        try:
            response = requests.get(f"{self.host}/api/tags", timeout=5)
            if response.status_code == 200:
                models_data = response.json().get("models", [])
                # Extract simple names
                names = [m["name"] for m in models_data]
                # Also format names to strip tag if it's :latest, e.g. "llama3:latest" -> "llama3"
                return names
            return []
        except Exception as e:
            self.log(f"Error listing models: {e}")
            return []

    def pull_model(self, model_name, progress_callback=None):
        """Pulls a model from the Ollama library. Runs in a streaming fashion."""
        if not self.ensure_running():
            raise Exception("Ollama is not running")

        url = f"{self.host}/api/pull"
        data = {"name": model_name, "stream": True}
        
        try:
            response = requests.post(url, json=data, stream=True, timeout=300)
            for line in response.iter_lines():
                if line:
                    status_data = json.loads(line)
                    status = status_data.get("status", "")
                    completed = status_data.get("completed", 0)
                    total = status_data.get("total", 0)
                    
                    progress_msg = status
                    if total > 0:
                        pct = int(completed * 100 / total)
                        progress_msg = f"{status}: {pct}%"
                    
                    if progress_callback:
                        progress_callback(progress_msg)
                    else:
                        print(f"\r[Ollama Pull] {progress_msg}", end="")
            print()
            return True
        except Exception as e:
            self.log(f"Error pulling model: {e}")
            return False

    def chat_stream(self, messages, model=None, on_token_callback=None):
        """
        Sends chat history to Ollama and streams the response tokens back.
        """
        if not self.ensure_running():
            yield "Error: Ollama is not running."
            return

        if not model:
            model = config_manager.get("ollama_model", "llama3")

        # Fallback to first available model if current is not pulled
        models = self.list_models()
        if models and model not in models:
            # check if there's a tag variation
            matched = False
            for m in models:
                if m.startswith(model + ":") or model.startswith(m + ":"):
                    model = m
                    matched = True
                    break
            if not matched and len(models) > 0:
                self.log(f"Requested model '{model}' not found. Falling back to '{models[0]}'")
                model = models[0]

        url = f"{self.host}/api/chat"
        payload = {
            "model": model,
            "messages": messages,
            "stream": True
        }

        try:
            response = requests.post(url, json=payload, stream=True, timeout=(5, 300))
            if response.status_code != 200:
                yield f"Error: Ollama returned status code {response.status_code}"
                return
                
            for line in response.iter_lines():
                if line:
                    chunk = json.loads(line)
                    message = chunk.get("message", {})
                    token = message.get("content", "")
                    if token:
                        if on_token_callback:
                            on_token_callback(token)
                        yield token
        except Exception as e:
            self.log(f"Error communicating with Ollama: {e}")
            yield f"\n[Error: {e}]"
            
ollama_client = OllamaClient()
