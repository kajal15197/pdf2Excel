import subprocess
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import time

class RestartServerHandler(FileSystemEventHandler):
    def __init__(self):
        self.server_process = subprocess.Popen(["python", "server.py"])
    
    def on_modified(self, event):
        if event.src_path.endswith(".py"):
            print("Detected change, restarting server...")
            self.server_process.terminate()
            self.server_process = subprocess.Popen(["python", "server.py"])

if __name__ == "__main__":
    path = "."  # current directory monitor kare
    event_handler = RestartServerHandler()
    observer = Observer()
    observer.schedule(event_handler, path, recursive=True)
    observer.start()
    print("Watching for file changes...")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        event_handler.server_process.terminate()
    observer.join()
