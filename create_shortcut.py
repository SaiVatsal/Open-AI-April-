import os

def create_desktop_shortcut():
    desktop_paths = [
        os.path.join(os.path.expanduser("~"), "Desktop"),
        os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop"),
        os.path.join(os.path.expanduser("~"), "OneDrive - Personal", "Desktop")
    ]
    
    base_dir = os.path.dirname(os.path.abspath(__file__))
    run_bat = os.path.join(base_dir, "run.bat")
    
    vbs_content = f'Set WshShell = CreateObject("WScript.Shell")\nWshShell.Run chr(34) & "{run_bat}" & chr(34), 0, False\nSet WshShell = Nothing\n'
    created = []
    
    for path in desktop_paths:
        if os.path.exists(path):
            # Clean up old batch shortcut
            old_shortcut = os.path.join(path, "April Assistant.bat")
            if os.path.exists(old_shortcut):
                try:
                    os.remove(old_shortcut)
                    print(f"Removed old batch shortcut at: {old_shortcut}")
                except Exception as e:
                    print(f"Failed to remove old shortcut: {e}")

            # Create new VBScript silent shortcut
            shortcut_path = os.path.join(path, "April Assistant.vbs")
            try:
                with open(shortcut_path, "w", encoding="utf-8") as f:
                    f.write(vbs_content)
                created.append(shortcut_path)
                print(f"Created silent desktop shortcut at: {shortcut_path}")
            except Exception as e:
                print(f"Failed to write shortcut to {path}: {e}")
                
    if not created:
        print("No Desktop folder was found.")

if __name__ == "__main__":
    create_desktop_shortcut()
