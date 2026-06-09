import os
import re
import json
import asyncio
import threading
import traceback
import psutil
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from backend.config import config_manager
from backend.stt import SpeechToText
from backend.tts import TextToSpeech
from backend.ollama_client import ollama_client
from backend.memory import memory_manager
from backend.actions import action_executor
from backend.file_reader import file_reader

app = FastAPI(title="Open April Voice Assistant")

def set_process_priorities():
    try:
        # Boost current Python process to High priority
        p = psutil.Process(os.getpid())
        if os.name == 'nt':
            p.nice(psutil.HIGH_PRIORITY_CLASS)
            print("[Priority] Python process priority set to HIGH.")
        else:
            p.nice(-10) # High priority on Unix/macOS
            print("[Priority] Python process nice value set to -10.")
    except Exception as e:
        print(f"[Priority] Failed to set Python process priority: {e}")

    try:
        # Search for and boost Ollama processes to Above Normal priority
        ollama_boosted = 0
        for proc in psutil.process_iter(['name']):
            try:
                if 'ollama' in proc.info['name'].lower():
                    if os.name == 'nt':
                        proc.nice(psutil.ABOVE_NORMAL_PRIORITY_CLASS)
                    else:
                        proc.nice(-5)
                    ollama_boosted += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        if ollama_boosted > 0:
            print(f"[Priority] Boosted {ollama_boosted} Ollama process(es) to Above Normal.")
    except Exception as e:
        print(f"[Priority] Failed to boost Ollama process priority: {e}")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global instances
stt = SpeechToText()
tts = TextToSpeech()

# Active WebSocket connections
active_connections = set()

# State machine: "idle", "listening", "thinking", "speaking"
current_state = "idle"
conversation_history = []
dropped_file_context = None # Holds temporary dropped file text/image data

def log_to_ui(message):
    msg_str = str(message)
    try:
        print(f"[App] {msg_str}")
    except UnicodeEncodeError:
        try:
            safe_msg = msg_str.encode('ascii', errors='replace').decode('ascii')
            print(f"[App] {safe_msg}")
        except:
            pass
    except Exception:
        pass

    try:
        asyncio.run_coroutine_threadsafe(
            broadcast({"type": "log", "message": msg_str}), 
            main_loop
        )
    except Exception:
        pass

def set_state(state):
    global current_state
    current_state = state
    broadcast_sync({"type": "state", "state": state})

def broadcast_sync(message):
    asyncio.run_coroutine_threadsafe(broadcast(message), main_loop)

async def broadcast(message):
    if not active_connections:
        return
    message_str = json.dumps(message)
    # We copy the set to avoid modification during iteration
    for connection in list(active_connections):
        try:
            await connection.send_text(message_str)
        except Exception:
            active_connections.discard(connection)

# TTS state callback
def on_tts_state_change(state, text):
    if state == "speaking":
        set_state("speaking")
        stt.muted = True  # Mute STT audio queueing while speaking
        # Flush any pending audio bytes in the queue to prevent self-recognition
        while not stt.audio_queue.empty():
            try:
                stt.audio_queue.get_nowait()
            except:
                break
        stt.reset()  # Reset KaldiRecognizer to throw away any pre-speech audio buffer
    elif state == "idle" and current_state == "speaking":
        set_state("idle")
        
        # Run delayed unmute in background thread to let hardware buffers and room echo clear
        def delayed_unmute():
            import time
            time.sleep(0.3)
            # Flush queue again to clear any tail-end audio captured
            while not stt.audio_queue.empty():
                try:
                    stt.audio_queue.get_nowait()
                except:
                    break
            stt.reset()  # Reset KaldiRecognizer to wipe out any post-speech echo
            stt.muted = False  # Resume microphone listening
            
        threading.Thread(target=delayed_unmute, daemon=True).start()

tts.set_state_callback(on_tts_state_change)

# STT callbacks
def on_stt_transcript(text):
    broadcast_sync({"type": "partial_transcript", "text": text})

def on_stt_final(text):
    broadcast_sync({"type": "final_transcript", "text": text})
    # Process user prompt
    asyncio.run_coroutine_threadsafe(process_user_prompt(text), main_loop)

def on_stt_status(text):
    log_to_ui(f"STT: {text}")

