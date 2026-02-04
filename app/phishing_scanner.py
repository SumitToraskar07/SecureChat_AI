import requests
import re
import base64

# REPLACE THIS WITH YOUR ACTUAL API KEY
API_KEY = "85e9a0162afc738d4c2341f304cdefced10c345bc3523cd564d2e81b05d199e8"

def extract_url(message):
    """Finds the first URL in a message."""
    url_pattern = r"(https?://[^\s]+)"
    urls = re.findall(url_pattern, message)
    return urls[0] if urls else None

def scan_url(url):
    """Checks a URL against VirusTotal Database."""
    if not url:
        return "safe"
        
    try:
        # 1. Encode URL for VirusTotal (Base64 without padding)
        url_id = base64.urlsafe_b64encode(url.encode()).decode().strip("=")
        
        headers = {
            "accept": "application/json",
            "x-apikey": API_KEY
        }
        
        # 2. Ask VirusTotal for the report
        api_url = f"https://www.virustotal.com/api/v3/urls/{url_id}"
        response = requests.get(api_url, headers=headers)
        
        if response.status_code == 200:
            data = response.json()
            stats = data['data']['attributes']['last_analysis_stats']
            
            # If ANY engine says it's malicious, we flag it
            if stats['malicious'] > 0 or stats['phishing'] > 0:
                print(f"🚨 Phishing Detected! {stats['malicious']} engines flagged it.")
                return "phishing"
            else:
                return "safe"
        elif response.status_code == 404:
            # URL not in database yet, submit it for scanning (Optional, skipping for speed)
            return "unknown"
        else:
            print(f"VirusTotal Error: {response.status_code}")
            return "error"
            
    except Exception as e:
        print(f"Scanner Error: {e}")
        return "error"