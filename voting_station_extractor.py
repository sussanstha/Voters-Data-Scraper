import requests
from bs4 import BeautifulSoup
import csv
import time
import sys

# Force UTF-8
sys.stdout.reconfigure(encoding='utf-8')

class StationMapper:
    def __init__(self):
        self.api_url = "https://voterlist.election.gov.np/index_process.php"
        self.output_file = "master_station_list.csv"
        
        # Syangja Configuration
        self.province_id = "4"  # Gandaki
        self.district_id = "41" # Syangja
        
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36',
            'X-Requested-With': 'XMLHttpRequest',
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'
        })

    def get_dropdown_options(self, payload):
        """Hits the API and parses the HTML options"""
        try:
            resp = self.session.post(self.api_url, data=payload, timeout=30)
            
            # Unwrap JSON if needed
            html = resp.text
            try:
                data = resp.json()
                if isinstance(data, dict):
                    for v in data.values():
                        if isinstance(v, str) and "<option" in v: html = v
                elif isinstance(data, str) and "<option" in data: html = data
            except: pass

            soup = BeautifulSoup(html, 'html.parser')
            options = []
            for opt in soup.find_all('option'):
                val = opt.get('value')
                text = opt.text.strip()
                if val and "---" not in text:
                    options.append((val, text))
            return options
        except Exception as e:
            print(f"[!] API Error: {e}")
            return []

    def run(self):
        print("[-] Mapping Polling Stations for Syangja...")
        
        with open(self.output_file, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(['Muni_ID', 'Muni_Name', 'Ward', 'Station_ID', 'Station_Name'])

            # 1. Get Municipalities
            # Note: API expects 'district' key to return Munis
            munis = self.get_dropdown_options({'district': self.district_id, 'list_type': 'vdc'})
            print(f"[*] Found {len(munis)} Municipalities")

            for m_id, m_name in munis:
                print(f"  > Scanning: {m_name}")
                
                # 2. Get Wards
                # Note: API expects 'vdc' key to return Wards
                wards = self.get_dropdown_options({'vdc': m_id, 'list_type': 'ward'})
                
                for w_id, w_text in wards: # w_text is the visible ward number
                    
                    # 3. Get Stations
                    # Note: API expects 'vdc' + 'ward' + 'list_type=reg_centre'
                    stations = self.get_dropdown_options({
                        'vdc': m_id,
                        'ward': w_id,
                        'list_type': 'reg_centre'
                    })
                    
                    for s_id, s_name in stations:
                        writer.writerow([m_id, m_name, w_text, s_id, s_name])
                        print(f"    + Found: Ward {w_text} | {s_name}")
                        
                    time.sleep(0.5) # Polite delay

        print(f"\n[*] DONE! Saved to {self.output_file}")

if __name__ == "__main__":
    StationMapper().run()