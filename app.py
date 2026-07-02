"""
Phonics Quest - Streamlit Parent Dashboard
==========================================
This app implements a visual control panel for parents. It allows them to:
1. View and edit the child's learning profile (target phonics sounds, reading tier, and interests).
2. Save changes directly back to data/progress_vault.json.
3. Select an active phonics sound and interest to trigger story generation.
4. Preview the generated story draft (HITL Gateway) before writing it to disk.
5. Render the final story HTML in a beautiful preview frame.
6. Evaluate a child's reading audio (either using live Gemini API or via simulated buttons)
   and display evaluation logs on screen, automatically updating vault mastery.
"""

import os
import json
import re
import sys
import streamlit as st
import streamlit.components.v1 as components

# ==========================================
# CONSTANTS & CONFIGURATION
# ==========================================
VAULT_PATH = os.path.join("data", "progress_vault.json")
OUTPUT_DIR = "output"
AUDIO_PATH = os.path.join(".", "child_reading.wav")

# Set up page configurations
st.set_page_config(
    page_title="Phonics Quest - Parent Dashboard",
    page_icon="🌌",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Standard Phonics Sounds Grouped by Level
PHONICS_LEVELS = {
    "Tier 1 (CVC Sounds)": ["a", "e", "i", "o", "u", "p", "b", "t", "d", "g", "f", "m", "n"],
    "Tier 2 (Digraphs & Blends)": ["ch", "sh", "th", "wh", "ck", "ng", "qu", "ee", "oo", "ai", "ay"],
    "Tier 3 (Complex Blends)": ["str", "spl", "scr", "thr", "shr", "tch", "igh", "ear", "air"]
}

# ==========================================
# HELPER FUNCTIONS (VAULT I/O)
# ==========================================
def load_vault_raw(vault_path=VAULT_PATH):
    """Reads progress_vault.json directly from disk."""
    if not os.path.exists(vault_path):
        # Create a default vault file if missing
        os.makedirs(os.path.dirname(vault_path), exist_ok=True)
        default_vault = {
            "active_profile": {
                "id": "CHILD_A",
                "reading_tier": 2,
                "target_phonics_sounds": [{"sound": "str", "status": "mastered"}],
                "interests": ["space", "cycling"]
            }
        }
        with open(vault_path, "w", encoding="utf-8") as f:
            json.dump(default_vault, f, indent=4)
            
    try:
        with open(vault_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        st.error(f"Error loading progress vault: {e}")
        return None

def save_vault(data, vault_path=VAULT_PATH):
    """Writes the vault data dictionary back to progress_vault.json."""
    try:
        os.makedirs(os.path.dirname(vault_path), exist_ok=True)
        with open(vault_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
        return True
    except Exception as e:
        st.error(f"Error saving progress vault: {e}")
        return False

# ==========================================
# SPEECH EVALUATION LOGIC (NON-BLOCKING)
# ==========================================
def run_speech_evaluation_agent(audio_path, target_sound, story_text):
    """
    Analyzes the child's reading audio. 
    Attempts to call Gemini API if key is present, otherwise returns None to trigger Streamlit simulation UI.
    """
    logs = []
    logs.append("[*] Speech Evaluator Agent initiated.")
    logs.append(f"[*] Target phonics sound: '{target_sound}'")
    logs.append(f"[*] Reading audio from {audio_path}...")
    
    if not os.path.exists(audio_path) or os.path.getsize(audio_path) == 0:
        logs.append("[Error] Audio file is missing or empty (0 bytes).")
        return False, logs
        
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key:
        try:
            from google import genai
            from google.genai import types
            
            client = genai.Client(api_key=api_key)
            logs.append("[*] Contacting Gemini API for audio analysis...")
            
            with open(audio_path, "rb") as f:
                audio_bytes = f.read()
                
            prompt = (
                f"You are the Speech Evaluator Agent for Phonics Quest.\n"
                f"Analyze the child's reading audio to check if they correctly pronounced "
                f"the target phonics sound: '{target_sound}' (e.g. 'str') while reading the "
                f"following story:\n\n{story_text}\n\n"
                f"Respond with exactly 'PASS' if the target sound was pronounced correctly, "
                f"or 'FAIL' if the child struggled or pronounced it incorrectly. "
                f"Do not include any other words or punctuation."
            )
            
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=[
                    types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"),
                    prompt
                ],
                config=types.GenerateContentConfig(temperature=0.0)
            )
            result = response.text.strip().upper()
            logs.append(f"[*] Speech Evaluator Agent response: {result}")
            
            return "PASS" in result, logs
        except Exception as e:
            logs.append(f"[Warning] Gemini API audio analysis failed: {e}. Falling back to parent simulation.")
            return None, logs
    else:
        logs.append("[*] No GEMINI_API_KEY detected. Speech Evaluator requires manual parental simulation.")
        return None, logs

# ==========================================
# APP SESSION STATE INITIALIZATION
# ==========================================
if "story_draft" not in st.session_state:
    st.session_state.story_draft = None
if "active_sound" not in st.session_state:
    st.session_state.active_sound = None
if "active_interest" not in st.session_state:
    st.session_state.active_interest = None
if "story_approved" not in st.session_state:
    st.session_state.story_approved = False
if "approved_story_path" not in st.session_state:
    st.session_state.approved_story_path = None
if "eval_logs" not in st.session_state:
    st.session_state.eval_logs = None
if "eval_result" not in st.session_state:
    st.session_state.eval_result = None
if "eval_finished" not in st.session_state:
    st.session_state.eval_finished = False
if "show_simulation_buttons" not in st.session_state:
    st.session_state.show_simulation_buttons = False

# Read vault data
vault_data = load_vault_raw()
if not vault_data:
    st.stop()

active_profile = vault_data.get("active_profile", {})
profile_id = active_profile.get("id", "CHILD_A")
masked_name = f"[[{profile_id}]]"

active_target_sound = active_profile.get("active_target_sound", "sh")

# Normalise target sounds to a dict of {sound: status}
target_sounds_dict = {}
for s in active_profile.get("target_phonics_sounds", []):
    if isinstance(s, dict):
        target_sounds_dict[s.get("sound")] = s.get("status", "needs_practice")
    elif isinstance(s, str):
        target_sounds_dict[s] = "needs_practice"

interests = active_profile.get("interests", ["space"])
reading_tier = active_profile.get("reading_tier", 2)

# ==========================================
# SIDEBAR - PROFILE CONFIGURATION
# ==========================================
st.sidebar.markdown(f"## 🌌 Profile: {masked_name}")
st.sidebar.markdown("Manage progress vault settings below.")

# 1. Reading Tier Selection
new_reading_tier = st.sidebar.slider(
    "Current Reading Tier",
    min_value=1,
    max_value=3,
    value=reading_tier,
    help="Determines phonetic complexity (Tier 1: CVC, Tier 2: blends, Tier 3: complex)"
)

# 2. Phonics Sounds Selection Grouped by Level
st.sidebar.markdown("### Target Phonics Sounds")

selected_sounds = {}

# Keep track of sounds checked in UI
for title, level_sounds in PHONICS_LEVELS.items():
    with st.sidebar.expander(title, expanded=(title == f"Tier {new_reading_tier} (Digraphs & Blends)" or title == f"Tier {new_reading_tier} (Complex Blends)")):
        # Lay out checkboxes in columns for compact UI
        cols = st.columns(3)
        for idx, sound in enumerate(level_sounds):
            col = cols[idx % 3]
            
            # Check if this sound is currently target in vault
            is_target = sound in target_sounds_dict
            
            # Label decorations based on mastery status
            status_suffix = ""
            if is_target:
                status = target_sounds_dict[sound]
                status_suffix = " ⭐" if status == "mastered" else " 📖"
                
            checked = col.checkbox(
                f"{sound}{status_suffix}", 
                value=is_target, 
                key=f"chk_{sound}"
            )
            
            if checked:
                # Keep existing status or default to needs_practice
                status = target_sounds_dict.get(sound, "needs_practice")
                selected_sounds[sound] = status

# 3. Add Custom / Extra Phonics Sound
with st.sidebar.expander("➕ Add Custom Sound"):
    custom_sound_input = st.text_input("Enter Sound (e.g. spl)", key="custom_sound").strip().lower()
    if custom_sound_input:
        # Check if already added
        is_target = custom_sound_input in target_sounds_dict
        status_suffix = ""
        if is_target:
            status_suffix = " ⭐" if target_sounds_dict[custom_sound_input] == "mastered" else " 📖"
        
        checked = st.checkbox(
            f"Target: {custom_sound_input}{status_suffix}", 
            value=is_target, 
            key=f"chk_{custom_sound_input}"
        )
        if checked:
            status = target_sounds_dict.get(custom_sound_input, "needs_practice")
            selected_sounds[custom_sound_input] = status

# 4. Interests Configuration
st.sidebar.markdown("### Child Interests")
interests_str = st.sidebar.text_area(
    "Interests (comma-separated)",
    value=", ".join(interests),
    help="Interests will guide the Author Agent context when generating bedtime stories."
)
# Clean up user interests input
new_interests = [i.strip().lower() for i in interests_str.split(",") if i.strip()]

# 5. Save Button
if st.sidebar.button("💾 Save Profile", use_container_width=True):
    # Construct updated target sounds list format
    updated_sounds = []
    for s, stat in selected_sounds.items():
        if stat == "mastered":
            updated_sounds.append({"sound": s, "status": "mastered"})
        else:
            updated_sounds.append(s)
        
    vault_data["active_profile"]["reading_tier"] = new_reading_tier
    vault_data["active_profile"]["target_phonics_sounds"] = updated_sounds
    vault_data["active_profile"]["interests"] = new_interests
    
    # If the active target sound is no longer in the list of target sounds, pick the first one
    if active_target_sound not in selected_sounds:
        active_target_sound = list(selected_sounds.keys())[0] if selected_sounds else "sh"
    vault_data["active_profile"]["active_target_sound"] = active_target_sound
    
    if save_vault(vault_data):
        st.sidebar.success("Vault profile updated successfully!")
        st.rerun()

# ==========================================
# MAIN PANEL - DASHBOARD HEADLINE
# ==========================================
st.title("🌌 Phonics Quest Parent Dashboard")
st.markdown("Craft personalized, decodable stories and review pronunciation feedback.")

# Display Profile Summary Card in Main Panel
sum_col1, sum_col2, sum_col3 = st.columns(3)
with sum_col1:
    st.metric("Child Profile", masked_name)
with sum_col2:
    st.metric("Reading Tier", f"Tier {reading_tier}")
with sum_col3:
    # Compile sound metrics
    mastered_count = sum(1 for stat in target_sounds_dict.values() if stat == "mastered")
    total_sounds = len(target_sounds_dict)
    st.metric("Mastered Sounds", f"{mastered_count} / {total_sounds}")

st.markdown("---")

# ==========================================
# MAIN PANEL - STORY GENERATION CONTROLS
# ==========================================
st.subheader("📝 Story Generation Settings")

gen_col1, gen_col2 = st.columns(2)

# Populates target sound option lists from saved profile targets
target_sounds_list = list(target_sounds_dict.keys())
if not target_sounds_list:
    target_sounds_list = ["str"] # Default fallback

try:
    active_sound_index = target_sounds_list.index(active_target_sound)
except ValueError:
    active_sound_index = 0

with gen_col1:
    active_sound = st.selectbox(
        "Choose Target Phonics Sound",
        options=target_sounds_list,
        index=active_sound_index,
        help="Select a phonics blend target from the child's profile to practice."
    )

with gen_col2:
    active_interest = st.selectbox(
        "Choose Story Interest Context",
        options=interests if interests else ["space"],
        help="Select which interest will shape the theme of the generated story."
    )

# Prompt story generation
if st.button("🚀 Generate Bedtime Story", type="primary", use_container_width=True):
    # Reset generation & evaluation state
    st.session_state.story_draft = None
    st.session_state.story_approved = False
    st.session_state.approved_story_path = None
    st.session_state.eval_logs = None
    st.session_state.eval_result = None
    st.session_state.eval_finished = False
    st.session_state.show_simulation_buttons = False
    
    # Save active_target_sound in the vault before generation so that it is persisted
    vault_data["active_profile"]["active_target_sound"] = active_sound
    save_vault(vault_data)
    
    with st.spinner("Author Agent is compiling details and crafting story..."):
        # Append main file directory to path to ensure modules are resolved
        sys.path.append(os.path.abspath("."))
        from main import generate_story
        
        # Prepare profile parameter matching main.py signature
        profile_param = {
            "name": masked_name,
            "tier": reading_tier,
            "active_target_sound": active_sound,
            "target_sounds": target_sounds_list,
            "interests": interests
        }
        
        # Invoke generation
        draft = generate_story(profile_param, active_sound, active_interest)
        
        st.session_state.story_draft = draft
        st.session_state.active_sound = active_sound
        st.session_state.active_interest = active_interest

# ==========================================
# HUMAN-IN-THE-LOOP (HITL) GATEWAY
# ==========================================
if st.session_state.story_draft is not None and not st.session_state.story_approved:
    st.markdown("### 🔍 Human-in-the-Loop Review Gateway")
    st.warning("Story draft generated. Parents must review and approve the draft before saving it to the output folder.")
    
    # Render the draft in a styled box
    st.markdown(
        f"""
        <div style="background-color: rgba(255,255,255,0.05); padding: 20px; border-radius: 10px; border: 1px solid rgba(255,255,255,0.1); margin-bottom: 20px;">
            <h4 style="margin-top:0;">Story Draft (Exactly {len(st.session_state.story_draft)} Sentences)</h4>
            <ol>
                {"".join([f"<li style='margin-bottom:8px; font-size:1.1rem;'>{s}</li>" for s in st.session_state.story_draft])}
            </ol>
        </div>
        """,
        unsafe_allow_html=True
    )
    
    hitl_col1, hitl_col2 = st.columns(2)
    
    # HITL: Approve
    if hitl_col1.button("✅ Approve & Save Story", use_container_width=True):
        sys.path.append(os.path.abspath("."))
        from main import create_html_output
        
        # Save HTML file
        saved_path = create_html_output(
            masked_name, 
            st.session_state.active_sound, 
            st.session_state.active_interest, 
            st.session_state.story_draft
        )
        st.session_state.approved_story_path = saved_path
        st.session_state.story_approved = True
        st.success(f"Story approved! Saved to {saved_path}.")
        st.rerun()
        
    # HITL: Reject
    if hitl_col2.button("❌ Reject & Discard", use_container_width=True):
        st.session_state.story_draft = None
        st.warning("Story draft rejected and discarded.")
        st.rerun()

# ==========================================
# RENDER HTML STORY PREVIEW
# ==========================================
if st.session_state.story_approved and st.session_state.approved_story_path:
    st.markdown("### 📖 Active Bedtime Story Preview")
    
    if os.path.exists(st.session_state.approved_story_path):
        with open(st.session_state.approved_story_path, "r", encoding="utf-8") as f:
            html_content = f.read()
            
        # Display the premium glassmorphism template directly on screen
        components.html(html_content, height=520, scrolling=True)
        st.info("💡 To print this story, use the interactive 'Print Story' button inside the card above.")
    else:
        st.error("Saved HTML story file could not be found.")

    st.markdown("---")

    # ==========================================
    # MULTI-AGENT AUDIO EVALUATION
    # ==========================================
    st.subheader("🎙️ Speech Evaluator Feedback Logs")
    
    # Display audio source control
    st.markdown("Review a WAV recording of the child reading the story to evaluate pronunciation.")
    
    audio_present = os.path.exists(AUDIO_PATH)
    
    col_aud1, col_aud2, col_aud3 = st.columns([2, 2, 2])
    
    with col_aud1:
        if audio_present:
            st.success(f"Local recording `{os.path.basename(AUDIO_PATH)}` detected!")
            st.audio(AUDIO_PATH)
        else:
            st.info("No recording found. Record audio or upload a file.")

    with col_aud2:
        st.markdown("**🎙️ Option A: Record Directly**")
        mic_audio = st.audio_input("Record reading practice", label_visibility="collapsed")
        if mic_audio is not None:
            mic_bytes = mic_audio.read()
            # Byte-comparison guard to avoid infinite reruns
            existing_bytes = b""
            if os.path.exists(AUDIO_PATH):
                with open(AUDIO_PATH, "rb") as f:
                    existing_bytes = f.read()
            if mic_bytes != existing_bytes:
                with open(AUDIO_PATH, "wb") as f:
                    f.write(mic_bytes)
                st.success("Audio recorded and saved!")
                st.rerun()

    with col_aud3:
        st.markdown("**📂 Option B: Upload WAV File**")
        uploaded_file = st.file_uploader("Upload Child Audio (WAV)", type=["wav"], label_visibility="collapsed")
        if uploaded_file is not None:
            uploaded_bytes = uploaded_file.getvalue()
            # Byte-comparison guard to avoid infinite reruns
            existing_bytes = b""
            if os.path.exists(AUDIO_PATH):
                with open(AUDIO_PATH, "rb") as f:
                    existing_bytes = f.read()
            if uploaded_bytes != existing_bytes:
                with open(AUDIO_PATH, "wb") as f:
                    f.write(uploaded_bytes)
                st.success("Audio uploaded and saved!")
                st.rerun()

    # Trigger Evaluation
    if st.button("🔍 Run Speech Evaluator Agent", type="secondary", use_container_width=True):
        if not os.path.exists(AUDIO_PATH):
            st.error("Cannot run speech evaluator: No audio file exists. Please upload a recording or use the simulator below.")
        else:
            story_text = " ".join(st.session_state.story_draft)
            with st.spinner("Speech Evaluator Agent is listening to recording and comparing against story text..."):
                res, ev_logs = run_speech_evaluation_agent(
                    AUDIO_PATH, 
                    st.session_state.active_sound, 
                    story_text
                )
                st.session_state.eval_logs = ev_logs
                
                if res is True:
                    # PASS: Update Mastery
                    st.session_state.eval_result = True
                    st.session_state.eval_finished = True
                    sys.path.append(os.path.abspath("."))
                    from main import update_vault_mastery
                    update_vault_mastery(VAULT_PATH, st.session_state.active_sound)
                elif res is False:
                    # FAIL
                    st.session_state.eval_result = False
                    st.session_state.eval_finished = True
                else:
                    # None: Fallback to simulation controls in Streamlit
                    st.session_state.show_simulation_buttons = True
                    st.session_state.eval_result = None
                    st.session_state.eval_finished = False

    # Handle fallback simulation buttons in Streamlit UI
    if st.session_state.show_simulation_buttons and not st.session_state.eval_finished:
        st.markdown("#### 🤖 Simulated Speech Evaluator")
        st.write(f"Does the audio correctly pronounce the target sound blend **'{st.session_state.active_sound}'**?")
        
        sim_col1, sim_col2 = st.columns(2)
        
        if sim_col1.button("✅ Yes (PASS / Mastered)", key="sim_pass", use_container_width=True):
            st.session_state.eval_finished = True
            st.session_state.eval_result = True
            st.session_state.show_simulation_buttons = False
            
            # Update mastery in vault
            sys.path.append(os.path.abspath("."))
            from main import update_vault_mastery
            update_vault_mastery(VAULT_PATH, st.session_state.active_sound)
            
            # Update logs
            if st.session_state.eval_logs is None:
                st.session_state.eval_logs = []
            st.session_state.eval_logs.append("[Simulated Pass] Parent verified pronunciation.")
            st.rerun()
            
        if sim_col2.button("❌ No (FAIL / Practice)", key="sim_fail", use_container_width=True):
            st.session_state.eval_finished = True
            st.session_state.eval_result = False
            st.session_state.show_simulation_buttons = False
            
            # Update logs
            if st.session_state.eval_logs is None:
                st.session_state.eval_logs = []
            st.session_state.eval_logs.append("[Simulated Fail] Parent indicated struggles.")
            st.rerun()

    # Display Logs and Results
    if st.session_state.eval_logs:
        st.markdown("#### Agent Feedback Transcript Logs")
        st.code("\n".join(st.session_state.eval_logs), language="text")

    if st.session_state.eval_finished:
        if st.session_state.eval_result is True:
            st.balloons()
            st.success(f"🎉 **Evaluation Success!** Child successfully mastered the sound **'{st.session_state.active_sound}'**! The vault has been updated.")
        elif st.session_state.eval_result is False:
            st.warning(f"📖 **Evaluation Complete:** Child struggled with pronunciation of **'{st.session_state.active_sound}'**. Keep practicing!")
            
        # Reset Session Button
        if st.button("🔄 Start New Story Session", type="primary", use_container_width=True):
            st.session_state.story_draft = None
            st.session_state.story_approved = False
            st.session_state.approved_story_path = None
            st.session_state.eval_logs = None
            st.session_state.eval_result = None
            st.session_state.eval_finished = False
            st.session_state.show_simulation_buttons = False
            st.rerun()
