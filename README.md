# 🌌 Phonics Quest (Concierge Agents Track)

Phonics Quest is a hyper-personalized, early-literacy concierge system that crafts bedtime stories and evaluates reading pronunciation for children aged 3–5. It is designed to make reading practice engaging, decodable, and frustration-free by matching stories to a child's exact learning progress, reading tier, active interests, and evaluating audio recordings using Gemini's native audio modality.

---

## 🤖 Multi-Agent Architecture

Phonics Quest is built as a Multi-Agent system consisting of two specialized agents cooperating with a local structured database and parent verification loop:

```mermaid
graph TD
    Parent([Parent / User]) -->|1. Runs main.py| CLI[CLI Agent Loop]
    CLI -->|2. Loads profile| Vault[(progress_vault.json)]
    Vault -->|3. Masked Profile [[CHILD_A]]| CLI
    CLI -->|4. Request Story| Author[Author Agent]
    Author -->|5. 5-Sentence Story Draft| CLI
    CLI -->|6. Approve? Y/N| Parent
    Parent -->|7. Y| Exporter[HTML Exporter]
    Exporter -->|8. Saves Story| Output[/output/story_CHILD_A.html]
    CLI -->|9. Check for child_reading.wav| AudioCheck{child_reading.wav exists?}
    AudioCheck -->|Yes| Evaluator[Speech Evaluator Agent]
    AudioCheck -->|No| End[Loop Ends]
    Evaluator -->|10. Evaluate audio vs story| Gemini[Gemini API / Simulation]
    Gemini -->|11. PASS / FAIL| Evaluator
    Evaluator -->|12. If PASS, update status| Tool[update_vault_mastery Local Tool]
    Tool -->|13. Commits flag status: mastered| Vault
```

### Core Components
*   **Author Agent:** Ingests child details (masked PII name, interest, and target phonics sounds) to generate a personalized bedtime story draft matching the constraints. Calls the Gemini API (`gemini-2.5-flash`) or uses a fallback local template system.
*   **Speech Evaluator Agent:** Initiated when `child_reading.wav` is detected in the workspace. Analyzes the child's recorded speech against the generated story text to determine pronunciation correctness of the targeted phonics sound. Runs using Gemini's audio modality or falls back to console-based testing/simulation.
*   **Local Tool (`update_vault_mastery`):** A local MCP-compliant database modifier. When the Speech Evaluator Agent confirms pronunciation mastery, this tool executes automatically to flag the specific sound entry as `"status": "mastered"` inside the database vault.
*   **Human-in-the-Loop (HITL) Gate:** Ensures no generated story file is saved to disk without explicit parental approval. It prompts the user:
    `[Phonics Quest UI] Approve this story configuration for [[CHILD_A]]? (Y/N): `

---

## 🗄️ Local Data Architecture (`progress_vault.json`)

To enforce **Zero Ambient Authority**, child profiles and progress metrics are stored locally inside [data/progress_vault.json](file:///c:/Users/jamie/Desktop/agy2-projects/Phonics-Quest/data/progress_vault.json).

```json
{
    "active_profile": {
        "id": "CHILD_A",
        "reading_tier": 2,
        "target_phonics_sounds": [
            {
                "sound": "str",
                "status": "mastered"
            }
        ],
        "interests": [
            "space",
            "cycling"
        ]
    }
}
```

### Context Hygiene (PII Masking)
Real child names are masked at runtime into placeholders (e.g., `[[CHILD_A]]`). Raw names are never stored to disk, printed to console outputs, or leaked in external API calls.

---

## 📋 BDD Behavioral Scenarios

### Scenario 1: Successful Story Generation with Constraints
*   **Given** the local vault profile targets the sound "str" and the interest "space"
*   **When** the parent triggers the story generation skill (Author Agent)
*   **Then** the agent must generate a story consisting of exactly 5 sentences
*   **And** the text must prominently feature words with the "str" sound (e.g., star, stretch, stream)
*   **And** the agent must pause and request a Human-in-the-Loop `[Y/N]` confirmation before saving the file

### Scenario 2: Child Successfully Masters Phonics Sound via Audio Review
*   **Given** the child has read the generated "str" story
*   **And** a local recording "child_reading.wav" exists in the repository
*   **When** the Speech Evaluator Agent analyzes the audio file against the source story text
*   **Then** it must verify if the "str" sound was pronounced correctly
*   **And** if correct, it must automatically invoke the local MCP tool to update "str" status to "mastered" in the vault

---

## 🖥️ Streamlit Parent Dashboard UI Layer

Phonics Quest features a modern, interactive web-based dashboard built with Streamlit. This interface allows parents to visually configure their child's profile, trigger story generation, perform evaluations, and view logs.

### 1. How to Launch the UI
To start the dashboard local server, execute:
```powershell
python -m streamlit run app.py
```
After launching, navigate to the local web interface link displayed in the console (usually `http://localhost:8501`).

### 2. Sidebar Controls & Database Sync
The sidebar provides direct, interactive management of [data/progress_vault.json](file:///c:/Users/jamie/Desktop/agy2-projects/Phonics-Quest/data/progress_vault.json):
* **Reading Tier Slider:** Dynamically updates the reading level complexity (Tier 1–3) for the child profile.
* **Target Phonics Sounds Selection:** Groups available phonics blends by level. Collapsible drawers display active targets with status badges:
  * `⭐` indicating the blend is successfully mastered.
  * `📖` indicating the blend needs practice.
  * Custom target blends can also be added.
* **Child Interests Text Box:** Edits the comma-separated interest list mapped for story contexts.
* **Save Profile Action:** Clicking **Save Profile** commits all configurations directly to the local JSON progress vault on disk.

### 3. Visual Human-in-the-Loop (HITL) Gate
When the **Generate Bedtime Story** button in the main panel is clicked, the Author Agent generates a story draft matching the targeted parameters.
To enforce our strict HITL rules, the story draft is held in memory and shown in a **Human-in-the-Loop Review Gateway** box:
* The parent must visually review the 5-sentence story draft.
* **Approve & Save Story:** Saves the story to the `output/` directory as a beautifully rendered glassmorphism HTML page and activates the Speech Evaluator Agent controls.
* **Reject & Discard:** Clears the story draft, letting the parent regenerate or alter settings.
* **Direct Audio Practice:** Once a story is approved, parents can capture a child reading the story directly within the web app using the microphone recording widget (`st.audio_input`). The captured recording is automatically saved as `./child_reading.wav` and is ready for the Speech Evaluator Agent.

---

## ⚙️ Setup & Execution

### 1. Installation
Install the necessary requirements for running the agent loop, the dashboard UI, and the regression testing framework:
```powershell
pip install pytest google-genai python-dotenv streamlit
```

### 2. Environment Variables Configuration
To run live API evaluation loops using the Gemini models, configure the API key in your Windows PowerShell:
```powershell
$env:GEMINI_API_KEY="your_actual_gemini_api_key_here"
```
*Note: If no API key is specified, the system automatically runs in fallback simulation mode for both story generation and speech evaluation.*

### 3. Run the Streamlit Parent Dashboard
Launch the interactive web UI:
```powershell
python -m streamlit run app.py
```

### 4. Run the Agent CLI Loop
Execute the main command-line application loop:
```powershell
python main.py
```

### 5. Run the Regression Testing Framework
Execute the automated test suite containing 8 verification checks:
```powershell
python -m pytest test_agent.py -v
```
