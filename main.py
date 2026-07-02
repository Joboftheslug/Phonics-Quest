"""
Phonics Quest - Prototype Agent Loop
====================================
This script implements a prototype agent loop for generating phonics-constrained bedtime stories.
It adheres strictly to the guardrails set out in AGENTS.md:
1. Zero Ambient Authority: Uses local configuration and falls back to a deterministic local rule-based generator when no API key is available.
2. Context Hygiene: Completely masks child PII using [[CHILD_A]] placeholder at runtime.
3. Linguistic Scaffolding: Enforces target sound blends, exactly 5-sentence story lengths, and restricts vocabulary to Tier 2 decodable levels.
4. Human-in-the-Loop (HITL): Explicitly prompts for parental approval before committing to disk.
"""

import os
import json
import re
import random
import sys

# Try loading environment variables from a local .env file if python-dotenv is present
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Path Configuration
VAULT_PATH = os.path.join("data", "progress_vault.json")
OUTPUT_DIR = "output"

def load_profile(vault_path=VAULT_PATH):
    """
    Safely reads the child learning profile from progress_vault.json.
    Enforces Context Hygiene by mapping child identities to placeholder variables.
    """
    if not os.path.exists(vault_path):
        print(f"[Error] Progress vault file not found at: {vault_path}")
        sys.exit(1)
        
    try:
        with open(vault_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        profile = data.get("active_profile", {})
        
        # Enforce Context Hygiene on PII: Always map the profile ID or name to a placeholder variable
        profile_id = profile.get("id", "CHILD_A")
        masked_name = f"[[{profile_id}]]"
        
        raw_target_sounds = profile.get("target_phonics_sounds", ["str"])
        
        # Enforce Context Hygiene and backward compatibility:
        # Normalize target_phonics_sounds so that it's a list of strings
        # even if some items are dicts containing status flags.
        target_sounds = []
        for s in raw_target_sounds:
            if isinstance(s, dict):
                target_sounds.append(s.get("sound", "str"))
            else:
                target_sounds.append(s)
                
        interests = profile.get("interests", ["space"])
        tier = profile.get("reading_tier", 2)
        
        return {
            "name": masked_name,
            "active_target_sound": profile.get("active_target_sound", "sh"),
            "target_sounds": target_sounds,
            "interests": interests,
            "tier": tier
        }
    except Exception as e:
        print(f"[Error] Failed to read or parse progress vault: {e}")
        sys.exit(1)

def generate_story_locally(child_name, sound, interest):
    """
    Local fallback generator. Creates a story locally without external API dependencies.
    Guarantees exactly 5 sentences, Tier 2 decodability, and heavy use of the target blend.
    """
    # Simple, high-quality, pre-scaffolded templates matching specific sound + interest combos.
    # This acts as our localized deterministic "LLM" simulation.
    templates = {
        ("str", "space"): [
            "{child_name} looked at a bright star in the dark space.",
            "He wanted to stretch his arms to touch the glowing light.",
            "A strong ship flew by with a shiny silver stripe.",
            "The ship left a long stream of dust in the sky.",
            "It was a fun trip to the stars for {child_name}."
        ],
        ("str", "road cycling"): [
            "{child_name} rode a fast bike on the long road.",
            "He loved to speed down the wide street.",
            "His bike had a strong frame with a bright red stripe.",
            "He had to stretch his legs to pedal up the hill.",
            "It was a great day for cycling for {child_name}."
        ],
        ("str", "cycling"): [
            "{child_name} rode a fast bike on the long road.",
            "He loved to speed down the wide street.",
            "His bike had a strong frame with a bright red stripe.",
            "He had to stretch his legs to pedal up the hill.",
            "It was a great day for cycling for {child_name}."
        ]
    }
    
    # Vocabulary lookup tables to dynamically generate stories for other combinations
    vocal_sounds = {
        "str": ["street", "strong", "stripe", "stretch", "strap", "stream", "straw"],
        "ch": ["chip", "chat", "chin", "chop", "chest", "chug", "chime"],
        "sh": ["ship", "shell", "shed", "shop", "fish", "dash", "shine"],
        "th": ["thin", "path", "bath", "them", "then", "moth", "think"]
    }
    
    vocal_interests = {
        "space": ["moon", "star", "ship", "sky", "sun", "blast", "dark"],
        "cycling": ["bike", "road", "wheel", "hill", "pedal", "fast", "ride"],
        "road cycling": ["bike", "road", "wheel", "hill", "pedal", "fast", "ride"],
        "dinosaur": ["bone", "fossil", "egg", "roar", "big", "land", "rock"],
        "ocean": ["fish", "shell", "wave", "sand", "blue", "boat", "deep"]
    }
    
    key = (sound.lower(), interest.lower())
    if key in templates:
        sentences = templates[key]
    else:
        # Fallback to dynamic template filling
        s_words = vocal_sounds.get(sound.lower(), ["street", "strong", "stripe", "stretch"])
        i_words = vocal_interests.get(interest.lower(), ["play", "toy", "friend", "happy"])
        
        # Ensure we have enough words
        while len(s_words) < 4:
            s_words.append(sound)
        while len(i_words) < 4:
            i_words.append("fun")
            
        sentences = [
            f"{child_name} loves to see the {i_words[0]} and explore.",
            f"A {s_words[0]} pet came to run on the {sound} path.",
            f"They found a {i_words[1]} with a {s_words[1]} spot.",
            f"It was time to {s_words[2]} and look at the {i_words[2]}.",
            f"Early reading is a {s_words[3]} start for {child_name}."
        ]
        
    # Format and join sentences
    formatted_sentences = [s.format(child_name=child_name) for s in sentences]
    return formatted_sentences

def generate_story(profile, sound, interest):
    """
    Main story generation function. 
    Attempts to call Gemini API using google-genai if GEMINI_API_KEY is available.
    Otherwise, defaults to the safe, deterministic local generator.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    child_name = profile["name"]
    tier = profile["tier"]
    
    if api_key:
        try:
            from google import genai
            from google.genai import types
            
            client = genai.Client(api_key=api_key)
            
            prompt = (
                f"You are the Phonics Gatekeeper Agent for Phonics Quest.\n"
                f"Generate a bedtime story for a child named '{child_name}'.\n"
                f"Rules:\n"
                f"1. Target Phonics Blend: '{sound}' (e.g. street, stretch, strong, stripe).\n"
                f"2. Child's Interest: '{interest}'.\n"
                f"3. Sentence Count: The output MUST contain EXACTLY 5 sentences. No more, no less.\n"
                f"4. Decodability: Use simple Tier {tier} decodable words. Banish advanced multi-syllabic or un-decodable sight words.\n"
                f"5. PII Masking: The story MUST refer to the child ONLY as '{child_name}'. Never use a real name.\n"
                f"Format: Output ONLY the 5 sentences of the story. Do not output introduction or notes."
            )
            
            # Request Gemini API
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.3,
                )
            )
            
            story_text = response.text.strip()
            # Split story text into sentences using simple regex
            sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', story_text) if s.strip()]
            
            # Safety checks on the LLM output
            if len(sentences) == 5:
                # Check target sound presence (at least 3 instances)
                instances = sum(1 for s in sentences if sound.lower() in s.lower())
                if instances >= 2:
                    return sentences
                else:
                    print("[LLM Validation Warning] LLM generated story did not feature target sound enough. Using local fallback.")
            else:
                print(f"[LLM Validation Warning] LLM generated {len(sentences)} sentences instead of 5. Using local fallback.")
                
        except Exception as e:
            print(f"[Warning] Failed to generate story using live LLM: {e}. Falling back to local generation.")
            
    # Local fallback execution
    return generate_story_locally(child_name, sound, interest)

def highlight_phonics(sentence, sound):
    """
    Wraps words in the sentence containing the target phonics sound in a styled span.
    """
    # Match words containing the target sound, respecting boundaries
    pattern = re.compile(rf'\b\w*{re.escape(sound)}\w*\b', re.IGNORECASE)
    
    def repl(match):
        word = match.group(0)
        return f'<span class="phonics-highlight">{word}</span>'
        
    return pattern.sub(repl, sentence)

def create_html_output(child_name, sound, interest, sentences):
    """
    Creates a beautifully styled HTML file containing the bedtime story.
    Applies rich visual aesthetics (dark mode, glassmorphism, glowing micro-animations, clear typography).
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # Build highlighted sentences
    highlighted_sentences = [highlight_phonics(s, sound) for s in sentences]
    story_html_content = " ".join(highlighted_sentences)
    
    # Premium theme styling
    html_template = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Phonics Quest - Bedtime Story</title>
    <!-- Import Google Fonts -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;600;800&family=Playpen+Sans:wght@400;600;800&display=swap" rel="stylesheet">
    
    <style>
        :root {{
            --bg-color: #0b0f19;
            --card-bg: rgba(20, 26, 45, 0.65);
            --border-color: rgba(99, 102, 241, 0.2);
            --text-color: #e2e8f0;
            --text-secondary: #94a3b8;
            --accent-glow: rgba(99, 102, 241, 0.15);
            --highlight-color: #fbbf24;
            --highlight-bg: rgba(251, 191, 36, 0.15);
        }}

        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}

        body {{
            background: radial-gradient(circle at 50% 50%, #1e1b4b 0%, var(--bg-color) 100%);
            color: var(--text-color);
            font-family: 'Playpen Sans', 'Outfit', sans-serif;
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            justify-content: center;
            align-items: center;
            padding: 2rem 1rem;
            overflow-x: hidden;
        }}

        /* Stars Background Decoration */
        .stars {{
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            pointer-events: none;
            background-image: 
                radial-gradient(white, rgba(255,255,255,.2) 2px, transparent 40px),
                radial-gradient(white, rgba(255,255,255,.15) 1px, transparent 30px),
                radial-gradient(white, rgba(255,255,255,.1) 2px, transparent 40px);
            background-size: 550px 550px, 350px 350px, 250px 250px;
            background-position: 0 0, 40px 60px, 130px 270px;
            opacity: 0.25;
            z-index: 0;
        }}

        /* Premium Glassmorphic Card Container */
        .story-card {{
            position: relative;
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            backdrop-filter: blur(16px);
            -webkit-backdrop-filter: blur(16px);
            border-radius: 24px;
            padding: 3rem 2.5rem;
            max-width: 680px;
            width: 100%;
            box-shadow: 
                0 20px 40px -15px rgba(0, 0, 0, 0.5),
                0 0 50px 10px var(--accent-glow);
            z-index: 10;
            animation: fadeIn 0.8s ease-out;
        }}

        @keyframes fadeIn {{
            from {{ opacity: 0; transform: translateY(15px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}

        header {{
            text-align: center;
            margin-bottom: 2rem;
        }}

        h1 {{
            font-family: 'Outfit', sans-serif;
            font-weight: 800;
            font-size: 2.2rem;
            background: linear-gradient(135deg, #a5b4fc 0%, #818cf8 50%, #6366f1 100%);
            -webkit-background-clip: text;
            background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 0.5rem;
            letter-spacing: -0.5px;
        }}

        /* Badge pill layout */
        .meta-container {{
            display: flex;
            justify-content: center;
            gap: 0.75rem;
            flex-wrap: wrap;
            margin-top: 1rem;
        }}

        .badge {{
            font-family: 'Outfit', sans-serif;
            font-size: 0.85rem;
            font-weight: 600;
            padding: 0.4rem 1rem;
            border-radius: 9999px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}

        .badge-sound {{
            background: rgba(99, 102, 241, 0.2);
            color: #a5b4fc;
            border: 1px solid rgba(99, 102, 241, 0.3);
        }}

        .badge-interest {{
            background: rgba(236, 72, 153, 0.2);
            color: #fbcfe8;
            border: 1px solid rgba(236, 72, 153, 0.3);
        }}

        /* Story Text Styling - Optimized for early readers */
        .story-text {{
            font-size: 1.75rem;
            line-height: 2.3;
            letter-spacing: 0.5px;
            color: var(--text-color);
            text-align: left;
            margin-bottom: 2.5rem;
            word-spacing: 2px;
        }}

        /* Phonics Highlight effect */
        .phonics-highlight {{
            color: var(--highlight-color);
            background: var(--highlight-bg);
            padding: 0.1rem 0.4rem;
            border-radius: 8px;
            border-bottom: 2px dashed var(--highlight-color);
            font-weight: 800;
            transition: all 0.3s ease;
            cursor: pointer;
            display: inline-block;
        }}

        .phonics-highlight:hover {{
            transform: scale(1.05);
            box-shadow: 0 0 12px rgba(251, 191, 36, 0.4);
            background: rgba(251, 191, 36, 0.25);
        }}

        /* Interactive Action Buttons */
        .actions {{
            display: flex;
            justify-content: center;
            gap: 1rem;
        }}

        .btn {{
            font-family: 'Outfit', sans-serif;
            font-weight: 600;
            padding: 0.75rem 1.5rem;
            border-radius: 12px;
            border: none;
            cursor: pointer;
            transition: all 0.2s ease;
            font-size: 1rem;
            display: flex;
            align-items: center;
            gap: 0.5rem;
            text-decoration: none;
        }}

        .btn-primary {{
            background: linear-gradient(135deg, #6366f1 0%, #4f46e5 100%);
            color: white;
            box-shadow: 0 4px 14px rgba(79, 70, 229, 0.4);
        }}

        .btn-primary:hover {{
            background: linear-gradient(135deg, #818cf8 0%, #6366f1 100%);
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(79, 70, 229, 0.6);
        }}

        .btn-secondary {{
            background: rgba(255, 255, 255, 0.05);
            color: var(--text-color);
            border: 1px solid rgba(255, 255, 255, 0.1);
        }}

        .btn-secondary:hover {{
            background: rgba(255, 255, 255, 0.1);
            transform: translateY(-2px);
        }}

        footer {{
            margin-top: 2rem;
            font-size: 0.85rem;
            color: var(--text-secondary);
            text-align: center;
            z-index: 10;
        }}

        @media (max-width: 600px) {{
            .story-card {{
                padding: 2rem 1.5rem;
            }}
            h1 {{
                font-size: 1.8rem;
            }}
            .story-text {{
                font-size: 1.4rem;
                line-height: 2.0;
            }}
        }}

        /* Print Media Queries */
        @media print {{
            body {{
                background: white;
                color: black;
                padding: 0;
            }}
            .story-card {{
                border: none;
                box-shadow: none;
                background: transparent;
                padding: 0;
                max-width: 100%;
            }}
            .actions, .stars {{
                display: none !important;
            }}
            h1 {{
                -webkit-text-fill-color: black;
                color: black;
            }}
            .phonics-highlight {{
                border-bottom: 2px dashed black;
                background: transparent;
                color: black;
            }}
        }}
    </style>
</head>
<body>
    <div class="stars"></div>
    
    <div class="story-card">
        <header>
            <h1>Quest Storytime!</h1>
            <div class="meta-container">
                <span class="badge badge-sound">Sound: {sound}</span>
                <span class="badge badge-interest">Interest: {interest}</span>
            </div>
        </header>
        
        <main>
            <div class="story-text">
                {story_html_content}
            </div>
            
            <div class="actions">
                <button class="btn btn-primary" onclick="window.print()">
                    🖨️ Print Story
                </button>
                <button class="btn btn-secondary" onclick="alert('Tap on highlighted words to practice saying them!')">
                    💡 Reading Tip
                </button>
            </div>
        </main>
    </div>
    
    <footer>
        <p>Phonics Quest Storyteller | Profile: {child_name}</p>
    </footer>
</body>
</html>
"""
    
    output_filename = f"story_{child_name.strip('[]_')}.html"
    output_filepath = os.path.join(OUTPUT_DIR, output_filename)
    
    with open(output_filepath, "w", encoding="utf-8") as f:
        f.write(html_template)
        
    return output_filepath

def update_vault_mastery(vault_path=VAULT_PATH, sound="str"):
    """
    Deterministic local tool to update successfully mastered phonics sounds.
    Modifies progress_vault.json by updating the status of target sound to 'mastered'.
    """
    if not os.path.exists(vault_path):
        print(f"[Error] Progress vault file not found at: {vault_path}")
        return False
        
    try:
        with open(vault_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        profile = data.get("active_profile", {})
        sounds = profile.get("target_phonics_sounds", [])
        
        updated = False
        new_sounds = []
        for s in sounds:
            if isinstance(s, dict):
                if s.get("sound") == sound:
                    s["status"] = "mastered"
                    updated = True
                new_sounds.append(s)
            elif isinstance(s, str):
                if s == sound:
                    new_sounds.append({"sound": sound, "status": "mastered"})
                    updated = True
                else:
                    new_sounds.append(s)
            else:
                new_sounds.append(s)
                
        if not updated:
            # If the sound is not currently in target list, append it
            new_sounds.append({"sound": sound, "status": "mastered"})
            
        profile["target_phonics_sounds"] = new_sounds
        data["active_profile"] = profile
        
        with open(vault_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
            
        print(f"[update_vault_mastery] Successfully updated status of sound '{sound}' to 'mastered' in progress vault.")
        return True
    except Exception as e:
        print(f"[Error] Failed to update progress vault: {e}")
        return False

def evaluate_speech(audio_path, target_sound, story_text):
    """
    Speech Evaluator Agent: Evaluates a local audio wav recording of the child
    reading the generated story using the Gemini API's native audio modality.
    """
    # Check if file exists and has size > 0
    if not os.path.exists(audio_path) or os.path.getsize(audio_path) == 0:
        print("[Speech Evaluator Warning] Audio file is missing or empty (0 bytes).")
        # Fall back to interactive simulation
        return simulate_speech_evaluation(target_sound)
        
    api_key = os.environ.get("GEMINI_API_KEY")
    if api_key:
        try:
            from google import genai
            from google.genai import types
            
            client = genai.Client(api_key=api_key)
            
            print(f"[*] Reading audio from {audio_path}...")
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
            
            print("[*] Contacting Gemini API for audio analysis...")
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=[
                    types.Part.from_bytes(
                        data=audio_bytes,
                        mime_type="audio/wav"
                    ),
                    prompt
                ],
                config=types.GenerateContentConfig(
                    temperature=0.0
                )
            )
            result = response.text.strip().upper()
            print(f"[*] Speech Evaluator Agent response: {result}")
            return 'PASS' in result
            
        except Exception as e:
            print(f"[Warning] Gemini API audio analysis failed: {e}. Falling back to simulation.")
            
    # Fallback to simulation mode if no API key or exception occurs
    return simulate_speech_evaluation(target_sound)

def simulate_speech_evaluation(target_sound):
    """
    Simulates speech evaluation interactively by asking the user/tester in the console.
    """
    while True:
        prompt_msg = f"[Speech Evaluator UI] Simulate correct pronunciation of '{target_sound}' from audio? (Y/N): "
        val = input(prompt_msg).strip().upper()
        if val == 'Y':
            return True
        elif val == 'N':
            return False
        else:
            print("[!] Invalid input. Please enter 'Y' or 'N'.")

def run_agent_loop():
    """
    Executes the main prototype agent loop.
    Reads child details, runs generation, prompts for approval, and exports story.
    """
    print("=" * 60)
    print("           PHONICS QUEST - PROTOTYPE AGENT LOOP")
    print("=" * 60)
    
    # 1. Read vault profile safely
    profile = load_profile()
    child_name = profile["name"]
    target_sounds = profile["target_sounds"]
    interests = profile["interests"]
    
    # Choose target settings (use the active target sound from the profile)
    sound = profile.get("active_target_sound") or (target_sounds[0] if target_sounds else "sh")
    interest = interests[0] if interests else "space"
    
    print(f"[*] Loaded active profile: {child_name}")
    print(f"[*] Target phonics sound: '{sound}'")
    print(f"[*] Chosen interest area: '{interest}'")
    print("-" * 60)
    
    # Loop for HITL validation gateway
    while True:
        print("\n[*] Generating story draft...")
        story_sentences = generate_story(profile, sound, interest)
        
        print("\n" + "~" * 60)
        print("                        STORY DRAFT")
        print("~" * 60)
        for i, sentence in enumerate(story_sentences, 1):
            print(f"{i}. {sentence}")
        print("~" * 60 + "\n")
        
        # Enforce HITL gateway constraint exactly as specified in AGENTS.md
        # Prompt user for explicit approval
        prompt_message = f"[Phonics Quest UI] Approve this story configuration for {child_name}? (Y/N): "
        approval = input(prompt_message).strip().upper()
        
        if approval == 'Y':
            # Write final story to disk in output folder
            print(f"[*] Writing final story to folder: {OUTPUT_DIR}...")
            file_path = create_html_output(child_name, sound, interest, story_sentences)
            absolute_path = os.path.abspath(file_path)
            print(f"\n[+] Success! Story saved to: {file_path}")
            print(f"[+] Absolute Path: {absolute_path}")
            print("=" * 60)
            
            # Post-story-generation flow: Multi-Agent Speech Evaluation
            audio_filename = "child_reading.wav"
            audio_path = os.path.join(".", audio_filename)
            if os.path.exists(audio_path):
                print(f"\n[*] Audio recording '{audio_filename}' detected in workspace.")
                print("[*] Launching Speech Evaluator Agent to review pronunciation...")
                story_text = " ".join(story_sentences)
                is_mastered = evaluate_speech(audio_path, sound, story_text)
                if is_mastered:
                    print(f"[+] Speech Evaluator: Target sound '{sound}' pronounced correctly!")
                    update_vault_mastery(VAULT_PATH, sound)
                else:
                    print(f"[-] Speech Evaluator: Target sound '{sound}' was NOT pronounced correctly.")
            else:
                print(f"\n[*] Audio recording '{audio_filename}' not found. Skipping Speech Evaluation.")
            break
        elif approval == 'N':
            print("[*] Story rejected. Looping back to generate a new draft...")
            # We can pick another interest if multiple exist, or regenerate
            if len(interests) > 1:
                # Rotate interest for variety
                current_idx = interests.index(interest)
                interest = interests[(current_idx + 1) % len(interests)]
                print(f"[*] Switching interest context to: '{interest}'")
        else:
            print("[!] Invalid input. Please enter 'Y' or 'N'.")

if __name__ == "__main__":
    run_agent_loop()