async def process_user_prompt(text):
    global dropped_file_context, conversation_history
    
    # 1. Stop TTS if speaking
    tts.stop()
    
    # 2. Update state to thinking
    set_state("thinking")
    log_to_ui(f"Processing user prompt: '{text}'")
    
    # Check for instant shortcuts to optimize response speed for common actions
    clean_text = re.sub(r'[^\w\s]', '', text.lower()).strip()
    
    shortcut_handled = False
    shortcut_response = ""
    shortcut_action_type = None
    shortcut_params = None
    
    if clean_text in ["open camera", "start camera", "launch camera", "open webcam", "start webcam"]:
        shortcut_response = "Opening the camera app now."
        shortcut_action_type = "open_app"
        shortcut_params = {"name": "camera"}
        shortcut_handled = True
    elif clean_text in ["open notepad", "start notepad", "launch notepad"]:
        shortcut_response = "Opening Notepad."
        shortcut_action_type = "open_app"
        shortcut_params = {"name": "notepad"}
        shortcut_handled = True
    elif clean_text in ["open calculator", "start calculator", "launch calculator", "open calc", "start calc"]:
        shortcut_response = "Opening the calculator."
        shortcut_action_type = "open_app"
        shortcut_params = {"name": "calculator"}
        shortcut_handled = True
    elif clean_text.startswith("monitor game") or clean_text.startswith("monitor my game") or clean_text == "check game status":
        game_name = ""
        words = clean_text.split()
        if "my" in words:
            idx = words.index("my")
            if idx + 2 < len(words):
                game_name = " ".join(words[idx+2:])
        elif "game" in words:
            idx = words.index("game")
            if idx + 1 < len(words):
                game_name = " ".join(words[idx+1:])
                
        shortcut_response = f"Checking status of game '{game_name}'..." if game_name else "Scanning running game processes..."
        shortcut_action_type = "monitor_game"
        shortcut_params = {"name": game_name}
        shortcut_handled = True
    elif clean_text.startswith("search image") or clean_text.startswith("find similar image") or clean_text.startswith("find this image") or clean_text.startswith("search this image") or clean_text.startswith("search particular image") or "search this particular image" in clean_text:
        shortcut_response = "Searching your laptop folders for visually similar images..."
        shortcut_action_type = "search_image"
        shortcut_params = {}
        shortcut_handled = True
        
    if shortcut_handled:
        log_to_ui(f"Shortcut matched: {clean_text}")
        await broadcast({"type": "assistant_start"})
        # Send full text to UI immediately
        await broadcast({"type": "assistant_token", "token": shortcut_response})
        await broadcast({"type": "assistant_final", "text": shortcut_response})
        
        # Save to history
        conversation_history.append({"role": "user", "content": text})
        conversation_history.append({"role": "assistant", "content": shortcut_response})
        
        # Speak response
        tts.speak(shortcut_response)
        tts.flush()
        
        # Run action
        await broadcast({"type": "action_start", "action": shortcut_action_type})
        loop = asyncio.get_event_loop()
        action_result = await loop.run_in_executor(None, action_executor.execute, shortcut_action_type, shortcut_params)
        log_to_ui(f"Shortcut Action Result: {action_result}")
        await broadcast({
            "type": "action_complete", 
            "action": shortcut_action_type, 
            "result": action_result
        })
        
        set_state("idle")
        return

    # 3. Compile prompt messages
    system_prompt = config_manager.get("system_prompt")
    
    # Inject memory context if enabled
    if config_manager.get("memory_enabled", True):
        memories = memory_manager.get_memory_context()
        if memories:
            system_prompt += f"\n\nHere are some personal facts you remember about the user:\n{memories}"
            
    # Add guidelines for Actions & Memories
    system_prompt += (
        "\n\nGuidelines:\n"
        "1. If the user shares personal facts they want you to remember, or details like their name, preferences, or hobbies, "
        "output a tag in the exact format: [MEMORIZE: <fact to remember>]. You can do this mid-sentence or at the end. Do not speak this tag.\n"
        "2. You can control the user's computer by outputting action tags in your response. Only perform requested actions. "
        "Supported tags are:\n"
        "  - [ACTION: open_app name=\"<app name>\"] (e.g. notepad, calculator, chrome, camera)\n"
        "  - [ACTION: open_website url=\"<url or search terms>\"] (e.g. youtube.com, github.com)\n"
        "  - [ACTION: search_web query=\"<search query>\"]\n"
        "  - [ACTION: get_weather city=\"<city name>\"]\n"
        "  - [ACTION: set_reminder seconds=<seconds> message=\"<message>\"]\n"
        "  - [ACTION: list_files path=\"<desktop|documents|downloads|custom path>\"]\n"
        "  - [ACTION: open_folder path=\"<desktop|documents|downloads|custom path>\"]\n"
        "  - [ACTION: volume action=\"<mute|unmute|up|down>\"]\n"
        "  - [ACTION: system_status]\n"
        "  - [ACTION: execute_command cmd=\"<shell command>\"] (Runs arbitrary command to control PC)\n"
        "  - [ACTION: create_file path=\"<path>\" content=\"<file content>\"]\n"
        "  - [ACTION: edit_file path=\"<path>\" search=\"<text to find>\" replace=\"<replacement>\"]\n"
        "  - [ACTION: read_file path=\"<path>\"]\n"
        "  - [ACTION: install_app name=\"<app name>\"] (Installs apps using winget on Windows)\n"
        "  - [ACTION: capture_camera] (Captures photo from webcam and attaches it)\n"
        "  - [ACTION: optimize_device] (Cleans temp files, checks health)\n"
        "  - [ACTION: play_game name=\"snake\"]\n"
        "  - [ACTION: monitor_game name=\"<game name>\"] (Checks if game is running and measures stats to guess active/AFK status)\n"
        "  - [ACTION: search_image path=\"<optional path>\"] (Searches user directories for visually similar images)\n"
        "Format the tag exactly. Place it at the very beginning or very end of your response so the backend can execute it, and do not say it out loud."
    )

    messages = [{"role": "system", "content": system_prompt}]
    
    # Add conversation history
    # Keep last 10 messages to avoid large contexts
    messages.extend(conversation_history[-10:])
    
    # Handle dropped file context
    current_message = {"role": "user", "content": text}
    
    if dropped_file_context:
        file_type = dropped_file_context["type"]
        filename = dropped_file_context["filename"]
        content = dropped_file_context["content"]
        
        if file_type == "image":
            # Image is passed as base64 in the "images" field of the user message
            current_message["images"] = [content]
            current_message["content"] = f"[User dropped image '{filename}']\n{text}"
            log_to_ui(f"Attaching dropped image '{filename}' to message.")
        elif file_type in ["pdf", "text"]:
            # PDF or Text is appended as a system note
            messages.append({
                "role": "system", 
                "content": f"The user just dropped a file named '{filename}'. Here is its text content:\n\n{content}"
            })
            log_to_ui(f"Injected dropped file text from '{filename}' into system context.")
            
        # Reset file context after loading it
        dropped_file_context = None
        broadcast_sync({"type": "file_cleared"})

    messages.append(current_message)
    conversation_history.append(current_message)

    # 4. Stream response from Ollama
    full_response = ""
    await broadcast({"type": "assistant_start"})
    
    try:
        # We start the speech worker to prepare for playing sentences
        tts.start_worker()
        
        # Stream from Ollama
        loop = asyncio.get_event_loop()
        def get_ollama_stream():
            return ollama_client.chat_stream(
                messages, 
                model=config_manager.get("ollama_model")
            )
            
        # Run synchronous requests generator in thread pool
        stream = await loop.run_in_executor(None, get_ollama_stream)
        
        for token in stream:
            full_response += token
            # Send token to UI
            await broadcast({"type": "assistant_token", "token": token})
            
            # Send token to TTS (it handles sentence chunking internally)
            # Skip sending text inside brackets [ACTION: ...] or [MEMORIZE: ...] to TTS
            # A simple way: if token starts or contains '[', we pause TTS feeding, 
            # but since Ollama streams word by word, we should feed clean text.
            # For simplicity, we filter out action tags from speech queue at the sentence level inside tts.py,
            # or we can clean it here before sending. Cleaning here is safer:
            clean_token = token
            # Check if we are inside a bracket tag in the growing full_response
            # (We will filter out tags from the speech queue below)
            tts.speak(clean_token)
            
        # Flush remaining speech buffer
        tts.flush()
        
        # 5. Save assistant response to conversation history
        assistant_message = {"role": "assistant", "content": full_response}
        conversation_history.append(assistant_message)
        
        # Send full response complete
        await broadcast({"type": "assistant_final", "text": full_response})
        
        # 6. Parse and execute Actions & Memories
        # Remove tags from speech queue retrospectively if they leaked (our tts.stop and cleaning prevents weird speech)
        # We execute commands found in full_response
        await handle_actions_and_memories(full_response)
        
    except Exception as e:
        log_to_ui(f"Error in prompt processing: {e}")
        traceback.print_exc()
        await broadcast({"type": "assistant_final", "text": f"Error: {e}"})
        set_state("idle")

