import webview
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
