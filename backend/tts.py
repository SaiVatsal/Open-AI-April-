import threading
import queue
import time
import re
import os
import sys
import ctypes
import pyttsx3
from backend.config import config_manager

class TextToSpeech:
    def __init__(self):
        self.speech_queue = queue.Queue()
        self.worker_thread = None
        self.running = False
        self.speaking = False
        self.sentence_buffer = ""
        self.engine = None
        self.state_callback = None
        self.lock = threading.Lock()
        self.interrupted = False
        self.voices = []

    def log(self, msg):
        print(f"[TTS] {msg}")

    def set_state_callback(self, callback):
        self.state_callback = callback

    def start_worker(self):
        if self.running:
            return
        self.running = True
        self.worker_thread = threading.Thread(target=self._speech_worker, daemon=True)
        self.worker_thread.start()
        self.log("Speech worker thread started.")

    def stop_worker(self):
        self.running = False
        self.speech_queue.put(None)  # Sentinel to stop worker
        if self.worker_thread:
            self.worker_thread.join(timeout=2.0)
            self.worker_thread = None

    def get_voices(self):
        engine_type = config_manager.get("tts_engine", "pyttsx3")
        if engine_type == "edge-tts":
            return [
                {"id": "en-US-EmmaNeural", "name": "Gemini Nova (Natural - Female)", "gender": "Female", "languages": ["en"]},
                {"id": "en-US-AnaNeural", "name": "April Natural (Ana - Female)", "gender": "Female", "languages": ["en"]},
                {"id": "en-US-JennyNeural", "name": "April Natural (Jenny - Female)", "gender": "Female", "languages": ["en"]},
                {"id": "en-US-GuyNeural", "name": "April Natural (Guy - Male)", "gender": "Male", "languages": ["en"]},
                {"id": "en-US-BrianNeural", "name": "April Natural (Brian - Male)", "gender": "Male", "languages": ["en"]}
            ]
        return self.voices

    def _speech_worker(self):
        # Initialize pyttsx3 inside the thread to avoid COM apartment thread issues on Windows
        try:
            self.engine = pyttsx3.init()
            # Query voices inside correct COM thread
            self.voices = []
            voices = self.engine.getProperty('voices')
            for idx, voice in enumerate(voices):
                langs = []
                if voice.languages:
                    for l in voice.languages:
                        if isinstance(l, bytes):
                            langs.append(l.decode('utf-8', errors='ignore'))
                        elif isinstance(l, str):
                            langs.append(l)
                self.voices.append({
                    "id": str(voice.id),
                    "name": str(voice.name),
                    "languages": langs,
                    "gender": str(voice.gender) if voice.gender else "unknown",
                    "index": idx
                })
            self.log(f"Loaded {len(self.voices)} voices in COM thread.")
        except Exception as e:
            self.log(f"Failed to initialize pyttsx3 engine: {e}")
            self.running = False
            return

        while self.running:
            try:
                item = self.speech_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if item is None:  # Sentinel
                break

            # Process speech item
            self.speaking = True
            if self.state_callback:
                self.state_callback("speaking", item)

            try:
                engine_type = config_manager.get("tts_engine", "pyttsx3")
                self.interrupted = False
                
                if engine_type == "edge-tts":
                    import tempfile
                    import asyncio
                    import subprocess
                    
                    voice_id = config_manager.get("tts_voice", "en-US-EmmaNeural")
                    if voice_id == "default" or "HKEY" in voice_id or "\\" in voice_id:
                        voice_id = "en-US-EmmaNeural"
                        
                    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as temp_mp3:
                        temp_path = temp_mp3.name
                        
                    async def save_speech():
                        import edge_tts
                        communicate = edge_tts.Communicate(item, voice_id)
                        await communicate.save(temp_path)
                        
                    try:
                        loop = asyncio.new_event_loop()
                        asyncio.set_event_loop(loop)
                        loop.run_until_complete(save_speech())
                        loop.close()
                        
                        if not self.interrupted and os.path.exists(temp_path):
                            self.log(f"Speaking (Edge-TTS: {voice_id}): '{item}'")
                            if os.name == 'nt':
                                ctypes.windll.winmm.mciSendStringW(f"open \"{temp_path}\" type mpegvideo alias tts_audio", None, 0, 0)
                                ctypes.windll.winmm.mciSendStringW("play tts_audio wait", None, 0, 0)
                                ctypes.windll.winmm.mciSendStringW("close tts_audio", None, 0, 0)
                            elif sys.platform == "darwin":
                                subprocess.run(["afplay", temp_path])
                            else:
                                subprocess.run(["mpg123", temp_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except Exception as ex:
                        self.log(f"Edge-TTS synthesis error: {ex}")
                    finally:
                        try:
                            if os.path.exists(temp_path):
                                os.remove(temp_path)
                        except:
                            pass
                else:
                    # Apply current settings from config for pyttsx3
                    rate = config_manager.get("tts_rate", 180)
                    voice_id = config_manager.get("tts_voice", "default")
                    
                    self.engine.setProperty('rate', rate)
                    
                    if voice_id != "default":
                        self.engine.setProperty('voice', voice_id)

                    if not self.interrupted:
                        self.log(f"Speaking (Local): '{item}'")
                        self.engine.say(item)
                        self.engine.runAndWait()
            except Exception as e:
                self.log(f"Speech error: {e}")
            finally:
                self.speaking = False
                if self.state_callback:
                    self.state_callback("idle", None)
                self.speech_queue.task_done()

    def speak(self, text_chunk):
        """
        Receives stream tokens from LLM and buffers them.
        When a sentence-ending punctuation is found, it sends the sentence to the speech queue.
        """
        with self.lock:
            self.sentence_buffer += text_chunk
            
            # Simple sentence splitting: search for ., !, ? followed by space or end of string
            sentences = re.split(r'(?<=[.!?])\s+', self.sentence_buffer)
            
            # The last element is the remaining incomplete sentence
            if len(sentences) > 1:
                for sentence in sentences[:-1]:
                    s = sentence.strip()
                    if s:
                        # Clean bracketed tags from the sentence (e.g. [ACTION: ...], [MEMORIZE: ...])
                        s_clean = re.sub(r'\[.*?\]', '', s).strip()
                        if s_clean:
                            self.speech_queue.put(s_clean)
                self.sentence_buffer = sentences[-1]

    def flush(self):
        """Forces speaking any remaining text in the buffer."""
        with self.lock:
            s = self.sentence_buffer.strip()
            if s:
                # Clean bracketed tags from the remaining text
                s_clean = re.sub(r'\[.*?\]', '', s).strip()
                if s_clean:
                    self.speech_queue.put(s_clean)
            self.sentence_buffer = ""

    def stop(self):
        """Interrupts any current speech and clears the queue."""
        self.interrupted = True
        
        # Clear queue
        while not self.speech_queue.empty():
            try:
                self.speech_queue.get_nowait()
                self.speech_queue.task_done()
            except queue.Empty:
                break
                
        # Stop pyttsx3 engine
        if self.engine:
            try:
                self.engine.stop()
            except Exception as e:
                self.log(f"Error stopping engine: {e}")

        # Send status update
        self.speaking = False
        if self.state_callback:
            self.state_callback("idle", None)
        self.log("Speech interrupted and queue cleared.")
