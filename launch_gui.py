import webview
import sys

class Api:
    def minimize(self):
        if webview.windows:
            webview.windows[0].minimize()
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