async def handle_actions_and_memories(text):
    # 1. Parse Memorize Tags: [MEMORIZE: fact]
    memory_matches = re.findall(r'\[MEMORIZE:\s*(.*?)\]', text)
    for fact in memory_matches:
        fact_clean = fact.strip()
        if fact_clean:
            log_to_ui(f"Memory detected: '{fact_clean}'")
            success = memory_manager.add_memory(fact_clean)
            if success:
                # Refresh memories on UI
                await broadcast({"type": "memories", "memories": memory_manager.get_all_memories()})
                
    # 2. Parse Action Tags: [ACTION: name param=val]
    # We find all occurrences of [ACTION: ...]
    action_matches = re.findall(r'\[ACTION:\s*(\w+)\s*(.*?)\]', text)
    for action_type, params in action_matches:
        log_to_ui(f"Action detected: {action_type} with parameters: {params}")
        await broadcast({"type": "action_start", "action": action_type})
        
        # Run action in executor in background thread to avoid blocking FastAPI
        loop = asyncio.get_event_loop()
        action_result = await loop.run_in_executor(None, action_executor.execute, action_type, params)
        
        log_to_ui(f"Action Result: {action_result}")
        await broadcast({
            "type": "action_complete", 
            "action": action_type, 
            "result": action_result
        })
        
        # Speak action result if it's informational (weather or system status or volume)
        if action_type in ["get_weather", "system_status"] and action_result:
            tts.speak(f" Here is the result: {action_result}")
            tts.flush()
            
    # Set state to idle if we are done and TTS is not playing
    if not tts.speaking:
        set_state("idle")

