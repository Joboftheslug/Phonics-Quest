## Project: Phonics Quest
## Version: 0.1
## Last updated: 2026-06-23

### Purpose
An early-literacy concierge agent that generates hyper-personalized, phonetically constrained bedtime stories for children aged 3–5 to make reading development engaging, safe, and frustration-free.

### Users
Parents who want targeted reading practice materials for their children without manually creating text or risking un-decodable vocabulary slip-ins.

### Technical Design
- **Stack:** Python 3.11+, Agent Development Kit (ADK), `agents-cli`
- **Data Model:** A local JSON schema (`progress_vault.json`) tracking child profiles:
  ```json
  {
    "child_name_placeholder": "[[CHILD_A]]",
    "current_reading_tier": 2,
    "target_phonics_sounds": ["str", "ch"],
    "interests": ["space", "cycling"]
  }

### Folder Structure

/specs/ (Specs & BDD Scenarios)

/.agent/skills/ (Modular agent behavioral runbooks)

/data/ (Local secure data directories)

AGENTS.md (Global project instructions)

### Constraints

Must Not: Introduce multi-syllabic vocabulary words outside the active phonics tier.

Must Not: Write the final story to disk without explicit parental confirmation.

Must: Mask all personal identifiable information (PII) using local environment variables or placeholders at runtime.

### Behavioral Scenarios

Scenario: Successful Story Generation with Constraints
  Given the local vault profile targets the sound "str" and the interest "space"
  When the parent triggers the story generation skill
  Then the agent must generate a story consisting of exactly 5 sentences
  And the text must prominently feature words with the "str" sound (e.g., star, stretch, stream)
  And the agent must pause and request a Human-in-the-Loop [Y/N] confirmation before saving the file
  
  ### Multi-Agent Evolution (v0.2 Update)
- **Agents:**
  - `Author Agent`: Ingests profile data to generate the 5-sentence phonics story.
  - `Speech Evaluator Agent`: Evaluates a local audio `.wav` recording of the child reading using Gemini's native audio modality.
- **Tools / MCP Contracts:**
  - `update_vault_mastery`: A local tool to update successfully mastered phonics sounds in `data/progress_vault.json`.

### New Audio BDD Scenario

Scenario: Child Successfully Masters Phonics Sound via Audio Review
  Given the child has read the generated "str" story
  And a local recording "child_reading.wav" exists in the repository
  When the Speech Evaluator Agent analyzes the audio file against the source story text
  Then it must verify if the "str" sound was pronounced correctly
  And if correct, it must automatically invoke the local MCP tool to update "str" status to "mastered" in the vault

  ### Parent Dashboard UI Specification (v0.3 Update)
- **Framework:** Streamlit
- **Layout Requirements:**
  - **Sidebar:** Dynamic fields to read and write to `data/progress_vault.json` (Target Phonics Sounds, Current Reading Tier, Child Interests).
  - **Main Panel:** - A prominent "Generate Bedtime Story" button.
    - An interactive display area that renders the final 5-sentence story in clean HTML.
    - An "Audio Evaluation" section showing the performance logs of the Speech Evaluator Agent.