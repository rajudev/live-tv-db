from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from typing import List, Optional
import json
import subprocess
import os

app = FastAPI()

# Load working streams with metadata
DATA_FILE = 'working_streams_full.json'
if os.path.exists(DATA_FILE):
    with open(DATA_FILE) as f:
        streams = json.load(f)
else:
    streams = []

@app.get('/', response_class=HTMLResponse)
def index():
    # Simple HTML page with JS to fetch and display streams
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Live TV Streams Status</title>
        <style>
            body { font-family: Arial, sans-serif; }
            table { border-collapse: collapse; width: 100%; }
            th, td { border: 1px solid #ccc; padding: 6px; }
            th { background: #eee; }
            .status-up { color: green; font-weight: bold; }
            .status-down { color: red; font-weight: bold; }
        </style>
    </head>
    <body>
        <h1>Live TV Streams Status</h1>
        <input type="text" id="filter" placeholder="Filter by name, country, category..." style="width: 300px;">
        <button onclick="loadStreams()">Reload</button>
        <table id="streams">
            <thead>
                <tr>
                    <th>Name</th>
                    <th>Country</th>
                    <th>Category</th>
                    <th>URL</th>
                    <th>Status</th>
                    <th>Check Now</th>
                </tr>
            </thead>
            <tbody></tbody>
        </table>
        <script>
        let allStreams = [];
        async function loadStreams() {
            const resp = await fetch('/streams');
            allStreams = await resp.json();
            renderTable();
        }
        function renderTable() {
            const filter = document.getElementById('filter').value.toLowerCase();
            const tbody = document.querySelector('#streams tbody');
            tbody.innerHTML = '';
            for (const s of allStreams) {
                if (filter && !(
                    (s.name||'').toLowerCase().includes(filter) ||
                    (s['tvg-country']||'').toLowerCase().includes(filter) ||
                    (s['group-title']||'').toLowerCase().includes(filter) ||
                    (s.url||'').toLowerCase().includes(filter)
                )) continue;
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td>${s.name||''}</td>
                    <td>${s['tvg-country']||''}</td>
                    <td>${s['group-title']||''}</td>
                    <td><a href="${s.url}" target="_blank">link</a></td>
                    <td class="status-cell">${s.status === true ? '<span class=\'status-up\'>UP</span>' : (s.status === false ? '<span class=\'status-down\'>DOWN</span>' : '?')}</td>
                    <td><button onclick="checkStatus(this, '${s.url.replace(/'/g, "\\'")}')">Check</button></td>
                `;
                tbody.appendChild(tr);
            }
        }
        async function checkStatus(btn, url) {
            btn.disabled = true;
            btn.textContent = 'Checking...';
            const resp = await fetch('/check?url=' + encodeURIComponent(url));
            const data = await resp.json();
            btn.closest('tr').querySelector('.status-cell').innerHTML = data.status ? '<span class="status-up">UP</span>' : '<span class="status-down">DOWN</span>';
            btn.disabled = false;
            btn.textContent = 'Check';
        }
        loadStreams();
        document.getElementById('filter').addEventListener('input', renderTable);
        </script>
    </body>
    </html>
    """

@app.get('/streams')
def get_streams():
    # Map 'title' to 'group-title' and leave 'tvg-country' blank if missing
    mapped = []
    for s in streams:
        s = dict(s)  # copy
        if 'group-title' not in s and 'title' in s:
            s['group-title'] = s['title']
        if 'tvg-country' not in s:
            s['tvg-country'] = ''
        mapped.append(dict(s, status=None))
    return JSONResponse(mapped)

@app.get('/check')
def check_stream(url: str):
    # Use cvlc to check stream status (quick check, 3s)
    try:
        result = subprocess.run([
            'cvlc', '--intf', 'dummy', '--play-and-exit', '--run-time', '3', '--network-caching=1000', url
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=6)
        output = (result.stdout.decode(errors='ignore') + result.stderr.decode(errors='ignore')).lower()
        playback_keywords = ['streaming', 'buffering', 'playing', 'audio', 'video', 'decoder', 'demux', 'es out', 'mux', 'input', 'output']
        played = any(keyword in output for keyword in playback_keywords)
        status = played or result.returncode in (0, 1)
    except Exception:
        status = False
    return {"status": status}
