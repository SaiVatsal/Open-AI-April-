import os
import sys
import zipfile
import urllib.request
import sounddevice as sd
import queue
import json
import threading
from vosk import Model, KaldiRecognizer

VOSK_MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
MODEL_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models")
VOSK_MODEL_PATH = os.path.join(MODEL_DIR, "vosk-model-small-en-us-0.15")

class SpeechToText:
    def __init__(self, sample_rate=16000):
        self.sample_rate = sample_rate
        self.audio_queue = queue.Queue()
        self.model = None
        self.recognizer = None
        self.running = False
        self.stream = None
        self.thread = None
        self.callback_on_transcript = None
        self.callback_on_final = None
        self.callback_on_status = None
        self.muted = False
        
    def log(self, message):
        if self.callback_on_status:
            self.callback_on_status(message)
        else:
            print(f"[STT] {message}")

    def ensure_model_downloaded(self):
        if os.path.exists(VOSK_MODEL_PATH):
            self.log("Vosk model found.")
            return
        
        os.makedirs(MODEL_DIR, exist_ok=True)
        zip_path = os.path.join(MODEL_DIR, "vosk-model.zip")
        
        self.log("Vosk model not found. Downloading (approx. 40MB)... This may take a moment.")
        try:
            # Custom download progress
            def progress_hook(count, block_size, total_size):
                percent = int(count * block_size * 100 / total_size)
                sys.stdout.write(f"\rDownloading model: {percent}%")
                sys.stdout.flush()
                
            urllib.request.urlretrieve(VOSK_MODEL_URL, zip_path, reporthook=progress_hook)
            self.log("\nDownload complete. Extracting model...")
            
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(MODEL_DIR)
                
            self.log("Extraction complete.")
            os.remove(zip_path)
        except Exception as e:
            self.log(f"Error downloading Vosk model: {e}")
            raise e

    def load_model(self):
        if self.model is not None:
            return
        self.ensure_model_downloaded()
        self.log("Loading Vosk model into memory...")
        self.model = Model(VOSK_MODEL_PATH)
        self.recognizer = KaldiRecognizer(self.model, self.sample_rate)
        self.log("Vosk model loaded successfully.")

    def reset(self):
        if self.recognizer:
            try:
                self.recognizer.Reset()
                self.log("Vosk recognizer reset.")
            except Exception as e:
                self.log(f"Failed to reset recognizer: {e}")

    def _audio_callback(self, indata, frames, time, status):
        """This is called for each audio block by sounddevice."""
        if status:
            self.log(f"Audio stream status warning: {status}")
        if not self.muted:
            self.audio_queue.put(bytes(indata))

    def start_listening(self, on_transcript, on_final, on_status=None):
        if self.running:
            return
        
        self.callback_on_transcript = on_transcript
        self.callback_on_final = on_final
        self.callback_on_status = on_status
        
        try:
            self.load_model()
        except Exception as e:
            self.log(f"Failed to initialize STT model: {e}")
            return False
        
        self.running = True
        self.audio_queue = queue.Queue()
        
        # Start the sounddevice input stream
        try:
            self.stream = sd.RawInputStream(
                samplerate=self.sample_rate, 
                blocksize=2000, 
                dtype='int16', 
                channels=1, 
                callback=self._audio_callback
            )
            self.stream.start()
            self.log("Microphone stream started.")
        except Exception as e:
            self.log(f"Failed to open microphone: {e}")
            self.running = False
            return False
        
        # Start processing thread
        self.thread = threading.Thread(target=self._process_audio, daemon=True)
        self.thread.start()
        return True

    def stop_listening(self):
        if not self.running:
            return
        
        self.running = False
        
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception as e:
                self.log(f"Error closing stream: {e}")
            self.stream = None
            
        if self.thread:
            self.thread.join(timeout=2.0)
            self.thread = None
            
        self.log("Speech recognition stopped.")

    def _process_audio(self):
        while self.running:
            try:
                # Retrieve audio block from queue with a timeout to keep checking running flag
                data = self.audio_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if self.recognizer.AcceptWaveform(data):
                result_json = self.recognizer.Result()
                result = json.loads(result_json)
                text = result.get("text", "").strip()
                if text and self.callback_on_final:
                    self.callback_on_final(text)
            else:
                partial_json = self.recognizer.PartialResult()
                partial = json.loads(partial_json)
                partial_text = partial.get("partial", "").strip()
                if partial_text and self.callback_on_transcript:
                    self.callback_on_transcript(partial_text)
                    
        # Process any remaining text in recognizer
        final_json = self.recognizer.FinalResult()
        final = json.loads(final_json)
        text = final.get("text", "").strip()
        if text and self.callback_on_final:
            self.callback_on_final(text)
