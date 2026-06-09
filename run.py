import os
import sys
import subprocess
import threading
import time
import webbrowser

def log(msg):
    print(f"[Launcher] {msg}")

def ensure_venv_and_dependencies():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    venv_dir = os.path.join(base_dir, ".venv")
    
    # Determine python path inside venv
    if sys.platform == "win32":
        python_exe = os.path.join(venv_dir, "Scripts", "python.exe")
        pip_exe = os.path.join(venv_dir, "Scripts", "pip.exe")
    else:
        python_exe = os.path.join(venv_dir, "bin", "python")
        pip_exe = os.path.join(venv_dir, "bin", "pip")

    # Optimization flag check: Skip subprocess imports check if dependencies are already installed
    flag_file = os.path.join(base_dir, ".dependencies_installed")
    if os.path.exists(venv_dir) and os.path.exists(flag_file):
        # Double check if edge_tts can be imported, otherwise clear flag to reinstall
        try:
            res = subprocess.run([python_exe, "-c", "import edge_tts"], capture_output=True)
            if res.returncode == 0:
                return python_exe
        except:
            pass
        try:
            os.remove(flag_file)
        except:
            pass

    # Check if virtual environment exists
    if not os.path.exists(venv_dir):
        log("Virtual environment not found. Creating one...")
        try:
            subprocess.run(["uv", "venv"], cwd=base_dir, check=True)
        except Exception:
            # Fallback to standard venv if uv is not available
            subprocess.run([sys.executable, "-m", "venv", ".venv"], cwd=base_dir, check=True)
            
    # Check if key dependencies are installed, if not run install
    need_install = False
    try:
        # Try importing dependencies from venv python
        res = subprocess.run([python_exe, "-c", "import fastapi, uvicorn, sounddevice, numpy, vosk, pyttsx3, requests, pypdf, pywebview, psutil, cv2, edge_tts"], capture_output=True)
        if res.returncode != 0:
            need_install = True
    except (FileNotFoundError, ImportError):
        need_install = True

    if need_install:
        log("Installing/Updating python dependencies in venv...")
        try:
            subprocess.run(["uv", "pip", "install", "-r", "requirements.txt"], cwd=base_dir, check=True)
        except Exception:
            subprocess.run([pip_exe, "install", "-r", "requirements.txt"], cwd=base_dir, check=True)
        
        # Write caching flag
        try:
            with open(flag_file, "w") as f:
                f.write("done")
        except Exception:
            pass
            
    return python_exe

def start_ollama():
    # Attempt to query Ollama locally
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1.0)
        s.connect(("127.0.0.1", 11434))
        s.close()
        log("Ollama is already running.")
    except Exception:
        log("Ollama is not running. Attempting to start Ollama...")
        creation_flags = 0
        if sys.platform == "win32":
            # CREATE_NO_WINDOW
            creation_flags = 0x08000000
            
        try:
            subprocess.Popen(
                ["ollama", "serve"], 
                stdout=subprocess.DEVNULL, 
                stderr=subprocess.DEVNULL, 
                creationflags=creation_flags
            )
            log("Ollama service launched in background.")
        except Exception as e:
            log(f"Warning: Failed to launch Ollama: {e}. Make sure Ollama is installed and running.")

def run_uvicorn_server(python_exe):
    log("Starting FastAPI server...")
    # Launch uvicorn programmatically in venv
    cmd = [python_exe, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "warning"]
    return subprocess.Popen(cmd)

def launch_ui():
    log("Launching user interface...")
    
    # Expose Minimize/Close API
    class Api:
        def minimize(self):
            if webview.windows:
                webview.windows[0].minimize()
        def close(self):
            if webview.windows:
                webview.windows[0].destroy()
                
    api = Api()
    
    try:
        import webview
        # Start PyWebView frameless window
        window = webview.create_window(
            "April Voice Assistant", 
            "http://127.0.0.1:8000", 
            js_api=api,
            width=1000,
            height=700,
            frameless=True,
            easy_drag=True
        )
        webview.start()
        return True
    except Exception as e:
        log(f"PyWebView interface failed to load: {e}")
        return False

def open_fallback_browser():
    log("Falling back to system browser/app mode...")
    opened = False
    
    if sys.platform == "win32":
        # Try launching Microsoft Edge in app mode (frameless look)
        edge_paths = [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
            os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe")
        ]
        for path in edge_paths:
            if os.path.exists(path):
                log("Launching Microsoft Edge in app mode.")
                subprocess.Popen([path, "--app=http://127.0.0.1:8000"])
                opened = True
                break
                
    if not opened:
        log("Opening default system browser.")
        webbrowser.open("http://127.0.0.1:8000")

if __name__ == "__main__":
    log("=== Starting Open April Setup & Launch ===")
        
    # 1. Setup virtual environment and check requirements
    python_exe = ensure_venv_and_dependencies()
    
    # 2. Check and start Ollama if needed
    start_ollama()
    
    # 3. Start uvicorn backend in background
    server_process = run_uvicorn_server(python_exe)
    
    # Wait for server to boot up by polling port 8000
    import socket
    log("Waiting for FastAPI server to become active...")
    server_ready = False
    for _ in range(30):  # Check 30 times (up to 3 seconds total, 100ms interval)
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.1)
            s.connect(("127.0.0.1", 8000))
            s.close()
            server_ready = True
            log("FastAPI server detected ready!")
            break
        except Exception:
            time.sleep(0.1)
            
    if not server_ready:
        log("Warning: Server was not detected ready on port 8000. Continuing launch anyway...")
    
    # 4. Launch PyWebView GUI
    ui_success = False
    try:
        # Import webview from venv to launch the GUI
        # We run a small helper python script to run webview on main thread
        # because importing PyWebView in this process might fail if it is not installed in the global interpreter.
        # So we run it inside the virtual environment python!
        # This is extremely smart because it runs the GUI code using the venv which has pywebview installed!
        gui_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "launch_gui.py")
        
        # Write launch_gui.py temporarily or permanently
        with open(gui_script, "w", encoding="utf-8") as f:
            f.write("""import webview
import sys

class Api:
    def __init__(self):
        self.is_maximized = False
    def minimize(self):
        if webview.windows:
            webview.windows[0].minimize()
    def maximize(self):
        if webview.windows:
            if self.is_maximized:
                webview.windows[0].restore()
                self.is_maximized = False
            else:
                webview.windows[0].maximize()
                self.is_maximized = True
    def close(self):
        if webview.windows:
            webview.windows[0].destroy()

try:
    window = webview.create_window(
        "April Voice Assistant", 
        "http://127.0.0.1:8000", 
        js_api=Api(),
        width=1000,
        height=700,
        frameless=True,
        easy_drag=True
    )
    webview.start()
except Exception as e:
    sys.exit(1)
""")
            
        res = subprocess.run([python_exe, gui_script])
        if res.returncode == 0:
            ui_success = True
    except Exception as e:
        log(f"Error launching GUI subprocess: {e}")
        
    if not ui_success:
        open_fallback_browser()
        
        # Keep launcher running to maintain server process
        try:
            log("Assistant backend is running. Press Ctrl+C to terminate.")
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            log("Shutting down...")
            server_process.terminate()
            server_process.wait()
            log("Backend stopped.")
    else:
        # When GUI subprocess finishes, kill the server
        log("GUI closed. Shutting down backend...")
        server_process.terminate()
        server_process.wait()
        log("Shutdown complete.")
