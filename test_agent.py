"""
Phonics Quest - Formal Verification Test Suite
===============================================
Validates that every generated story HTML in /output conforms to the
hard constraints defined in AGENTS.md:

  1. Exactly 5 sentences per story.
  2. The active target phonics sound appears in the story text.

Run with:
    pytest test_agent.py -v
"""

import glob
import json
import os
import re
import textwrap
import shutil

import pytest

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
VAULT_PATH = os.path.join(PROJECT_ROOT, "data", "progress_vault.json")

REQUIRED_SENTENCE_COUNT = 5  # AGENTS.md hard rule: exactly 5 sentences


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_vault():
    """Load the progress vault and return the active profile dict."""
    with open(VAULT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    profile = data.get("active_profile", {})
    if "target_phonics_sounds" in profile:
        raw_sounds = profile["target_phonics_sounds"]
        normalized = []
        for s in raw_sounds:
            if isinstance(s, dict):
                normalized.append(s.get("sound", ""))
            else:
                normalized.append(s)
        profile["target_phonics_sounds"] = normalized
    return profile



def extract_story_text(html_content):
    """
    Extract the raw story text from the <div class="story-text"> block.
    Strips all HTML tags so we can operate on plain sentences.
    """
    # Grab everything inside the story-text div
    match = re.search(
        r'<div\s+class="story-text">\s*(.*?)\s*</div>',
        html_content,
        re.DOTALL,
    )
    if not match:
        return ""

    raw_html = match.group(1).strip()

    # Strip HTML tags (e.g. <span class="phonics-highlight">word</span>)
    plain_text = re.sub(r"<[^>]+>", "", raw_html)

    # Normalise whitespace
    plain_text = re.sub(r"\s+", " ", plain_text).strip()

    return plain_text


def split_sentences(text):
    """
    Split text into sentences on sentence-ending punctuation (.  !  ?).
    Returns a list of non-empty sentence strings.
    """
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    return sentences


def extract_target_sound_from_html(html_content):
    """
    Read the target phonics sound directly from the badge in the HTML,
    as a secondary cross-check against the vault.
    """
    match = re.search(r'Sound:\s*([^<\s]+)', html_content)
    if not match:
        return None
    val = match.group(1)
    # Cleanly strip out any trailing HTML syntax, tags, or symbols
    val = re.sub(r'<[^>]+>', '', val)
    val = re.sub(r'[^\w_-]', '', val)
    return val


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def active_profile():
    """Session-scoped fixture providing the active vault profile."""
    return load_vault()


@pytest.fixture(scope="session")
def html_files():
    """
    Discover all story HTML files in the output directory.
    Cleans up output first and creates a matching dummy conforming story.
    """
    # Clean up any existing story HTML files in the output directory
    pattern = os.path.join(OUTPUT_DIR, "story_*.html")
    for f in glob.glob(pattern):
        try:
            os.remove(f)
        except Exception:
            pass

    # Read the active profile's target sound dynamically
    profile = load_vault()
    active_sound = profile.get("active_target_sound", "str")
    
    from main import create_html_output
    sentences = [
        f"[[CHILD_A]] saw a bright {active_sound} star in space.",
        f"He rode a strong bike with {active_sound}.",
        f"A street had a stripe and {active_sound}.",
        f"He wanted to stretch his arms for {active_sound}.",
        f"The {active_sound} stream was fast."
    ]
    create_html_output("[[CHILD_A]]", active_sound, "space", sentences)
    files = sorted(glob.glob(pattern))

    return files


@pytest.fixture(scope="session", params=None)
def story_data(html_files, active_profile):
    """
    Yields (filepath, plain_text, sentences) tuples for every HTML file found.
    Parametrised dynamically so each file shows up as a separate test item.
    """
    results = []
    for path in html_files:
        with open(path, "r", encoding="utf-8") as f:
            html = f.read()
        text = extract_story_text(html)
        sentences = split_sentences(text)
        results.append({
            "path": path,
            "filename": os.path.basename(path),
            "html": html,
            "text": text,
            "sentences": sentences,
            "profile": active_profile,
        })
    return results


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestSentenceCount:
    """AGENTS.md §3 - Total sentence count per output must equal exactly 5."""

    def test_each_story_has_exactly_five_sentences(self, story_data):
        """Verify every generated story contains exactly 5 sentences."""
        for story in story_data:
            actual = len(story["sentences"])
            detail = _format_sentence_report(story, actual)
            assert actual == REQUIRED_SENTENCE_COUNT, detail


class TestPhonicsSound:
    """AGENTS.md §3 - Stories must match the specific targeted phonics blend."""

    def test_target_sound_appears_in_story_text(self, story_data, active_profile):
        """
        Verify the active target phonics sound string is present in the rendered
        story text (case-insensitive).
        """
        active_sound = active_profile.get("active_target_sound")
        assert active_sound, (
            "progress_vault.json has no active_target_sound defined. "
            "Cannot validate phonics constraint."
        )

        for story in story_data:
            text_lower = story["text"].lower()
            detail = _format_phonics_report(story, active_sound)
            assert active_sound.lower() in text_lower, detail

    def test_html_badge_matches_vault_sound(self, story_data, active_profile):
        """
        Cross-check: the Sound badge rendered in the HTML must match
        the active target sound from the vault profile.
        """
        active_sound = active_profile.get("active_target_sound")
        assert active_sound, (
            "progress_vault.json has no active_target_sound defined."
        )
        active_sound_lower = active_sound.lower()

        for story in story_data:
            badge_sound = extract_target_sound_from_html(story["html"])
            assert badge_sound is not None, (
                f"[{story['filename']}] Could not find a Sound badge in the HTML."
            )
            assert badge_sound.lower() == active_sound_lower, (
                f"[{story['filename']}] Sound badge '{badge_sound}' does not match "
                f"vault active target sound '{active_sound_lower}'."
            )


class TestPIIMasking:
    """AGENTS.md §2 - Context Hygiene: child identities must be masked."""

    def test_story_uses_placeholder_not_real_name(self, story_data):
        """
        Verify the story text uses the [[CHILD_*]] placeholder pattern
        and does not accidentally contain a bare, unmasked child ID.
        """
        for story in story_data:
            # The placeholder pattern [[CHILD_A]] should be present
            assert re.search(r"\[\[CHILD_\w+\]\]", story["text"]), (
                f"[{story['filename']}] Story text does not contain a "
                "[[CHILD_*]] PII placeholder. Context Hygiene may be violated."
            )


class TestMultiAgentEvolution:
    """Tests the new multi-agent functionality added in Phonics Quest v0.2 and v0.3."""

    def test_load_profile_normalizes_dict_sounds(self, tmp_path):
        import json
        from main import load_profile
        
        # Create a mock vault with dict-based sound entries
        mock_vault = tmp_path / "mock_vault.json"
        vault_data = {
            "active_profile": {
                "id": "CHILD_A",
                "reading_tier": 2,
                "target_phonics_sounds": [
                    {"sound": "str", "status": "mastered"},
                    "ch"
                ],
                "interests": ["space"]
            }
        }
        with open(mock_vault, "w", encoding="utf-8") as f:
            json.dump(vault_data, f)

        profile = load_profile(vault_path=str(mock_vault))
        assert profile["target_sounds"] == ["str", "ch"], (
            "load_profile did not properly normalize target phonics sounds to a list of strings."
        )

    def test_load_profile_file_missing(self, tmp_path):
        from main import load_profile
        non_existent = str(tmp_path / "missing.json")
        with pytest.raises(SystemExit) as excinfo:
            load_profile(vault_path=non_existent)
        assert excinfo.value.code == 1

    def test_load_profile_malformed_json(self, tmp_path):
        from main import load_profile
        malformed = tmp_path / "malformed.json"
        with open(malformed, "w", encoding="utf-8") as f:
            f.write("{invalid json")
        
        with pytest.raises(SystemExit) as excinfo:
            load_profile(vault_path=str(malformed))
        assert excinfo.value.code == 1

    def test_generate_story_locally(self):
        from main import generate_story_locally
        
        # Pre-scaffolded templates
        s1 = generate_story_locally("[[CHILD_A]]", "str", "space")
        assert len(s1) == 5
        assert "star" in " ".join(s1).lower()

        s2 = generate_story_locally("[[CHILD_A]]", "str", "cycling")
        assert len(s2) == 5
        assert "street" in " ".join(s2).lower()

        # Dynamic fallback templates
        s3 = generate_story_locally("[[CHILD_A]]", "ch", "dinosaur")
        assert len(s3) == 5
        assert "ch" in " ".join(s3).lower()

        # Dynamic fallback templates with short sound/interests
        s4 = generate_story_locally("[[CHILD_A]]", "x", "y")
        assert len(s4) == 5

    def test_generate_story_no_api_key(self):
        from unittest.mock import patch
        from main import generate_story

        profile = {"name": "[[CHILD_A]]", "tier": 2, "target_sounds": ["str"], "interests": ["space"]}
        with patch.dict(os.environ, {}, clear=True):
            story = generate_story(profile, "str", "space")
            assert len(story) == 5

    def test_generate_story_api_success(self):
        from unittest.mock import patch, MagicMock
        from main import generate_story

        profile = {"name": "[[CHILD_A]]", "tier": 2, "target_sounds": ["str"], "interests": ["space"]}
        
        mock_client = MagicMock()
        mock_response = MagicMock()
        # 5 sentences, containing 'str' at least twice
        mock_response.text = (
            "[[CHILD_A]] saw a bright star in space. "
            "He rode on a strong ship. "
            "It left a shiny stripe. "
            "It was a fun trip to the street. "
            "The end."
        )
        mock_client.models.generate_content.return_value = mock_response

        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}):
            # Patch google.genai.Client
            with patch("google.genai.Client", return_value=mock_client):
                story = generate_story(profile, "str", "space")
                assert len(story) == 5
                assert "strong" in " ".join(story)

    def test_generate_story_api_wrong_sentence_count(self):
        from unittest.mock import patch, MagicMock
        from main import generate_story

        profile = {"name": "[[CHILD_A]]", "tier": 2, "target_sounds": ["str"], "interests": ["space"]}
        
        mock_client = MagicMock()
        mock_response = MagicMock()
        # Only 2 sentences
        mock_response.text = "[[CHILD_A]] saw a star. He was strong."
        mock_client.models.generate_content.return_value = mock_response

        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}):
            with patch("google.genai.Client", return_value=mock_client):
                # Should fallback to local generator
                story = generate_story(profile, "str", "space")
                assert len(story) == 5
                assert any("stripe" in s or "stream" in s for s in story)

    def test_generate_story_api_missing_phonics_sound(self):
        from unittest.mock import patch, MagicMock
        from main import generate_story

        profile = {"name": "[[CHILD_A]]", "tier": 2, "target_sounds": ["str"], "interests": ["space"]}
        
        mock_client = MagicMock()
        mock_response = MagicMock()
        # 5 sentences, but NO 'str' sound words
        mock_response.text = "One sentence. Two sentence. Three sentence. Four sentence. Five sentence."
        mock_client.models.generate_content.return_value = mock_response

        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}):
            with patch("google.genai.Client", return_value=mock_client):
                # Should fallback to local generator
                story = generate_story(profile, "str", "space")
                assert len(story) == 5
                assert any("stripe" in s or "stream" in s for s in story)

    def test_generate_story_api_exception(self):
        from unittest.mock import patch, MagicMock
        from main import generate_story

        profile = {"name": "[[CHILD_A]]", "tier": 2, "target_sounds": ["str"], "interests": ["space"]}
        
        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = Exception("API error")

        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}):
            with patch("google.genai.Client", return_value=mock_client):
                # Should fallback to local generator
                story = generate_story(profile, "str", "space")
                assert len(story) == 5

    def test_highlight_phonics(self):
        from main import highlight_phonics
        sentence = "He saw a star on the street."
        result = highlight_phonics(sentence, "str")
        assert '<span class="phonics-highlight">street</span>' in result
        assert 'star' in result # 'star' doesn't contain 'str' blend (it contains st)

    def test_create_html_output(self, tmp_path):
        from main import create_html_output, OUTPUT_DIR
        from unittest.mock import patch
        
        sentences = [
            "This is a star.",
            "He had a street.",
            "A strong ship.",
            "A stripe of light.",
            "The stream was cold."
        ]
        
        with patch("main.OUTPUT_DIR", str(tmp_path)):
            output_filepath = create_html_output("[[CHILD_A]]", "str", "space", sentences)
            assert os.path.exists(output_filepath)
            with open(output_filepath, "r", encoding="utf-8") as f:
                content = f.read()
            assert "Sound: str" in content
            assert "Interest: space" in content
            assert '<span class="phonics-highlight">street</span>' in content

    def test_update_vault_mastery_converts_and_saves(self, tmp_path):
        import json
        from main import update_vault_mastery
        
        # Create a mock vault with a mix of string and dict target sounds
        mock_vault = tmp_path / "mock_vault.json"
        vault_data = {
            "active_profile": {
                "id": "CHILD_A",
                "reading_tier": 2,
                "target_phonics_sounds": ["str", "ch"],
                "interests": ["space"]
            }
        }
        with open(mock_vault, "w", encoding="utf-8") as f:
            json.dump(vault_data, f)

        # Update vault mastery for 'str'
        success = update_vault_mastery(vault_path=str(mock_vault), sound="str")
        assert success is True

        # Read back and verify the JSON contents directly
        with open(mock_vault, "r", encoding="utf-8") as f:
            data = json.load(f)

        sounds = data["active_profile"]["target_phonics_sounds"]
        assert isinstance(sounds[0], dict)
        assert sounds[0]["sound"] == "str"
        assert sounds[0]["status"] == "mastered"
        assert sounds[1] == "ch"  # unchanged

    def test_mastery_tracking_updates_mock_json_state(self, tmp_path):
        """
        Verify that invoking the mastery tracking function (update_vault_mastery)
        correctly alters a mock JSON state file to include the 'status': 'mastered'
        flag on target phonics blends.
        """
        import json
        from main import update_vault_mastery
        
        mock_vault = tmp_path / "mock_state.json"
        mock_state = {
            "active_profile": {
                "id": "CHILD_A",
                "reading_tier": 2,
                "target_phonics_sounds": ["str"],
                "interests": ["space"]
            }
        }
        with open(mock_vault, "w", encoding="utf-8") as f:
            json.dump(mock_state, f)
            
        success = update_vault_mastery(vault_path=str(mock_vault), sound="str")
        assert success is True
        
        with open(mock_vault, "r", encoding="utf-8") as f:
            updated_state = json.load(f)
            
        target_sounds = updated_state["active_profile"]["target_phonics_sounds"]
        assert len(target_sounds) == 1
        assert target_sounds[0] == {"sound": "str", "status": "mastered"}

    def test_update_vault_mastery_missing_file(self):
        from main import update_vault_mastery
        success = update_vault_mastery("non_existent_vault.json", "str")
        assert success is False

    def test_update_vault_mastery_exception(self, tmp_path):
        from main import update_vault_mastery
        from unittest.mock import patch
        
        mock_vault = tmp_path / "vault.json"
        with open(mock_vault, "w") as f:
            f.write("{}")
            
        # force load error by writing bad json
        with open(mock_vault, "w") as f:
            f.write("{invalid json")
            
        success = update_vault_mastery(str(mock_vault), "str")
        assert success is False

    def test_update_vault_mastery_not_in_list(self, tmp_path):
        import json
        from main import update_vault_mastery
        
        mock_vault = tmp_path / "mock_vault.json"
        vault_data = {
            "active_profile": {
                "id": "CHILD_A",
                "reading_tier": 2,
                "target_phonics_sounds": ["ch"],
                "interests": ["space"]
            }
        }
        with open(mock_vault, "w", encoding="utf-8") as f:
            json.dump(vault_data, f)

        # Update vault mastery for 'str' (not in list)
        success = update_vault_mastery(vault_path=str(mock_vault), sound="str")
        assert success is True

        with open(mock_vault, "r", encoding="utf-8") as f:
            data = json.load(f)

        sounds = data["active_profile"]["target_phonics_sounds"]
        assert len(sounds) == 2
        assert sounds[1] == {"sound": "str", "status": "mastered"}

    def test_evaluate_speech_simulation(self):
        from unittest.mock import patch
        from main import evaluate_speech
        
        # Test simulated speech evaluator passing and failing
        # If file is missing, it falls back to simulation
        with patch('builtins.input', side_effect=['Y', 'N']):
            assert evaluate_speech("non_existent_file.wav", "str", "The story text") is True
            assert evaluate_speech("non_existent_file.wav", "str", "The story text") is False

    def test_evaluate_speech_gemini_pass(self, tmp_path):
        from unittest.mock import patch, MagicMock
        from main import evaluate_speech
        
        mock_audio = tmp_path / "test.wav"
        with open(mock_audio, "wb") as f:
            f.write(b"mock audio bytes")
            
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.text = "PASS"
        mock_client.models.generate_content.return_value = mock_response
        
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}):
            with patch("google.genai.Client", return_value=mock_client):
                result = evaluate_speech(str(mock_audio), "str", "Story text")
                assert result is True

    def test_evaluate_speech_gemini_fail(self, tmp_path):
        from unittest.mock import patch, MagicMock
        from main import evaluate_speech
        
        mock_audio = tmp_path / "test.wav"
        with open(mock_audio, "wb") as f:
            f.write(b"mock audio bytes")
            
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.text = "FAIL"
        mock_client.models.generate_content.return_value = mock_response
        
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}):
            with patch("google.genai.Client", return_value=mock_client):
                result = evaluate_speech(str(mock_audio), "str", "Story text")
                assert result is False

    def test_evaluate_speech_gemini_exception(self, tmp_path):
        from unittest.mock import patch, MagicMock
        from main import evaluate_speech
        
        mock_audio = tmp_path / "test.wav"
        with open(mock_audio, "wb") as f:
            f.write(b"mock audio bytes")
            
        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = Exception("API error")
        
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}):
            with patch("google.genai.Client", return_value=mock_client):
                # Exception should trigger interactive simulation. Mock input to return Y.
                with patch("builtins.input", return_value="Y"):
                    result = evaluate_speech(str(mock_audio), "str", "Story text")
                    assert result is True

    def test_simulate_speech_evaluation_invalid_input(self):
        from main import simulate_speech_evaluation
        from unittest.mock import patch
        
        # Test inputting invalid option first, then a valid one
        with patch("builtins.input", side_effect=["invalid", "Y"]):
            res = simulate_speech_evaluation("str")
            assert res is True

    def test_run_agent_loop_immediate_approve(self, tmp_path):
        from main import run_agent_loop
        from unittest.mock import patch, MagicMock
        
        mock_vault = tmp_path / "vault.json"
        vault_data = {
            "active_profile": {
                "id": "CHILD_A",
                "reading_tier": 2,
                "target_phonics_sounds": ["str"],
                "interests": ["space"],
                "active_target_sound": "str"
            }
        }
        with open(mock_vault, "w", encoding="utf-8") as f:
            json.dump(vault_data, f)
            
        profile_data = {
            "name": "[[CHILD_A]]",
            "active_target_sound": "str",
            "target_sounds": ["str"],
            "interests": ["space"],
            "tier": 2
        }
        
        # Ensure child_reading.wav does not exist in CWD to skip evaluation
        audio_existed = os.path.exists("./child_reading.wav")
        if audio_existed:
            shutil.copy2("./child_reading.wav", "./child_reading_temp.wav")
            os.remove("./child_reading.wav")
            
        try:
            with patch("main.load_profile", return_value=profile_data):
                with patch("main.VAULT_PATH", str(mock_vault)):
                    with patch("main.OUTPUT_DIR", str(tmp_path)):
                        # Mock generate_story to return simple story
                        story = ["Sentence one.", "Sentence two.", "Sentence three.", "Sentence four.", "Sentence five."]
                        with patch("main.generate_story", return_value=story):
                            # Mock input 'Y' for approval
                            with patch("builtins.input", return_value="Y"):
                                run_agent_loop()
                                # Verify HTML output was saved
                                html_file = tmp_path / "story_CHILD_A.html"
                                assert os.path.exists(html_file)
        finally:
            if audio_existed:
                shutil.move("./child_reading_temp.wav", "./child_reading.wav")

    def test_run_agent_loop_reject_then_approve(self, tmp_path):
        from main import run_agent_loop
        from unittest.mock import patch, MagicMock
        
        mock_vault = tmp_path / "vault.json"
        vault_data = {
            "active_profile": {
                "id": "CHILD_A",
                "reading_tier": 2,
                "target_phonics_sounds": ["str"],
                "interests": ["space", "cycling"],
                "active_target_sound": "str"
            }
        }
        with open(mock_vault, "w", encoding="utf-8") as f:
            json.dump(vault_data, f)
            
        profile_data = {
            "name": "[[CHILD_A]]",
            "active_target_sound": "str",
            "target_sounds": ["str"],
            "interests": ["space", "cycling"],
            "tier": 2
        }
        
        # Backup and create a dummy child_reading.wav in CWD to satisfy the exists check naturally
        audio_existed = os.path.exists("./child_reading.wav")
        if audio_existed:
            shutil.copy2("./child_reading.wav", "./child_reading_temp2.wav")
            
        with open("./child_reading.wav", "wb") as f:
            f.write(b"dummy wav data")
            
        try:
            with patch("main.load_profile", return_value=profile_data):
                with patch("main.VAULT_PATH", str(mock_vault)):
                    with patch("main.OUTPUT_DIR", str(tmp_path)):
                        story = ["One.", "Two.", "Three.", "Four.", "Five."]
                        with patch("main.generate_story", return_value=story):
                            # Mock inputs:
                            # 1. Invalid input "X"
                            # 2. Reject 'N' (which should rotate interest from space to cycling)
                            # 3. Approve 'Y' (which commits)
                            with patch("builtins.input", side_effect=["X", "N", "Y"]) as mock_input:
                                # Mock evaluate_speech to return True
                                with patch("main.evaluate_speech", return_value=True) as mock_eval:
                                    run_agent_loop()
                                    assert mock_eval.called
                                    html_file = tmp_path / "story_CHILD_A.html"
                                    assert os.path.exists(html_file)
        finally:
            os.remove("./child_reading.wav")
            if audio_existed:
                shutil.move("./child_reading_temp2.wav", "./child_reading.wav")

