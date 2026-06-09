import os
import json

CONFIG_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")

DEFAULT_CONFIG = {
    "stt_engine": "vosk",
    "ollama_model": "llama3",
    "tts_voice": "default",
    "tts_rate": 180,
    "language": "en-us",
    "memory_enabled": True,
    "system_prompt": (
        "You are April, a helpful, friendly, and witty AI voice assistant. "
        "Speak naturally like a human in conversation. Keep your answers concise, "
        "direct, and engaging since they will be read out loud. "
        "You have access to local computer control actions. Use them to open apps, "
        "search the web, etc., by matching the user's intent."
    )
}

class ConfigManager:
    def __init__(self):
        self.config = DEFAULT_CONFIG.copy()
        self.load()

    def load(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    data = json.load(f)
                    self.config.update(data)
            except Exception as e:
                print(f"Error loading config: {e}")

    def save(self):
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(self.config, f, indent=4)
        except Exception as e:
            print(f"Error saving config: {e}")

    def get(self, key, default=None):
        return self.config.get(key, default)

    def set(self, key, value):
        self.config[key] = value
        self.save()

    def get_all(self):
        return self.config

config_manager = ConfigManager()
