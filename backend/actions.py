import os
import subprocess
import webbrowser
import urllib.parse
import urllib.request
import re
import threading
import time
import psutil
from datetime import datetime
from backend.config import config_manager

class ActionExecutor:
    def __init__(self):
        self.reminders = []
        self._start_reminder_checker()

    def log(self, msg):
        print(f"[Actions] {msg}")

    def execute(self, action_type, params):
        self.log(f"Executing action: {action_type} with parameters: {params}")
        
        # Convert list of parameters to dictionary
        # params can be a dict already or a string like 'name="notepad"'
        param_dict = {}
        if isinstance(params, dict):
            param_dict = params
        else:
            # Parse parameters from string e.g. name="notepad" query="hello world"
            matches = re.findall(r'(\w+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|(\S+))', params)
            for k, v1, v2, v3 in matches:
                val = v1 or v2 or v3
                param_dict[k] = val

        method_name = f"action_{action_type}"
        if hasattr(self, method_name):
            try:
                method = getattr(self, method_name)
                result = method(param_dict)
                return result
            except Exception as e:
                self.log(f"Error executing {action_type}: {e}")
                return f"Failed to execute action {action_type}: {e}"
        else:
            return f"Action {action_type} is not supported."

    def action_open_app(self, params):
        name = params.get("name", "").lower()
        if not name:
            return "App name is missing."

        if os.name == 'nt':  # Windows
            apps = {
                "notepad": "notepad.exe",
                "calculator": "calc.exe",
                "calc": "calc.exe",
                "paint": "mspaint.exe",
                "explorer": "explorer.exe",
                "chrome": "chrome.exe",
                "edge": "msedge.exe",
                "word": "winword.exe",
                "excel": "excel.exe",
                "powerpoint": "powerpnt.exe",
                "cmd": "cmd.exe",
                "powershell": "powershell.exe",
                "vs code": "code",
                "code": "code",
                "camera": "microsoft.windows.camera:",
                "webcam": "microsoft.windows.camera:"
            }
            exe = apps.get(name, name)
            try:
                if ":" in exe and not exe.startswith("\\") and len(exe) > 2:
                    os.startfile(exe)
                else:
                    subprocess.Popen(exe, shell=True)
                return f"Opened {name}."
            except Exception as e:
                # Fallback to start command or startfile
                try:
                    if ":" in exe and not exe.startswith("\\") and len(exe) > 2:
                        os.startfile(exe)
                    else:
                        subprocess.Popen(f"start {exe}", shell=True)
                    return f"Opened {name}."
                except:
                    return f"Could not open {name}. Error: {e}"
        else:  # macOS / Linux
            mac_apps = {
                "camera": "FaceTime",
                "webcam": "FaceTime"
            }
            target_name = mac_apps.get(name, name)
            try:
                if os.uname().sysname == 'Darwin':  # macOS
                    subprocess.Popen(["open", "-a", target_name])
                else:  # Linux
                    linux_name = "cheese" if name in ["camera", "webcam"] else name
                    subprocess.Popen([linux_name], shell=True)
                return f"Opened {name}."
            except Exception as e:
                return f"Could not open {name}: {e}"

    def action_open_website(self, params):
        url = params.get("url", "")
        if not url:
            return "URL is missing."
        
        # Ensure url starts with http:// or https://
        if not url.startswith("http://") and not url.startswith("https://"):
            # If it's a domain name like youtube.com, prepend https://
            if "." in url:
                url = "https://" + url
            else:
                url = "https://www.google.com/search?q=" + urllib.parse.quote(url)

        try:
            webbrowser.open(url)
            return f"Opened website: {url}"
        except Exception as e:
            return f"Failed to open website: {e}"

    def action_search_web(self, params):
        query = params.get("query", "")
        if not query:
            return "Search query is missing."
        
        url = "https://www.google.com/search?q=" + urllib.parse.quote(query)
        try:
            webbrowser.open(url)
            return f"Searched the web for: {query}"
        except Exception as e:
            return f"Failed to search: {e}"

    def action_get_weather(self, params):
        city = params.get("city", "").strip()
        # Default to user's local weather (wttr.in detects location if no city specified)
        url_city = urllib.parse.quote(city) if city else ""
        url = f"https://wttr.in/{url_city}?format=3"
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=5) as response:
                weather_info = response.read().decode('utf-8').strip()
            return f"Weather: {weather_info}"
        except Exception as e:
            self.log(f"Error fetching weather: {e}")
            return f"Could not fetch weather data. Check your connection."

    def action_set_reminder(self, params):
        seconds = params.get("seconds", "")
        minutes = params.get("minutes", "")
        message = params.get("message", "Reminder!").strip()
        
        total_seconds = 0
        if seconds:
            try:
                total_seconds += int(seconds)
            except:
                pass
        if minutes:
            try:
                total_seconds += int(minutes) * 60
            except:
                pass

        if total_seconds <= 0:
            # Parse from a general "time" param if present, like "5 minutes"
            time_str = params.get("time", "")
            match = re.search(r'(\d+)\s*(min|sec|hour)', time_str.lower())
            if match:
                val = int(match.group(1))
                unit = match.group(2)
                if "min" in unit:
                    total_seconds = val * 60
                elif "sec" in unit:
                    total_seconds = val
                elif "hour" in unit:
                    total_seconds = val * 3600

        if total_seconds <= 0:
            return "Could not understand the time for the reminder."

        trigger_time = time.time() + total_seconds
        reminder_item = {
            "trigger_time": trigger_time,
            "message": message,
            "triggered": False,
            "time_str": datetime.fromtimestamp(trigger_time).strftime("%I:%M %p")
        }
        self.reminders.append(reminder_item)
        self.log(f"Reminder set for {reminder_item['time_str']}: {message}")
        return f"Reminder set for {reminder_item['time_str']}."

    def action_list_files(self, params):
        path = params.get("path", "").strip()
        # Default to user's home folder or current folder
        if not path:
            path = os.path.expanduser("~")
        elif path.lower() == "desktop":
            path = os.path.join(os.path.expanduser("~"), "Desktop")
        elif path.lower() == "documents":
            path = os.path.join(os.path.expanduser("~"), "Documents")
        elif path.lower() == "downloads":
            path = os.path.join(os.path.expanduser("~"), "Downloads")

        if not os.path.exists(path):
            return f"Path {path} does not exist."

        try:
            items = os.listdir(path)
            # Filter out hidden files
            visible_items = [i for i in items if not i.startswith(".")]
            # limit output size
            limited = visible_items[:15]
            files_str = ", ".join(limited)
            count = len(visible_items)
            res = f"Contents of {os.path.basename(path) or path} (showing {len(limited)} of {count} items): {files_str}"
            return res
        except Exception as e:
            return f"Failed to list files: {e}"

    def action_open_folder(self, params):
        path = params.get("path", "").strip()
        if not path:
            path = os.path.expanduser("~")
        elif path.lower() == "desktop":
            path = os.path.join(os.path.expanduser("~"), "Desktop")
        elif path.lower() == "documents":
            path = os.path.join(os.path.expanduser("~"), "Documents")
        elif path.lower() == "downloads":
            path = os.path.join(os.path.expanduser("~"), "Downloads")

        if not os.path.exists(path):
            return f"Path {path} does not exist."

        try:
            if os.name == 'nt':
                os.startfile(path)
            elif os.uname().sysname == 'Darwin':
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
            return f"Opened folder: {path}"
        except Exception as e:
            return f"Failed to open folder: {e}"

    def action_volume(self, params):
        action = params.get("action", "").lower()
        if os.name == 'nt':
            # Windows Volume commands (requires nircmd or simple powershell / scripting)
            # A clean way is to run a simple PowerShell command to mute/unmute
            # Or use comtypes (which might be complicated).
            # Let's try sending VK keycodes to toggle/change volume
            try:
                import ctypes
                VK_VOLUME_MUTE = 0xAD
                VK_VOLUME_DOWN = 0xAE
                VK_VOLUME_UP = 0xAF
                if action == "mute" or action == "unmute" or action == "toggle":
                    ctypes.windll.user32.keybd_event(VK_VOLUME_MUTE, 0, 0, 0)
                    return "Volume muted/unmuted."
                elif action == "up":
                    # Press volume up key 5 times
                    for _ in range(5):
                        ctypes.windll.user32.keybd_event(VK_VOLUME_UP, 0, 0, 0)
                    return "Volume increased."
                elif action == "down":
                    # Press volume down key 5 times
                    for _ in range(5):
                        ctypes.windll.user32.keybd_event(VK_VOLUME_DOWN, 0, 0, 0)
                    return "Volume decreased."
            except Exception as e:
                return f"Volume control failed: {e}"
        else:
            # macOS / Linux amixer / osascript volume controls
            try:
                if os.uname().sysname == 'Darwin':  # macOS
                    if action == "mute":
                        subprocess.run(["osascript", "-e", "set volume with output muted"])
                    elif action == "unmute":
                        subprocess.run(["osascript", "-e", "set volume without output muted"])
                    elif action == "up":
                        subprocess.run(["osascript", "-e", "set volume (output volume of (get volume settings) + 10)"])
                    elif action == "down":
                        subprocess.run(["osascript", "-e", "set volume (output volume of (get volume settings) - 10)"])
                    return "Volume updated."
                else:  # Linux amixer
                    if action == "mute" or action == "unmute":
                        subprocess.run(["amixer", "-D", "pulse", "sset", "Master", "toggle"])
                    elif action == "up":
                        subprocess.run(["amixer", "-D", "pulse", "sset", "Master", "5%+"])
                    elif action == "down":
                        subprocess.run(["amixer", "-D", "pulse", "sset", "Master", "5%-"])
                    return "Volume updated."
            except Exception as e:
                return f"Volume control failed: {e}"

    def action_system_status(self, params):
        try:
            cpu = psutil.cpu_percent(interval=0.1)
            ram = psutil.virtual_memory().percent
            battery_percent = "Unknown"
            power_plugged = False
            
            if hasattr(psutil, "sensors_battery"):
                battery = psutil.sensors_battery()
                if battery:
                    battery_percent = f"{battery.percent}%"
                    power_plugged = battery.power_plugged

            status_str = f"System Status: CPU usage is {cpu}%, Memory usage is {ram}%."
            if battery_percent != "Unknown":
                status_str += f" Battery is {battery_percent} ({'Charging' if power_plugged else 'Not Charging'})."
            return status_str
        except Exception as e:
            return f"Failed to get system status: {e}"

    def action_execute_command(self, params):
        cmd = params.get("cmd", "")
        if not cmd:
            return "Command is missing."
        try:
            res = subprocess.run(cmd, shell=True, text=True, capture_output=True, timeout=15)
            output = res.stdout.strip()
            err = res.stderr.strip()
            
            result = ""
            if output:
                result += f"Output:\n{output}"
            if err:
                if result:
                    result += "\n"
                result += f"Error:\n{err}"
            if not result:
                result = f"Command executed successfully (exit code {res.returncode})."
            
            # Limit length
            if len(result) > 1000:
                result = result[:1000] + "\n... (truncated)"
            return result
        except subprocess.TimeoutExpired:
            return "Command execution timed out after 15 seconds."
        except Exception as e:
            return f"Command execution failed: {e}"

    def action_create_file(self, params):
        path = params.get("path", "").strip()
        content = params.get("content", "")
        if not path:
            return "File path is missing."
        try:
            # Ensure directories exist
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            return f"File created successfully at {path}."
        except Exception as e:
            return f"Failed to create file: {e}"

    def action_edit_file(self, params):
        path = params.get("path", "").strip()
        search = params.get("search", "")
        replace = params.get("replace", "")
        if not path:
            return "File path is missing."
        if not os.path.exists(path):
            return f"File {path} does not exist."
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            if search not in content:
                return f"Could not find the target text to replace in {path}."
            new_content = content.replace(search, replace)
            with open(path, "w", encoding="utf-8") as f:
                f.write(new_content)
            return f"File edited successfully at {path}."
        except Exception as e:
            return f"Failed to edit file: {e}"

    def action_read_file(self, params):
        path = params.get("path", "").strip()
        if not path:
            return "File path is missing."
        if not os.path.exists(path):
            return f"File {path} does not exist."
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            if len(content) > 2000:
                content = content[:2000] + "\n... (truncated)"
            return content
        except Exception as e:
            return f"Failed to read file: {e}"

    def action_install_app(self, params):
        name = params.get("name", "").strip()
        if not name:
            return "Application name is missing."
        
        self.log(f"Attempting to install application: {name}")
        error_msg = ""
        
        if os.name == 'nt':  # Windows
            # First query winget search to find a precise matching ID
            search_cmd = f'winget search "{name}"'
            search_id = None
            try:
                search_res = subprocess.run(search_cmd, shell=True, text=True, capture_output=True, timeout=15)
                if search_res.returncode == 0:
                    lines = search_res.stdout.split('\n')
                    for line in lines:
                        parts = re.split(r'\s{2,}', line.strip())
                        if len(parts) >= 2 and parts[0].lower() == name.lower():
                            search_id = parts[1]
                            break
                    if not search_id:
                        for line in lines[2:]:
                            parts = re.split(r'\s{2,}', line.strip())
                            if len(parts) >= 2:
                                search_id = parts[1]
                                break
            except Exception as e:
                self.log(f"Winget search error: {e}")

            install_target = search_id if search_id else name
            cmd = f'winget install "{install_target}" --silent --accept-source-agreements --accept-package-agreements'
            self.log(f"Running command: {cmd}")
            try:
                res = subprocess.run(cmd, shell=True, text=True, capture_output=True, timeout=90)
                if res.returncode == 0:
                    return f"Application '{name}' installed successfully via winget."
                else:
                    error_msg = f"Winget failed with exit code {res.returncode}. Output: {res.stdout.strip()} {res.stderr.strip()}"
            except Exception as e:
                error_msg = str(e)
        elif os.name == 'posix':
            try:
                import platform
                if platform.system() == "Darwin":
                    cmd = f'brew install "{name}"'
                else:
                    cmd = f'sudo apt-get install -y "{name}"'
                res = subprocess.run(cmd, shell=True, text=True, capture_output=True, timeout=90)
                if res.returncode == 0:
                    return f"Application '{name}' installed successfully."
                else:
                    error_msg = res.stderr.strip()
            except Exception as e:
                error_msg = str(e)
        else:
            error_msg = "Unsupported operating system."

        # If it failed to install, fall back to searching the web for download page
        self.log(f"Installation of '{name}' failed: {error_msg}. Falling back to web search...")
        try:
            self.action_search_web({"query": f"download {name} official site"})
            return f"Could not install '{name}' directly ({error_msg}). Opened a web search for the official download page instead."
        except Exception as se:
            return f"Failed to install '{name}' and failed web search fallback: {se}"

    def action_capture_camera(self, params):
        try:
            import cv2
            import base64
            
            cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                return "Error: Could not open webcam."
                
            for _ in range(5):
                ret, frame = cap.read()
                
            ret, frame = cap.read()
            cap.release()
            
            if not ret:
                return "Error: Could not read frame from webcam."
                
            image_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "captured_image.png")
            cv2.imwrite(image_path, frame)
            
            with open(image_path, "rb") as image_file:
                encoded_bytes = base64.b64encode(image_file.read())
                base64_str = encoded_bytes.decode("utf-8")
                
            import backend.app as app
            app.dropped_file_context = {
                "type": "image",
                "content": base64_str,
                "filename": "captured_image.png"
            }
            
            app.broadcast_sync({
                "type": "file_loaded", 
                "filename": "captured_image.png", 
                "file_type": "image"
            })
            
            return "Webcam image captured and attached to your next query."
            
        except Exception as e:
            return f"Failed to capture camera: {e}"

    def action_optimize_device(self, params):
        try:
            freed_bytes = 0
            if os.name == 'nt':
                temp_paths = [
                    os.environ.get("TEMP"),
                    os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "Temp")
                ]
                for path in temp_paths:
                    if path and os.path.exists(path):
                        for root, dirs, files in os.walk(path):
                            for file in files:
                                fp = os.path.join(root, file)
                                try:
                                    sz = os.path.getsize(fp)
                                    os.remove(fp)
                                    freed_bytes += sz
                                except:
                                    pass
            freed_mb = round(freed_bytes / (1024 * 1024), 2)
            
            cpu = psutil.cpu_percent()
            ram = psutil.virtual_memory().percent
            
            res_str = f"Device Optimized. Cleaned up {freed_mb} MB of temporary files."
            res_str += f" Current CPU load is {cpu}%, RAM utilization is {ram}%."
            return res_str
        except Exception as e:
            return f"Optimization failed: {e}"

    def action_monitor_game(self, params):
        name = params.get("name", "").strip().lower()
        if not name:
            # Try to find common running game processes
            common_games = ["valorant", "league of legends", "minecraft", "roblox", "gta", "cyberpunk", "csgo", "steam", "epicgames"]
            found_games = []
            for proc in psutil.process_iter(['name']):
                try:
                    proc_name = proc.info['name'].lower()
                    for g in common_games:
                        if g in proc_name and g not in found_games:
                            found_games.append(proc.info['name'])
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            if found_games:
                return f"Monitoring: Found running game/launcher processes: {', '.join(found_games)}."
            else:
                return "No common game or gaming platform processes detected currently running."
        
        self.log(f"Monitoring game: {name}")
        target_process = None
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                proc_name = proc.info['name'].lower()
                if name in proc_name:
                    target_process = proc
                    break
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
                
        if not target_process:
            return f"Game or platform '{name}' is not currently running."
            
        try:
            # Measure CPU load over a short interval (100ms)
            cpu = target_process.cpu_percent(interval=0.1)
            mem = round(target_process.memory_percent(), 2)
            # Simple heuristic for AFK detection: if CPU load is negligible, it might be AFK (idle)
            status = "Active" if cpu > 2.0 else "Idle/AFK"
            return f"Game '{target_process.name()}' (PID: {target_process.pid}) is running. CPU Usage: {cpu}%, Memory Usage: {mem}%. The game appears to be {status}."
        except Exception as e:
            return f"Error monitoring game '{name}': {e}"

    def action_search_image(self, params):
        import cv2
        import numpy as np
        import json
        from concurrent.futures import ThreadPoolExecutor
        
        img_path = params.get("path", "").strip()
        if not img_path:
            # Fallback to captured_image.png in workspace directory
            workspace_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            captured_path = os.path.join(workspace_dir, "captured_image.png")
            if os.path.exists(captured_path):
                img_path = captured_path
            else:
                return "Please provide an image path or capture/drop an image to search."

        self.log(f"Searching for visually similar images to: {img_path}")
        
        # Get query image hash
        try:
            query_img = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
            if query_img is None:
                return f"Could not read the source image: {img_path}"
            query_resized = cv2.resize(query_img, (8, 8), interpolation=cv2.INTER_AREA)
            query_mean = query_resized.mean()
            query_hash_bool = query_resized > query_mean
            
            # Pack query hash into 16-char hex string
            flat = query_hash_bool.flatten()
            query_val = 0
            for bit in flat:
                query_val = (query_val << 1) | int(bit)
            query_hash = f"{query_val:016x}"
        except Exception as e:
            return f"Failed to process source image: {e}"

        # Load cache
        cache_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "image_cache.json")
        cache = {}
        if os.path.exists(cache_file):
            try:
                with open(cache_file, "r") as f:
                    cache = json.load(f)
            except Exception as e:
                self.log(f"Failed to load image cache: {e}")

        search_dirs = [
            os.path.join(os.path.expanduser("~"), "Desktop"),
            os.path.join(os.path.expanduser("~"), "Pictures"),
            os.path.join(os.path.expanduser("~"), "Downloads"),
            os.path.join(os.path.expanduser("~"), "Documents")
        ]
        
        extensions = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
        
        # Gather all files to check
        files_to_check = []
        for search_dir in search_dirs:
            if not os.path.exists(search_dir):
                continue
            for root, dirs, files in os.walk(search_dir):
                # Max depth of 3
                if root.count(os.sep) - search_dir.count(os.sep) > 3:
                    continue
                for file in files:
                    if file.lower().endswith(extensions):
                        full_path = os.path.join(root, file)
                        if os.path.abspath(full_path) == os.path.abspath(img_path):
                            continue
                        files_to_check.append(full_path)

        # Filter paths that need hashing
        to_hash = []
        results_hashes = {}
        
        for path in files_to_check:
            try:
                mtime = os.path.getmtime(path)
                size = os.path.getsize(path)
                # Skip very large files to keep it fast
                if size > 25 * 1024 * 1024:
                    continue
                
                path_abs = os.path.abspath(path)
                # If cached and mtime matches, use cached hash
                if path_abs in cache and cache[path_abs][0] == mtime:
                    results_hashes[path] = cache[path_abs][1]
                else:
                    to_hash.append((path, mtime))
            except:
                pass

        # Hash files in parallel
        def compute_single_hash(item):
            path, mtime = item
            try:
                img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
                if img is None:
                    return path, None, mtime
                img_resized = cv2.resize(img, (8, 8), interpolation=cv2.INTER_AREA)
                img_mean = img_resized.mean()
                img_hash_bool = img_resized > img_mean
                
                flat = img_hash_bool.flatten()
                val = 0
                for bit in flat:
                    val = (val << 1) | int(bit)
                h_str = f"{val:016x}"
                return path, h_str, mtime
            except:
                return path, None, mtime

        if to_hash:
            self.log(f"Hashing {len(to_hash)} new/modified images in parallel...")
            with ThreadPoolExecutor(max_workers=12) as executor:
                thread_results = list(executor.map(compute_single_hash, to_hash))
                
            # Update cache and results
            cache_updated = False
            for path, h_str, mtime in thread_results:
                if h_str:
                    path_abs = os.path.abspath(path)
                    cache[path_abs] = [mtime, h_str]
                    results_hashes[path] = h_str
                    cache_updated = True
                    
            if cache_updated:
                try:
                    with open(cache_file, "w") as f:
                        json.dump(cache, f)
                except Exception as e:
                    self.log(f"Failed to save image cache: {e}")

        # Compute Hamming distances
        matches = []
        q_int = int(query_hash, 16)
        
        for path, h_str in results_hashes.items():
            try:
                h_int = int(h_str, 16)
                xor = q_int ^ h_int
                diff = bin(xor).count('1')
                if diff <= 6: # 90% or greater similarity
                    matches.append((path, diff))
            except:
                pass
                
           
        matches.sort(key=lambda x: x[1])
        
        if matches:
            res_list = [f"- {os.path.basename(path)} in {os.path.dirname(path)} ({round((64-diff)*100/64, 1)}% similar)" for path, diff in matches[:5]]
            return f"Found {len(matches)} visually matching image(s) on your laptop:\n" + "\n".join(res_list)
        else:
            return "No visually similar images found in your Desktop, Pictures, Downloads, or Documents folders."

    def action_play_game(self, params):
        name = params.get("name", "snake").lower()
        return f"Game '{name}' launched in UI overlay modal."

    def _start_reminder_checker(self):
        def check_loop():
            # Trigger alert callback if registered
            while True:
                now = time.time()
                for r in self.reminders:
                    if not r["triggered"] and now >= r["trigger_time"]:
                        r["triggered"] = True
                        self.log(f"Reminder triggered: {r['message']}")
                        # Trigger system beep or notification in thread
                        self._trigger_reminder_alert(r["message"])
                time.sleep(1.0)

        t = threading.Thread(target=check_loop, daemon=True)
        t.start()

    def _trigger_reminder_alert(self, message):
        # Trigger audio beep and print console alert
        try:
            import winsound
            winsound.Beep(1000, 500)
        except:
            # Fallback for cross-platform beep or print escape code
            print("\a", end="")
        # In a real app we can push this notification to the frontend via WebSockets. We will hook this up in app.py.

action_executor = ActionExecutor()
