import os
import sys
import tempfile
import urllib.request
import zipfile
import time
import json
from urllib.parse import urlparse

# Force temporary files and ngrok binary to reside within the project directory to bypass AppData restriction policies
root_dir = os.path.dirname(os.path.abspath(__file__))
bin_dir = os.path.join(root_dir, "bin")
os.makedirs(bin_dir, exist_ok=True)
tempfile.tempdir = bin_dir

import subprocess
from pyngrok import ngrok, conf
from pyngrok.exception import PyngrokNgrokError

# Expose custom ngrok execution path
pyngrok_config = conf.get_default()
pyngrok_config.ngrok_path = os.path.join(bin_dir, "ngrok.exe")
conf.set_default(pyngrok_config)

def ensure_ngrok_installed():
    exe_path = os.path.join(bin_dir, "ngrok.exe")
    zip_path = os.path.join(bin_dir, "ngrok-v3-stable-windows-amd64.zip")
    
    if os.path.exists(exe_path):
        return
        
    if not os.path.exists(zip_path):
        print("Downloading ngrok archive...")
        url = "https://bin.ngrok.com/c/bNyj1mQVY4c/ngrok-v3-stable-windows-amd64.zip"
        urllib.request.urlretrieve(url, zip_path)
        print("Download completed.")
        
    print("Extracting ngrok.exe...")
    time.sleep(1)  # small delay to release OS handles
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        zip_ref.extractall(bin_dir)
    print("ngrok.exe extracted successfully!")

def update_allowed_hosts(hostname):
    angular_json_path = os.path.join(root_dir, "frontend", "angular.json")
    if not os.path.exists(angular_json_path):
        print(f"[WARN] angular.json not found at {angular_json_path}")
        return
        
    try:
        with open(angular_json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        serve_options = data["projects"]["Angular"]["architect"]["serve"]["options"]
        
        # Force host to bind to IPv4 loopback
        serve_options["host"] = "127.0.0.1"
        
        allowed_hosts = serve_options.get("allowedHosts", [])
        
        # Add required hostnames
        hosts_to_add = [".ngrok-free.app", ".ngrok.io", "localhost", "127.0.0.1", hostname]
        for h in hosts_to_add:
            if h not in allowed_hosts:
                allowed_hosts.append(h)
                
        serve_options["allowedHosts"] = allowed_hosts
        
        with open(angular_json_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        print(f"Updated angular.json: host='127.0.0.1' and added allowedHost '{hostname}'")
    except Exception as e:
        print(f"[WARN] Failed to update allowedHosts: {e}")

def run():
    ensure_ngrok_installed()
    
    print("Connecting ngrok tunnels first...")
    frontend_tunnel = None
    try:
        try:
            # Expose frontend (127.0.0.1:4200)
            frontend_tunnel = ngrok.connect("127.0.0.1:4200")
        except PyngrokNgrokError as e:
            err_msg = str(e)
            # If authtoken is missing or invalid, prompt user
            if "authtoken" in err_msg or "ERR_NGROK_4018" in err_msg or "ERR_NGROK_401" in err_msg or "authentication" in err_msg:
                print("=" * 60)
                print("NGROK AUTHENTICATION REQUIRED")
                print("=" * 60)
                print("To expose your local environment, you need an ngrok account.")
                print("1. Sign in or sign up at: https://dashboard.ngrok.com")
                print("2. Get your Auth Token at: https://dashboard.ngrok.com/get-started/your-authtoken")
                print("=" * 60)
                
                token = input("Please paste your ngrok Auth Token here: ").strip()
                if token:
                    ngrok.set_auth_token(token)
                    print("Ngrok Auth Token configured successfully! Re-connecting...")
                    frontend_tunnel = ngrok.connect("127.0.0.1:4200")
                else:
                    print("[ERROR] Auth token is required. Exiting.")
                    sys.exit(1)
            else:
                raise e

        # Extract hostname and write to angular.json
        parsed_url = urlparse(frontend_tunnel.public_url)
        hostname = parsed_url.hostname
        if hostname:
            update_allowed_hosts(hostname)
            
        print("\nStarting local servers...")
        venv_python = os.path.join(root_dir, ".venv", "Scripts", "python.exe") if sys.platform == "win32" else os.path.join(root_dir, ".venv", "bin", "python")
        
        app_proc = subprocess.Popen(
            [venv_python, "run_app.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=root_dir,
            env=dict(os.environ, PYTHONUNBUFFERED="1")
        )
        
        # Give the local servers 5 seconds to spin up
        print("Waiting for servers to start...")
        time.sleep(5)
        
        print("\n" + "=" * 60)
        print("APPLICATION EXPOSED PUBLICLY VIA NGROK")
        print("=" * 60)
        print(f"Public URL: {frontend_tunnel.public_url}")
        print("=" * 60)
        print("Press Ctrl+C to terminate the tunnel and stop all servers cleanly.\n")
        
        # Keep running until Ctrl+C
        while True:
            line = app_proc.stdout.readline()
            if line:
                print(line.strip())
            time.sleep(0.1)
            
    except KeyboardInterrupt:
        print("\nShutting down ngrok tunnel...")
        if frontend_tunnel:
            ngrok.disconnect(frontend_tunnel.public_url)
        ngrok.kill()
        
        print("Terminating local servers...")
        if 'app_proc' in locals():
            app_proc.terminate()
            app_proc.wait()
        
        # Windows process group clean-up
        if sys.platform == "win32":
            subprocess.run("taskkill /F /IM node.exe /T", shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
        print("All processes stopped successfully.")

if __name__ == "__main__":
    run()