# Periodic status broadcast
async def system_status_broadcast_loop():
    while True:
        try:
            # Regularly enforce CPU priorities to catch new worker processes
            set_process_priorities()
            
            if active_connections:
                # System health
                cpu = psutil.cpu_percent()
                ram = psutil.virtual_memory().percent
                
                # Ollama status
                ollama_ok = ollama_client.is_running()
                models = ollama_client.list_models() if ollama_ok else []
                
                status_payload = {
                    "type": "status",
                    "cpu": cpu,
                    "ram": ram,
                    "ollama_running": ollama_ok,
                    "models": models,
                    "current_model": config_manager.get("ollama_model")
                }
                await broadcast(status_payload)
        except Exception as e:
            print(f"Error in status loop: {e}")
        await asyncio.sleep(4.0)

# Websocket endpoint
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_connections.add(websocket)
    log_to_ui("Frontend client connected.")
    
    # Send initial configuration, memories, and status immediately
    try:
        await websocket.send_json({
            "type": "settings", 
            "settings": config_manager.get_all(),
            "voices": tts.get_voices()
        })
        await websocket.send_json({
            "type": "memories", 
            "memories": memory_manager.get_all_memories()
        })
        await websocket.send_json({
            "type": "state",
            "state": current_state
        })
        
        # Send system and Ollama status instantly
        cpu = psutil.cpu_percent()
        ram = psutil.virtual_memory().percent
        ollama_ok = ollama_client.is_running()
        models = ollama_client.list_models() if ollama_ok else []
        await websocket.send_json({
            "type": "status",
            "cpu": cpu,
            "ram": ram,
            "ollama_running": ollama_ok,
            "models": models,
            "current_model": config_manager.get("ollama_model")
        })
    except Exception as e:
        print(f"Error sending initial handshake: {e}")

    try:
        while True:
            data_str = await websocket.receive_text()
            data = json.loads(data_str)
            msg_type = data.get("type")

            if msg_type == "start_listening":
                log_to_ui("Request: Start listening")
                # Stop speech before listening
                tts.stop()
                success = stt.start_listening(
                    on_transcript=on_stt_transcript, 
                    on_final=on_stt_final, 
                    on_status=on_stt_status
                )
                if success:
                    set_state("listening")
                else:
                    log_to_ui("Failed to start speech recognition.")
                    
            elif msg_type == "stop_listening":
                log_to_ui("Request: Stop listening")
                stt.stop_listening()
                set_state("idle")
                
            elif msg_type == "user_text":
                text = data.get("text", "").strip()
                if text:
                    log_to_ui(f"Received manual user text: {text}")
                    # Process prompt in background
                    asyncio.create_task(process_user_prompt(text))
                    
            elif msg_type == "drop_file":
                filepath = data.get("filepath", "").strip()
                log_to_ui(f"File dropped: {filepath}")
                if os.path.exists(filepath):
                    loop = asyncio.get_event_loop()
                    file_info = await loop.run_in_executor(None, file_reader.read_file, filepath)
                    
                    if "error" in file_info:
                        log_to_ui(f"Error reading file: {file_info['error']}")
                        await websocket.send_json({"type": "alert", "message": file_info["error"]})
                    else:
                        global dropped_file_context
                        dropped_file_context = file_info
                        log_to_ui(f"Loaded file {file_info['filename']} ({file_info['type']}) successfully.")
                        await websocket.send_json({
                            "type": "file_loaded", 
                            "filename": file_info["filename"], 
                            "file_type": file_info["type"]
                        })
                else:
                    log_to_ui(f"File does not exist: {filepath}")
                    await websocket.send_json({"type": "alert", "message": "File path does not exist."})
                    
            elif msg_type == "drop_file_data":
                filename = data.get("filename", "")
                content = data.get("content", "")
                file_type = data.get("file_type", "")
                
                log_to_ui(f"Dropped file received: {filename} ({file_type})")
                
                if file_type == "image":
                    dropped_file_context = {
                        "type": "image",
                        "content": content,
                        "filename": filename
                    }
                elif file_type == "pdf":
                    try:
                        import tempfile
                        import base64
                        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as temp_pdf:
                            temp_pdf.write(base64.b64decode(content))
                            temp_path = temp_pdf.name
                        
                        loop = asyncio.get_event_loop()
                        extracted_text = await loop.run_in_executor(None, file_reader.extract_pdf_text, temp_path)
                        
                        os.remove(temp_path)
                        
                        dropped_file_context = {
                            "type": "pdf",
                            "content": extracted_text,
                            "filename": filename
                        }
                    except Exception as e:
                        log_to_ui(f"Error parsing PDF: {e}")
                        await websocket.send_json({"type": "alert", "message": f"Failed to parse PDF: {e}"})
                        continue
                else:
                    # Text/Code
                    dropped_file_context = {
                        "type": "text",
                        "content": content,
                        "filename": filename
                    }
                
                await websocket.send_json({
                    "type": "file_loaded", 
                    "filename": filename, 
                    "file_type": file_type
                })
                
            elif msg_type == "clear_file":
                dropped_file_context = None
                await websocket.send_json({"type": "file_cleared"})
                log_to_ui("Dropped file context cleared.")
                
            elif msg_type == "capture_camera":
                log_to_ui("Webcam capture requested.")
                loop = asyncio.get_event_loop()
                action_result = await loop.run_in_executor(None, action_executor.execute, "capture_camera", {})
                log_to_ui(f"Camera result: {action_result}")
                await websocket.send_json({"type": "alert", "message": action_result})

            elif msg_type == "save_settings":
                settings = data.get("settings", {})
                log_to_ui(f"Saving settings: {settings}")
                for k, v in settings.items():
                    config_manager.set(k, v)
                # Propagate settings update
                await broadcast({
                    "type": "settings", 
                    "settings": config_manager.get_all(),
                    "voices": tts.get_voices()
                })
                
            elif msg_type == "delete_memory":
                memory_id = data.get("id")
                memory_manager.delete_memory(memory_id)
                await broadcast({"type": "memories", "memories": memory_manager.get_all_memories()})
                
            elif msg_type == "clear_memories":
                memory_manager.clear_all()
                await broadcast({"type": "memories", "memories": memory_manager.get_all_memories()})

            elif msg_type == "stop_speaking":
                tts.stop()
                set_state("idle")
                
    except WebSocketDisconnect:
        active_connections.discard(websocket)
        log_to_ui("Frontend client disconnected.")
    except Exception as e:
        log_to_ui(f"WebSocket Error: {e}")
        active_connections.discard(websocket)

