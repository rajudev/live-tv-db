import requests
import concurrent.futures
import datetime
import re
import sys

# ANSI color codes
RESET = "\033[0m"
BOLD = "\033[1m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
MAGENTA = "\033[35m"
BLUE = "\033[34m"

PLAYLIST_PREFIX = 'working_streams_'
TIME_FORMAT = '%Y%m%d_%H%M%S'
TIMEOUT = 8  # seconds

def print_banner():
    print(f"{BOLD}{CYAN}╔════════════════════════════════════════════════════╗")
    print(f"║         IPTV Stream Checker - Live TV DB          ║")
    print(f"╚════════════════════════════════════════════════════╝{RESET}")

def fetch_playlist_urls(playlist_url):
    print(f"{BOLD}{BLUE}Fetching playlist from:{RESET} {playlist_url}")
    try:
        resp = requests.get(playlist_url, timeout=TIMEOUT)
        resp.raise_for_status()
    except Exception as e:
        print(f"{RED}Failed to fetch playlist: {e}{RESET}")
        sys.exit(1)
    lines = resp.text.splitlines()
    urls = [line.strip() for line in lines if line.strip() and not line.startswith('#')]
    print(f"{GREEN}Found {len(urls)} stream URLs in playlist.{RESET}")
    return urls

def is_stream_working(url):
    try:
        print(f"{YELLOW}Checking:{RESET} {url}")
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; IPTVChecker/1.0)"
        }
        resp = requests.get(url, headers=headers, timeout=TIMEOUT, stream=True)
        if resp.status_code in (200, 206):
            content_type = resp.headers.get('Content-Type', '')
            if re.search(r'video|mpegurl|audio|octet-stream', content_type, re.I):
                print(f"{GREEN}✔ Stream OK:{RESET} {url}")
                return url
            else:
                print(f"{MAGENTA}✖ Unsupported content-type:{RESET} {content_type} {BLUE}({url}){RESET}")
        else:
            print(f"{RED}✖ Bad status code:{RESET} {resp.status_code} {BLUE}({url}){RESET}")
        return None
    except Exception as e:
        print(f"{RED}✖ Error:{RESET} {e} {BLUE}({url}){RESET}")
        return None

def main():
    print_banner()
    playlist_url = input(f"{BOLD}{CYAN}Enter playlist URL{RESET} (default: https://iptv-org.github.io/iptv/index.category.m3u): ").strip()
    if not playlist_url:
        playlist_url = "https://iptv-org.github.io/iptv/index.category.m3u"
    urls = fetch_playlist_urls(playlist_url)

    working_streams = []
    print(f"\n{BOLD}{CYAN}Checking {len(urls)} streams in parallel...{RESET}\n")
    with concurrent.futures.ThreadPoolExecutor(max_workers=1000) as executor:
        results = executor.map(is_stream_working, urls)
        for url in results:
            if url:
                working_streams.append(url)

    print(f"\n{BOLD}{CYAN}Summary:{RESET}")
    print(f"{GREEN}{len(working_streams)} working streams{RESET} {BOLD}found out of{RESET} {YELLOW}{len(urls)} checked{RESET}.\n")
    if working_streams:
        now = datetime.datetime.now().strftime(TIME_FORMAT)
        playlist_file = f"{PLAYLIST_PREFIX}{now}.m3u"
        print(f"{BOLD}{CYAN}Writing working streams to:{RESET} {playlist_file} ...")
        with open(playlist_file, 'w') as f:
            f.write("#EXTM3U\n")
            for url in working_streams:
                f.write(f"#EXTINF:-1,{url}\n{url}\n")
        print(f"{GREEN}Done. Working streams saved to {playlist_file}{RESET}")
    else:
        print(f"{RED}No working streams found.{RESET}")

if __name__ == "__main__":
    main()