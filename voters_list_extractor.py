import time
import csv
import os
import sys

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, StaleElementReferenceException

# 1. FORCE UTF-8 FOR WINDOWS TERMINAL
sys.stdout.reconfigure(encoding="utf-8-sig")

class VoterScraper:
    def __init__(self):
        # --- PATH SETUP ---
        script_dir = os.path.dirname(os.path.abspath(__file__))
        self.input_file = os.path.join(script_dir, "master_station_list.txt") 
        self.output_file = os.path.join(script_dir, "syangja_voters_final.csv")
        
        self.seen_voter_ids = set()

        # 2. LOAD PREVIOUS PROGRESS
        if os.path.exists(self.output_file):
            try:
                with open(self.output_file, "r", encoding="utf-8-sig") as f:
                    reader = csv.reader(f)
                    next(reader, None) # Skip Header
                    for row in reader:
                        if len(row) > 7:
                            self.seen_voter_ids.add(row[5]) # Voter ID
            except: pass
        else:
            with open(self.output_file, "w", newline="", encoding="utf-8-sig") as f:
                csv.writer(f).writerow([
                    "Province", "District", "Municipality", "Ward", "Station",
                    "Voter_ID", "Name", "Age", "Gender", "Spouse", "Parent"
                ])

        # 3. BROWSER SETUP
        options = webdriver.ChromeOptions()
        options.add_argument("--start-maximized")
        
        # BRAVE DETECTION
        possible_paths = [
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Users\Rahul\AppData\Local\BraveSoftware\Brave-Browser\Application\brave.exe"
        ]
        for path in possible_paths:
            if os.path.exists(path):
                print(f"[-] Found Brave at: {path}")
                options.binary_location = path
                break
        
        print("[-] Launching Browser...")
        self.driver = webdriver.Chrome(options=options)
        self.wait = WebDriverWait(self.driver, 20) 

    def select_value(self, element_id, value):
        try:
            # Wait for dropdown to populate
            self.wait.until(lambda d: len(Select(d.find_element(By.ID, element_id)).options) > 1)
            sel = Select(self.driver.find_element(By.ID, element_id))
            sel.select_by_value(value)
            # Wait for AJAX
            time.sleep(2.5) 
            return True
        except Exception as e:
            print(f"    [!] Error selecting {value} in {element_id}: {e}")
            return False

    def scrape_pagination(self, meta_info):
        """Scrapes table pages"""
        # 1. Expand to 100 entries
        try:
            sel = Select(self.driver.find_element(By.NAME, "tbl_data_length"))
            sel.select_by_value("100")
            # Wait for expansion
            time.sleep(3) 
        except: pass

        while True:
            # Re-find rows every loop to avoid stale elements
            rows = self.driver.find_elements(By.CSS_SELECTOR, "#tbl_data tbody tr")
            batch = []
            first_id = None

            for i, r in enumerate(rows):
                try:
                    cols = r.find_elements(By.TAG_NAME, "td")
                    if len(cols) >= 7:
                        v_id = cols[1].text.strip()
                        if i == 0: first_id = v_id
                        
                        if v_id in self.seen_voter_ids: continue
                        self.seen_voter_ids.add(v_id)

                        batch.append(meta_info + [
                            v_id,                 
                            cols[2].text.strip(), 
                            cols[3].text.strip(), 
                            cols[4].text.strip(), 
                            cols[5].text.strip(), 
                            cols[6].text.strip()  
                        ])
                except StaleElementReferenceException: continue

            if batch:
                with open(self.output_file, "a", newline="", encoding="utf-8-sig") as f:
                    csv.writer(f).writerows(batch)
                print(f"      [+] Saved {len(batch)} voters")
            else:
                print("      [.] Page done.")

            # Pagination
            try:
                next_btn = self.driver.find_element(By.ID, "tbl_data_next")
                if "disabled" in next_btn.get_attribute("class"): 
                    break 

                self.driver.execute_script("arguments[0].click();", next_btn)
                
                # Wait for page update
                if first_id:
                    self.wait.until(lambda d: d.find_element(By.CSS_SELECTOR, "#tbl_data tbody tr:nth-child(1) td:nth-child(2)").text != first_id)
                else: time.sleep(2)
            except: break

    def process_station(self, row):
        try:
            muni_id = row[0]
            muni_name = row[1]
            ward_val = row[2]
            station_id = row[3]
            station_name = row[4]
        except IndexError:
            return 

        print(f"\n[*] Processing: {muni_name} | Ward {ward_val} | {station_name}")

        self.driver.get("https://voterlist.election.gov.np/")

        try:
            if not self.select_value("state", "4"): return
            if not self.select_value("district", "41"): return
            if not self.select_value("vdc_mun", muni_id): return
            if not self.select_value("ward", ward_val): return
            if not self.select_value("reg_centre", station_id): return

            # --- SUBMIT AND SCRAPE ---
            try:
                # Find Button
                try: btn = self.driver.find_element(By.ID, "btn_submit")
                except: btn = self.driver.find_element(By.CSS_SELECTOR, ".btn-success")
                
                # Click aggressively
                self.driver.execute_script("arguments[0].click();", btn)
                
                # WAIT FOR TABLE (Increased Robustness)
                WebDriverWait(self.driver, 20).until(
                    EC.presence_of_element_located((By.ID, "tbl_data"))
                )
                
                # If we get here, table exists. Scrape it.
                self.scrape_pagination(["Gandaki", "Syangja", muni_name, ward_val, station_name])
                
            except TimeoutException:
                print("      [!] Table did not load. Saving screenshot...")
                self.driver.save_screenshot("error_screenshot.png")
                print("      [!] Check 'error_screenshot.png' on your desktop to see what happened.")

        except Exception as e:
            print(f"      [!] Error: {e}")

    def run(self):
        # 1. READ FILE
        encodings_to_try = ['utf-8-sig', 'utf-16', 'cp1252']
        file_content = None
        for enc in encodings_to_try:
            try:
                with open(self.input_file, "r", encoding=enc) as f:
                    file_content = f.read()
                break
            except UnicodeDecodeError: continue
        
        if not file_content:
            print("[!] CRITICAL: Could not read file.")
            return

        # 2. DETECT DELIMITER (Fixed for older Python)
        delimiter = ','
        if '\t' in file_content.splitlines()[0]: 
            delimiter = '\t'
            print("[-] Detected TAB delimiter")
        else:
            print("[-] Detected COMMA delimiter")

        # 3. PARSE
        from io import StringIO
        reader = csv.reader(StringIO(file_content), delimiter=delimiter)
        next(reader, None) # Skip Header
        rows = list(reader)

        print(f"[-] Stations to process: {len(rows)}")
        
        # 4. LOOP
        for row in rows:
            self.process_station(row)
        
        print("\n[*] DONE! All stations processed.")
        self.driver.quit()

if __name__ == "__main__":
    VoterScraper().run()