import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
from PIL import Image

import core

st.set_page_config(page_title="SpecimenSafe", page_icon="🩸", layout="centered")


def secret(name, default=""):
    try:
        return st.secrets[name]
    except Exception:
        return os.environ.get(name, default)


GROQ_KEY = secret("GROQ_API_KEY")
GROQ_MODEL = secret("GROQ_MODEL", "llama-3.3-70b-versatile")

ss = st.session_state
ss.setdefault("code", "")
ss.setdefault("log", [])
ss.setdefault("last_image", None)
ss.setdefault("suggest_msg", None)
ss.setdefault("scan_n", 0)

HOSPITAL_DB_URL = secret("HOSPITAL_DB_URL")


@st.cache_data(ttl=60)
def get_patients(url):
    return core.fetch_patients(url)


PATIENTS, DB_SOURCE = get_patients(HOSPITAL_DB_URL)
TESTS = core.load_tests()
TEST_LABEL = {r.test_id: f"{r.test_name} · {r.tube}" for r in TESTS.itertuples()}


# ---------- callbacks ----------
def set_code(code):
    code = core.normalize_code(code)
    if code != ss.code:
        ss.code = code
        ss.suggest_msg = None


def new_patient():
    ss.code = ""
    ss.suggest_msg = None
    ss.scan_n += 1  # new keys give a fresh, empty camera / upload box


def run_suggest(code):
    text = ss.get(f"rx_{code}", "").strip()
    if not text:
        ss.suggest_msg = ("warning", "Type or paste the prescription text first.")
        return
    if GROQ_KEY:
        try:
            ids = core.suggest_ai(text, GROQ_KEY, GROQ_MODEL)
            ss[f"tests_{code}"] = ids
            ss.suggest_msg = ("success", f"AI suggested {len(ids)} test(s). Please check them against the prescription.")
            return
        except Exception as e:
            ss.suggest_msg = ("warning", f"AI error: {type(e).__name__}: {str(e)[:200]}. Offline matching was used.")
    else:
        ss.suggest_msg = ("info", "No AI key set, so offline matching was used. Please check the tests.")
    ss[f"tests_{code}"] = core.suggest_keyword(text)


# ---------- header ----------
st.title("🩸 SpecimenSafe")
st.caption("Digital patient identification and laboratory labeling · Prototype with fake patient data")

with st.sidebar:
    st.header("About")
    st.write("Scan the hospital barcode slip, verify the patient, pick the tests, and print clear stickers for each blood tube.")
    st.write("**Database:** " + ("✅ Hospital DB (remote)" if DB_SOURCE == "remote" else "⚪ Local demo copy"))
    st.write("**AI helper:** " + ("✅ Groq connected" if GROQ_KEY else "⚪ Offline matching (no key set)"))
    st.write("**Privacy:** demo data only. Only prescription text (never names) goes to the AI.")
    st.button("🔄 Next patient", on_click=new_patient, width="stretch")

# ---------- step 1: scan ----------
st.subheader("1 · Scan the patient barcode")
method = st.radio("Scan method", ["⌨️ Type / USB scanner", "📷 Camera", "🖼️ Upload photo"],
                  horizontal=True, label_visibility="collapsed")

if method.startswith("⌨️"):
    with st.form("manual", clear_on_submit=True):
        typed = st.text_input("Barcode", placeholder="Scan with a USB scanner or type, e.g. RIC-100001")
        if st.form_submit_button("Search patient", width="stretch"):
            set_code(typed)
else:
    img_file = (st.camera_input("Point the camera at the barcode slip", key=f"cam_{ss.scan_n}")
                if method.startswith("📷") else st.file_uploader("Barcode photo", type=["png", "jpg", "jpeg"], key=f"up_{ss.scan_n}"))
    if img_file is not None:
        data = img_file.getvalue()
        if ss.last_image != hash(data):
            ss.last_image = hash(data)
            found = core.decode_barcode(Image.open(img_file))
            if found:
                set_code(found)
            else:
                st.warning("Could not read a barcode. Hold it steady, closer and well lit, or type the code instead.")

