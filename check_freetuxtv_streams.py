from concurrent.futures import ThreadPoolExecutor, as_completed
import re
import requests
import xml.etree.ElementTree as ET
import subprocess
import tempfile
import json
import os

def download_xml(url):
    response = requests.get(url)
    response.raise_for_status()
    return response.content

def extract_stream_urls(xml_content):
    root = ET.fromstring(xml_content)
    urls = []
    for channel in root.findall('.//channel'):
        url_elem = channel.find('url')
        if url_elem is not None and url_elem.text:
            urls.append(url_elem.text.strip())
    return urls

# M3U playlist parser
def extract_m3u_metadata(m3u_content):
    # Returns a list of dicts: {url, country, category, name}
    entries = []
    last_info = {}
    for line in m3u_content.splitlines():
        line = line.strip()
        if line.startswith('#EXTINF:'):
            # Parse metadata
            info = {}
            # Extract group-title (category)
            m = re.search(r'group-title="([^"]+)"', line)
            if m:
                info['category'] = m.group(1)
            else:
                info['category'] = None
            # Extract tvg-country
            m = re.search(r'tvg-country="([^"]+)"', line)
            if m:
                info['country'] = m.group(1)
            else:
                info['country'] = None
            # Extract channel name
            m = re.search(r',([^,]+)$', line)
            if m:
                info['name'] = m.group(1).strip()
            else:
                info['name'] = None
            last_info = info
        elif line and not line.startswith('#') and re.match(r'^https?://', line):
            entry = dict(last_info) if last_info else {}
            entry['url'] = line
            entries.append(entry)
            last_info = {}
    return entries

def test_stream_with_vlc(url, timeout=5):
    # Use cvlc (VLC command line) to play the stream for a few seconds
    # Add options for network caching and user agent
    vlc_args = [
        'cvlc',
        '--intf', 'dummy',
        '--play-and-exit',
        '--run-time', str(timeout),
        '--network-caching=2000',  # 2 seconds network cache
        '--http-user-agent=FreeTuxTV/0.6.8',
        url
    ]
    try:
        result = subprocess.run(
            vlc_args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout+12
        )
        output = (result.stdout.decode(errors='ignore') + result.stderr.decode(errors='ignore')).lower()
        # Check for playback keywords
        playback_keywords = [
            'streaming', 'buffering', 'playing', 'audio', 'video', 'decoder', 'demux', 'es out', 'mux', 'input', 'output'
        ]
        played = any(keyword in output for keyword in playback_keywords)
        # Accept exit code 0 or 1 (VLC sometimes returns 1 for network streams)
        if played or result.returncode in (0, 1):
            return True
        else:
            # Log output for troubleshooting
            with open('failed_streams.log', 'a') as logf:
                logf.write(f'URL: {url}\n')
                logf.write(f'Exit code: {result.returncode}\n')
                logf.write(output + '\n')
                logf.write('-' * 60 + '\n')
            return False
    except Exception as e:
        with open('failed_streams.log', 'a') as logf:
            logf.write(f'URL: {url}\n')
            logf.write(f'Exception: {e}\n')
            logf.write('-' * 60 + '\n')
        return False

def main():
    # XML and M3U playlist URLs
    xml_urls = [    ]
    m3u_urls = [
        # Public IPTV M3U playlists (subject to change, may not always be up)
        'https://iptv-org.github.io/iptv/index.m3u',
        'https://raw.githubusercontent.com/iptv-org/iptv/master/index.m3u',
        'https://raw.githubusercontent.com/iptv-org/iptv/master/streams/us.m3u',
        'https://raw.githubusercontent.com/iptv-org/iptv/master/streams/in.m3u',
        'https://raw.githubusercontent.com/iptv-org/iptv/master/streams/uk.m3u',
        # Add more M3U URLs as needed
    ]
    # Increase timeout for better detection
    stream_timeout = 5
    all_entries = []
    # Process XML URLs (not grouped, just add as entries with url only)
    for xml_url in xml_urls:
        print(f'Downloading XML database from: {xml_url}')
        try:
            xml_content = download_xml(xml_url)
            print('Parsing XML...')
            urls = extract_stream_urls(xml_content)
            print(f'  Found {len(urls)} stream URLs.')
            for url in urls:
                all_entries.append({'url': url, 'country': None, 'category': None, 'name': None})
        except Exception as e:
            print(f'  Failed to process {xml_url}: {e}')
    # Process M3U URLs (with metadata)
    for m3u_url in m3u_urls:
        print(f'Downloading M3U playlist from: {m3u_url}')
        try:
            m3u_content = requests.get(m3u_url, timeout=20).text
            entries = extract_m3u_metadata(m3u_content)
            print(f'  Found {len(entries)} stream entries.')
            all_entries.extend(entries)
        except Exception as e:
            print(f'  Failed to process {m3u_url}: {e}')
    # Remove duplicates by URL
    seen = set()
    unique_entries = []
    for entry in all_entries:
        if entry['url'] not in seen:
            unique_entries.append(entry)
            seen.add(entry['url'])
    print(f'Total unique stream URLs found: {len(unique_entries)}')
    max_workers = 50  # Number of parallel streams to test
    print(f'Testing streams in parallel with {max_workers} workers and {stream_timeout}s timeout...')
    def test_and_log(idx_entry):
        idx, entry = idx_entry
        url = entry['url']
        print(f'Testing {idx+1}/{len(unique_entries)}: {url}')
        if test_stream_with_vlc(url, timeout=stream_timeout):
            print('  -> WORKING')
            return entry
        else:
            print('  -> NOT WORKING')
            return None

    working_entries = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(test_and_log, (i, entry)): entry['url'] for i, entry in enumerate(unique_entries)}
        for future in as_completed(futures):
            result = future.result()
            if result:
                working_entries.append(result)

    # Group by country
    by_country = {}
    for entry in working_entries:
        country = entry.get('country') or 'Unknown'
        by_country.setdefault(country, []).append(entry['url'])
    with open('working_streams_by_country.json', 'w') as f:
        json.dump(by_country, f, indent=2)
    print(f'Saved working streams grouped by country to working_streams_by_country.json')

    # Group by category
    by_category = {}
    for entry in working_entries:
        category = entry.get('category') or 'Unknown'
        by_category.setdefault(category, []).append(entry['url'])
    with open('working_streams_by_category.json', 'w') as f:
        json.dump(by_category, f, indent=2)
    print(f'Saved working streams grouped by category to working_streams_by_category.json')

if __name__ == '__main__':
    main()