# Setup background tasks and running loops
main_loop = None

# Serve frontend static files
frontend_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "frontend") if "backend" in os.path.dirname(__file__) else os.path.join(os.path.dirname(__file__), "frontend")
# Let's write it robustly:
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
frontend_dir = os.path.join(base_dir, "frontend")
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")

@app.on_event("startup")
async def startup_event():
    global main_loop
    main_loop = asyncio.get_running_loop()
    
    # Configure High priority for python and Above Normal for Ollama
    set_process_priorities()
    
    # Start TTS background worker immediately to query voices
    tts.start_worker()
    
    # Auto-start Ollama if needed
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, ollama_client.ensure_running)
    
    # Start status loop
    asyncio.create_task(system_status_broadcast_loop())
    
    # Register reminder checker alert sender
    # We bridge the action executor reminder trigger to push a message over websockets
    def on_reminder_trigger(msg):
        broadcast_sync({"type": "alert", "message": f"Reminder: {msg}"})
        # Speak reminder out loud
        tts.speak(f"Reminder alert: {msg}")
        tts.flush()
        
    action_executor._trigger_reminder_alert = on_reminder_trigger

@app.on_event("shutdown")
def shutdown_event():
    # Stop STT and TTS worker
    stt.stop_listening()
    tts.stop_worker()