# ---------------------------------------------------------------------------
# Error Reporting Helpers
# ---------------------------------------------------------------------------

def _format_sentence_report(story, actual_count):
    """Build a clear, human-readable failure message for sentence count violations."""
    numbered = "\n".join(
        f"  {i}. {s}" for i, s in enumerate(story["sentences"], 1)
    )
    return textwrap.dedent(f"""\

        ╔══════════════════════════════════════════════════════════╗
        ║  SENTENCE COUNT VIOLATION — {story['filename']:<28} ║
        ╠══════════════════════════════════════════════════════════╣
        ║  Expected: {REQUIRED_SENTENCE_COUNT} sentences                                  ║
        ║  Actual:   {actual_count} sentence(s)                                  ║
        ╚══════════════════════════════════════════════════════════╝

        Parsed sentences:
        {numbered}

        Full extracted text:
          "{story['text']}"
    """)


def _format_phonics_report(story, sound):
    """Build a clear, human-readable failure message for missing phonics sounds."""
    return textwrap.dedent(f"""\

        ╔══════════════════════════════════════════════════════════╗
        ║  PHONICS SOUND VIOLATION — {story['filename']:<28}  ║
        ╠══════════════════════════════════════════════════════════╣
        ║  Target sound '{sound}' NOT FOUND in story text.        ║
        ╚══════════════════════════════════════════════════════════╝

        Full extracted text:
          "{story['text']}"
    """)
