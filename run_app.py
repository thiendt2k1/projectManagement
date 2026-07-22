import subprocess
import sys
import os
import threading
import time

# ANSI color codes for pretty logs
COLOR_BACKEND = "\033[94m"  # Blue
COLOR_FRONTEND = "\033[92m" # Green
COLOR_ERROR = "\033[91m"    # Red
COLOR_WARNING = "\033[93m"  # Yellow
COLOR_RESET = "\033[0m"

# Windows support for color codes
if sys.platform == "win32":
    os.system("color")

error_detected = False
shutdown_triggered = False

def print_prefixed(prefix, line, color):
    global error_detected
    if not line:
        return
        
    lower_line = line.lower()
    
    # Check for compile errors, tracebacks, crash logs or common error conditions
    is_error = False
    if ("traceback" in lower_line or 
        "exception" in lower_line or 
        "failed to compile" in lower_line or 
        "compile error" in lower_line or 
        "failed with exit code" in lower_line or
        "error:" in lower_line or
        "eaddrinuse" in lower_line or
        "crit:" in lower_line or
        "critical:" in lower_line):
        is_error = True
        error_detected = True
        
    if is_error:
        print(f"{COLOR_ERROR}[CRITICAL_LOG][{prefix}]{COLOR_RESET} {COLOR_WARNING}{line.strip()}{COLOR_RESET}")
    else:
        print(f"{color}[{prefix}]{COLOR_RESET} {line.strip()}")

def monitor_stream(stream, prefix, color):
    global shutdown_triggered
    try:
        for line in iter(stream.readline, ""):
            if not line:
                break
            print_prefixed(prefix, line, color)
    except Exception as e:
        if not shutdown_triggered:
            print(f"{COLOR_ERROR}[ERROR] Stream monitoring exception for {prefix}: {e}{COLOR_RESET}")

def run():
    global shutdown_triggered, error_detected
    print(f"{COLOR_WARNING}Starting Project Management Application Orchestrator...{COLOR_RESET}")
    
    root_dir = os.path.dirname(os.path.abspath(__file__))
    venv_python = os.path.join(root_dir, ".venv", "Scripts", "python.exe") if sys.platform == "win32" else os.path.join(root_dir, ".venv", "bin", "python")
    
    if not os.path.exists(venv_python):
        print(f"{COLOR_ERROR}[ERROR] Virtual environment python not found at {venv_python}. Please make sure you have run .venv setup.{COLOR_RESET}")
        sys.exit(1)
        
    frontend_dir = os.path.join(root_dir, "frontend")
    
    # 1. Start Flask Backend
    print(f"{COLOR_WARNING}Starting Backend (Flask) on port 5000...{COLOR_RESET}")
    backend_proc = subprocess.Popen(
        [venv_python, os.path.join("backend", "app.py")],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        cwd=root_dir
    )
    
    # 2. Start Angular Frontend
    print(f"{COLOR_WARNING}Starting Frontend (Angular) dev server on port 4200...{COLOR_RESET}")
    # Using shell=True for npm on Windows to automatically locate npm in PATH
    frontend_proc = subprocess.Popen(
        "npm start",
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        cwd=frontend_dir
    )
    
    # 3. Spin up logging monitors in daemon threads
    threads = [
        threading.Thread(target=monitor_stream, args=(backend_proc.stdout, "BACKEND", COLOR_BACKEND), daemon=True),
        threading.Thread(target=monitor_stream, args=(backend_proc.stderr, "BACKEND_ERR", COLOR_ERROR), daemon=True),
        threading.Thread(target=monitor_stream, args=(frontend_proc.stdout, "FRONTEND", COLOR_FRONTEND), daemon=True),
        threading.Thread(target=monitor_stream, args=(frontend_proc.stderr, "FRONTEND_ERR", COLOR_ERROR), daemon=True)
    ]
    
    for t in threads:
        t.start()
        
    print(f"\n{COLOR_WARNING}======================================================================{COLOR_RESET}")
    print(f"Orchestrator monitoring active. Press {COLOR_ERROR}Ctrl+C{COLOR_RESET} to stop both processes cleanly.")
    print(f"Backend Server: {COLOR_BACKEND}http://localhost:5000{COLOR_RESET}")
    print(f"Frontend Client: {COLOR_FRONTEND}http://localhost:4200{COLOR_RESET}")
    print(f"{COLOR_WARNING}======================================================================\n{COLOR_RESET}")
    
    try:
        while True:
            # Check backend status
            backend_exit = backend_proc.poll()
            if backend_exit is not None:
                print(f"\n{COLOR_ERROR}[CRITICAL] Backend server crashed or exited with code {backend_exit}!{COLOR_RESET}")
                break
                
            # Check frontend status
            frontend_exit = frontend_proc.poll()
            if frontend_exit is not None:
                print(f"\n{COLOR_ERROR}[CRITICAL] Frontend Angular server crashed or exited with code {frontend_exit}!{COLOR_RESET}")
                break
                
            # Report detected errors in logs
            if error_detected:
                print(f"\n{COLOR_ERROR}[ALERT] Error logs or exception stack traces detected in logs! Please review the messages above.{COLOR_RESET}")
                error_detected = False
                
            time.sleep(1)
            
    except KeyboardInterrupt:
        print(f"\n{COLOR_WARNING}Termination requested by user.{COLOR_RESET}")
    finally:
        shutdown_triggered = True
        print(f"{COLOR_WARNING}Shutting down processes gracefully...{COLOR_RESET}")
        
        # Terminate backend process
        try:
            backend_proc.terminate()
            backend_proc.wait(timeout=3)
        except Exception:
            try:
                backend_proc.kill()
            except Exception:
                pass
                
        # Terminate frontend process tree (especially crucial on Windows to clean up child node processes)
        try:
            if sys.platform == "win32":
                subprocess.run(f"taskkill /F /T /PID {frontend_proc.pid}", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                frontend_proc.terminate()
                frontend_proc.wait(timeout=3)
        except Exception:
            try:
                frontend_proc.kill()
            except Exception:
                pass
                
        print(f"{COLOR_WARNING}All servers shut down successfully.{COLOR_RESET}")

if __name__ == "__main__":
    run()
