import subprocess
import concurrent.futures
from flask import Flask, request, jsonify
import sys
import time
import base64

app = Flask(__name__)

def log(msg):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)

def check_stream_ffprobe(url):
    try:
        log(f"Probing (ffprobe): {url}")
        cmd = [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration", "-of", "default=noprint_wrappers=1:nokey=1",
            "-timeout", "5000000",  # 5 seconds in microseconds
            url
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8)
        if result.returncode == 0 and result.stdout:
            log(f"ffprobe SUCCESS: {url}")
            return {"url": url, "status": "Online"}
        else:
            log(f"ffprobe FAIL: {url} (code={result.returncode})")
            return {"url": url, "status": "Offline"}
    except Exception as e:
        log(f"ffprobe ERROR: {url} ({e})")
        return {"url": url, "status": "Offline"}
    

def check_stream_ffmpeg(url):
    try:
        log(f"Checking (ffmpeg): {url}")
        cmd = [
            "ffmpeg", "-v", "error", "-t", "2", "-i", url,
            "-f", "null", "-"  # Output to null, just decode
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        if result.returncode == 0:
            log(f"ffmpeg SUCCESS: {url}")
            return {"url": url, "status": "Online"}
        else:
            log(f"ffmpeg FAIL: {url} (code={result.returncode})")
            return {"url": url, "status": "Offline"}
    except Exception as e:
        log(f"ffmpeg ERROR: {url} ({e})")
        return {"url": url, "status": "Offline"}
    
def check_stream_vlc(url):
    try:
        log(f"Checking (VLC): {url}")
        screenshot_file = f"/tmp/vlcshot_{time.time_ns()}.jpg"
        cmd = [
            "cvlc", "--intf", "dummy", "--play-and-exit", "--no-audio",
            "--video-filter=scene", f"--scene-path=/tmp", "--scene-format=jpg",
            "--scene-ratio=24", f"--scene-prefix=vlcshot_{time.time_ns()}",
            "--run-time=5", url, "vlc://quit"
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
        screenshot_b64 = None
        # Find the screenshot file
        import glob, os
        shots = sorted(glob.glob("/tmp/vlcshot_*.jpg"), key=os.path.getmtime, reverse=True)
        if shots:
            with open(shots[0], "rb") as f:
                screenshot_b64 = base64.b64encode(f.read()).decode("utf-8")
            os.remove(shots[0])
        if result.returncode == 0:
            log(f"VLC SUCCESS: {url}")
            return {"url": url, "status": "Online", "screenshot": screenshot_b64}
        else:
            log(f"VLC FAIL: {url} (code={result.returncode})")
            return {"url": url, "status": "Offline", "screenshot": None}
    except Exception as e:
        log(f"VLC ERROR: {url} ({e})")
        return {"url": url, "status": "Offline", "screenshot": None}


@app.route("/check_streams", methods=["POST"])
def check_streams():
    data = request.get_json()
    urls = data.get("urls", [])
    log(f"Received {len(urls)} URLs for checking.")
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
        for res in executor.map(check_stream_vlc, urls):
            results.append(res)
    log(f"Completed checking {len(urls)} URLs.")
    return jsonify(results)

if __name__ == "__main__":
    log("Starting stream_status_api server on port 5001...")
    app.run(host="0.0.0.0", port=5001)