# ---------- step 2: verify ----------
code = ss.code
if not code:
    st.info("Waiting for a barcode…")
else:
    st.subheader("2 · Check the patient")
    if not core.is_valid_format(code):
        st.error(f"Invalid barcode: “{code}”. Please scan again.")
        st.stop()
    patient = core.lookup_patient(code, PATIENTS)
    if patient is None:
        st.error(f"No patient record found for “{code}”. Check the slip and scan again.")
        st.stop()

    with st.container(border=True):
        st.markdown(f"### {patient['full_name']}")
        c1, c2, c3 = st.columns(3)
        c1.metric("Age", patient["age"])
        c2.metric("Gender", patient["gender"])
        c3.metric("Patient ID", patient["barcode"])
    verified = st.checkbox("I checked the name and age with the patient or attendant",
                           key=f"verified_{code}")

    # ---------- step 3: tests ----------
    st.subheader("3 · Select tests")
    st.text_area("Prescription text (optional, for AI suggestions)", key=f"rx_{code}", height=90,
                 placeholder="e.g. Trop I, CK-MB, CBC, lipid profile, PT/INR")
    st.button("✨ Suggest tests from prescription", on_click=run_suggest, args=(code,))
    if ss.suggest_msg:
        getattr(st, ss.suggest_msg[0])(ss.suggest_msg[1])
    selected = st.multiselect("Tests (you can choose more than one)", options=list(TEST_LABEL),
                              format_func=TEST_LABEL.get, key=f"tests_{code}",
                              placeholder="Choose tests from the doctor's prescription")

    # ---------- step 4: stickers ----------
    st.subheader("4 · Generate stickers")
    if not verified:
        st.caption("Tick the identity check above to unlock printing.")
    if st.button("🖨️ Generate stickers", type="primary", disabled=not (verified and selected),
                 width="stretch"):
        now = datetime.now(ZoneInfo("Asia/Karachi"))
        items = core.stickers_for(patient, selected, now)
        ss["generated"] = {
            "code": code, "sig": tuple(sorted(selected)),
            "items": [(tube, tests, core.png_bytes(img)) for tube, tests, img in items],
            "pdf": core.pdf_bytes([img for _, _, img in items]),
        }
        ss.log.append({"Time": now.strftime("%H:%M:%S"), "Patient ID": code,
                       "Tests": ", ".join(TEST_LABEL[t].split(" · ")[0] for t in selected),
                       "Stickers": len(items)})

    gen = ss.get("generated")
    if gen and gen["code"] == code:
        if gen["sig"] != tuple(sorted(selected)):
            st.warning("The test selection changed. Press **Generate stickers** again.")
        else:
            st.success(f"{len(gen['items'])} sticker(s) ready, one per tube. Print and attach them.")
            for i, (tube, tests, png) in enumerate(gen["items"]):
                st.image(png, caption=f"{tube}: {', '.join(tests)}", width=380)
                st.download_button(f"⬇️ Download {tube} sticker (PNG)", png,
                                   file_name=f"{code}_{i + 1}.png", mime="image/png", key=f"dl_{i}")
            st.download_button("🖨️ Download all stickers (PDF, 50×30 mm)", gen["pdf"],
                               file_name=f"{code}_stickers.pdf", mime="application/pdf",
                               type="primary", width="stretch")

# ---------- extras ----------
st.divider()
if ss.log:
    with st.expander("Session log (no patient names)"):
        df = pd.DataFrame(ss.log)
        st.dataframe(df, hide_index=True, width="stretch")
        st.download_button("Download log (CSV)", df.to_csv(index=False), "session_log.csv", "text/csv")


@st.cache_data
def demo_png(c):
    return core.png_bytes(core.demo_barcode_png(c))


with st.expander("🧪 Demo barcodes (fake patients) to test scanning"):
    st.caption("Open this on another screen or print it, then scan with the camera.")
    for r in PATIENTS.itertuples():
        st.image(demo_png(r.barcode), caption=f"{r.barcode} · {r.full_name}", width=320)
