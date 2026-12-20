# 🩸 SpecimenSafe
**Digital patient identification and laboratory labeling system**
PakAngels GenAI & Agentic AI Training · Cohort 12 · Mid Hackathon

## Problem
At Rawalpindi Institute of Cardiology (RIC), blood sample labels are written by hand. With many samples at once, handwriting can be unclear and patients can be misidentified, which is dangerous, especially in emergencies.

## Solution
Scan the patient's existing hospital barcode, show their details for verification, select the prescribed tests, and print clear stickers, one per collection tube.

## How the two parts connect
1. **Hospital database (separate repo `specimensafe-hospital-db`)**: a simulated database of fake patients, hosted free on GitHub.
2. **SpecimenSafe system (this repo)**: fetches patient details from that database, shows them with the test options, and generates the stickers.
Set `HOSPITAL_DB_URL` in the app secrets to the raw `patients.csv` link. If it is not set or unreachable, the app uses its local demo copy.

## Features
- Barcode scan by **camera**, **photo upload**, or **USB scanner / typing**
- Patient name, age and gender shown for **mandatory identity verification**
- Multiple tests per patient; **one sticker per tube type** (EDTA, Serum, Citrate, Fluoride)
- Stickers show full name, age, tube/test type and time (no QR/barcode, to keep it simple); download as PNG or a print-ready PDF (50×30 mm)
- Handles invalid barcodes and missing records
- **AI helper (Groq, free):** reads prescription text and suggests tests. Staff always confirm. Falls back to offline matching if the AI is unavailable
- Session log without patient names

## 100% free stack
Python · Streamlit Community Cloud · GitHub · Groq free API (Llama 3.3) · Pillow · python-barcode · pyzbar. **Total cost: $0.**

## Run locally
```bash
pip install -r requirements.txt
# Linux only: sudo apt install libzbar0
streamlit run app.py
```
Optional AI: copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and add your free key from console.groq.com/keys.

## Deploy (Streamlit Community Cloud)
1. Push this folder to a **public** GitHub repo.
2. Go to share.streamlit.io → **New app** → choose the repo, branch `main`, file `app.py`.
3. **Advanced settings → Secrets**, paste:
   ```toml
   GROQ_API_KEY = "gsk_your_key_here"
   HOSPITAL_DB_URL = "https://raw.githubusercontent.com/<username>/specimensafe-hospital-db/main/patients.csv"
   ```
4. Deploy. `packages.txt` installs the barcode library automatically.

## Files
| File | Purpose |
|---|---|
| `app.py` | Streamlit interface |
| `core.py` | Lookup, grouping, stickers, scanning, AI |
| `data/patients.csv` | **Fake** demo patients |
| `data/tests.csv` | Test catalogue and tube types |
| `requirements.txt`, `packages.txt` | Dependencies |
| `test_core.py` | Self-test (`python test_core.py`) |

## Privacy and safety
- Demo uses fake data only. No real patient data is stored or sent anywhere.
- Only the prescription text is sent to the AI, never names or IDs.
- Printing is locked until staff confirm the patient's identity.

## Future work
Connect to the hospital's real database (with authorization), USB label printer support, user login and audit trail.

## Team
<!-- Add: team name, leader, and all members with their roles -->
