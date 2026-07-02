import os
import json
import shutil
import pytest
from unittest.mock import MagicMock
import main
import app
from streamlit.testing.v1 import AppTest

VAULT_PATH = os.path.join("data", "progress_vault.json")
BACKUP_PATH = os.path.join("data", "progress_vault_backup.json")
AUDIO_PATH = "./child_reading.wav"
AUDIO_BACKUP_PATH = "./child_reading_backup.wav"

@pytest.fixture
def workspace_tmp_path():
    path = os.path.join(".", "test_temp")
    os.makedirs(path, exist_ok=True)
    yield path
    if os.path.exists(path):
        try:
            shutil.rmtree(path)
        except Exception:
            pass

@pytest.fixture(autouse=True)
def setup_and_teardown_vault():
    # 1. Back up progress_vault.json if it exists
    vault_existed = os.path.exists(VAULT_PATH)
    if vault_existed:
        shutil.copy2(VAULT_PATH, BACKUP_PATH)
        
    # Back up child_reading.wav if it exists
    audio_existed = os.path.exists(AUDIO_PATH)
    if audio_existed:
        shutil.copy2(AUDIO_PATH, AUDIO_BACKUP_PATH)
        
    # Ensure a clean mock vault exists
    os.makedirs(os.path.dirname(VAULT_PATH), exist_ok=True)
    mock_vault = {
        "active_profile": {
            "id": "CHILD_A",
            "reading_tier": 2,
            "active_target_sound": "str",
            "target_phonics_sounds": [
                "str",
                "ch"
            ],
            "interests": [
                "space",
                "cycling"
            ]
        }
    }
    with open(VAULT_PATH, "w", encoding="utf-8") as f:
        json.dump(mock_vault, f, indent=4)

    # 2. Mock slow/API functions to make tests fast and isolated
    orig_generate_story = main.generate_story

    main.generate_story = MagicMock(return_value=[
        "[[CHILD_A]] saw a bright star in space.",
        "He wanted to stretch his arms to touch the glowing light.",
        "A strong ship flew by with a shiny silver stripe.",
        "The ship left a long stream of dust in the sky.",
        "It was a fun trip to the stars for [[CHILD_A]]."
    ])

    yield

    # Restore functions
    main.generate_story = orig_generate_story

    # Clean up generated test output files
    test_story = os.path.join("output", "story_CHILD_A.html")
    if os.path.exists(test_story):
        try:
            os.remove(test_story)
        except Exception:
            pass
            
    # Restore backups
    if vault_existed:
        shutil.move(BACKUP_PATH, VAULT_PATH)
    else:
        if os.path.exists(VAULT_PATH):
            os.remove(VAULT_PATH)
            
    if audio_existed:
        shutil.move(AUDIO_BACKUP_PATH, AUDIO_PATH)
    else:
        if os.path.exists(AUDIO_PATH):
            os.remove(AUDIO_PATH)


def test_app_initial_load():
    """Test that the application renders correct profile metrics upon initial startup."""
    at = AppTest.from_file("app.py").run(timeout=25)
    assert not at.exception
    
    metrics = at.metric
    assert len(metrics) >= 3
    
    profile_metric = next(m for m in metrics if m.label == "Child Profile")
    tier_metric = next(m for m in metrics if m.label == "Reading Tier")
    
    assert profile_metric.value == "[[CHILD_A]]"
    assert tier_metric.value == "Tier 2"


def test_app_save_profile():
    """Test updating the profile settings and saving to disk."""
    at = AppTest.from_file("app.py").run(timeout=25)
    assert not at.exception
    
    # Modify reading tier slider
    assert len(at.slider) > 0
    at.slider[0].set_value(3).run(timeout=25)
    
    # Modify interests text area
    assert len(at.text_area) > 0
    at.text_area[0].input("space, cycling, reading").run(timeout=25)
    
    # Click Save Profile
    save_btn = next(b for b in at.button if b.label == "💾 Save Profile")
    save_btn.click().run(timeout=25)
    
    # Verify the vault JSON was modified
    with open(VAULT_PATH, "r", encoding="utf-8") as f:
        vault = json.load(f)
    
    profile = vault["active_profile"]
    assert profile["reading_tier"] == 3
    assert "reading" in profile["interests"]


def test_app_story_generation_and_hitl_approval():
    """Test the complete workflow: generate story, display HITL gateway, and approve."""
    at = AppTest.from_file("app.py").run(timeout=25)
    assert not at.exception
    
    # Click "Generate Bedtime Story"
    gen_btn = next(b for b in at.button if b.label == "🚀 Generate Bedtime Story")
    gen_btn.click().run(timeout=25)
    
    # Check that story draft is generated and visible
    assert len(at.warning) > 0
    assert any("story draft generated" in w.body.lower() for w in at.warning)
    
    approve_btn = next(b for b in at.button if "approve" in b.label.lower())
    approve_btn.click().run(timeout=25)
    
    # Check that HTML output was written to disk
    story_html_path = os.path.join("output", "story_CHILD_A.html")
    assert os.path.exists(story_html_path)
    
    # Verify it shows active story preview (which renders st.info box right next to it)
    assert len(at.info) > 0
    assert any("print story" in i.body.lower() for i in at.info)


def test_app_story_generation_and_hitl_rejection():
    """Test story generation followed by user rejection."""
    at = AppTest.from_file("app.py").run(timeout=25)
    assert not at.exception
    
    # Generate story
    gen_btn = next(b for b in at.button if b.label == "🚀 Generate Bedtime Story")
    gen_btn.click().run(timeout=25)
    
    # Check that story draft is present
    assert any("story draft generated" in w.body.lower() for w in at.warning)
    
    # Reject story
    reject_btn = next(b for b in at.button if "reject" in b.label.lower())
    reject_btn.click().run(timeout=25)
    
    # Check that warning is updated to show rejection status
    assert any("rejected and discarded" in w.body.lower() for w in at.warning)


def test_app_speech_evaluation_simulation_pass():
    """Test the speech evaluation flow using simulated parental pass inputs."""
    orig_eval = app.run_speech_evaluation_agent
    app.run_speech_evaluation_agent = MagicMock(return_value=(None, ["[*] Mocked simulation trigger."]))
    try:
        at = AppTest.from_file("app.py").run(timeout=25)
        gen_btn = next(b for b in at.button if b.label == "🚀 Generate Bedtime Story")
        gen_btn.click().run(timeout=25)
        
        approve_btn = next(b for b in at.button if "approve" in b.label.lower())
        approve_btn.click().run(timeout=25)
        
        # Write dummy child_reading.wav to ensure audio file is present for evaluation
        with open(AUDIO_PATH, "wb") as f:
            f.write(b"dummy audio data")
            
        # Click "Run Speech Evaluator Agent"
        eval_btn = next(b for b in at.button if b.label == "🔍 Run Speech Evaluator Agent")
        eval_btn.click().run(timeout=25)
        
        # Verify simulation buttons are visible
        sim_pass_btn = next(b for b in at.button if "yes" in b.label.lower())
        sim_pass_btn.click().run(timeout=25)
        
        # Verify success banner is shown
        assert len(at.success) > 0
        assert any("evaluation success" in s.body.lower() for s in at.success)
        
        # Verify the progress vault sound is marked as mastered
        with open(VAULT_PATH, "r", encoding="utf-8") as f:
            vault = json.load(f)
        sounds = vault["active_profile"]["target_phonics_sounds"]
        
        str_sound = next(s for s in sounds if isinstance(s, dict) and s.get("sound") == "str")
        assert str_sound["status"] == "mastered"
    finally:
        app.run_speech_evaluation_agent = orig_eval


def test_app_speech_evaluation_simulation_fail():
    """Test the speech evaluation flow using simulated parental fail inputs."""
    orig_eval = app.run_speech_evaluation_agent
    app.run_speech_evaluation_agent = MagicMock(return_value=(None, ["[*] Mocked simulation trigger."]))
    try:
        at = AppTest.from_file("app.py").run(timeout=25)
        gen_btn = next(b for b in at.button if b.label == "🚀 Generate Bedtime Story")
        gen_btn.click().run(timeout=25)
        
        approve_btn = next(b for b in at.button if "approve" in b.label.lower())
        approve_btn.click().run(timeout=25)
        
        with open(AUDIO_PATH, "wb") as f:
            f.write(b"dummy audio data")
            
        # Click "Run Speech Evaluator Agent"
        eval_btn = next(b for b in at.button if b.label == "🔍 Run Speech Evaluator Agent")
        eval_btn.click().run(timeout=25)
        
        # Click simulated fail button
        sim_fail_btn = next(b for b in at.button if "no" in b.label.lower())
        sim_fail_btn.click().run(timeout=25)
        
        # Verify warning banner (struggled with pronunciation) is shown
        assert len(at.warning) > 0
        assert any("struggled with pronunciation" in w.body.lower() for w in at.warning)
    finally:
        app.run_speech_evaluation_agent = orig_eval


def test_app_restart_session():
    """Test starting a new story session resets dashboard state items."""
    orig_eval = app.run_speech_evaluation_agent
    app.run_speech_evaluation_agent = MagicMock(return_value=(None, ["[*] Mocked simulation trigger."]))
    try:
        at = AppTest.from_file("app.py").run(timeout=25)
        gen_btn = next(b for b in at.button if b.label == "🚀 Generate Bedtime Story")
        gen_btn.click().run(timeout=25)
        
        approve_btn = next(b for b in at.button if "approve" in b.label.lower())
        approve_btn.click().run(timeout=25)
        
        # Run evaluation simulation to completion
        with open(AUDIO_PATH, "wb") as f:
            f.write(b"dummy audio data")
        eval_btn = next(b for b in at.button if b.label == "🔍 Run Speech Evaluator Agent")
        eval_btn.click().run(timeout=25)
        
        sim_pass_btn = next(b for b in at.button if "yes" in b.label.lower())
        sim_pass_btn.click().run(timeout=25)
        
        # Reset/restart button is now visible
        restart_btn = next(b for b in at.button if "start new story session" in b.label.lower())
        restart_btn.click().run(timeout=25)
        
        # Verify state is reset
        assert at.session_state["story_draft"] is None
        assert at.session_state["story_approved"] is False
        assert at.session_state["eval_finished"] is False
    finally:
        app.run_speech_evaluation_agent = orig_eval


def test_load_vault_raw_missing_file(workspace_tmp_path):
    import app
    mock_vault = os.path.join(workspace_tmp_path, "missing_vault.json")
    data = app.load_vault_raw(vault_path=mock_vault)
    assert data is not None
    assert data["active_profile"]["id"] == "CHILD_A"
    assert os.path.exists(mock_vault)


def test_load_vault_raw_malformed_json(workspace_tmp_path):
    import app
    from unittest.mock import patch
    
    mock_vault = os.path.join(workspace_tmp_path, "malformed.json")
    with open(mock_vault, "w", encoding="utf-8") as f:
        f.write("{invalid json")
        
    with patch("streamlit.error") as mock_err:
        data = app.load_vault_raw(vault_path=mock_vault)
        assert data is None
        assert mock_err.called


def test_save_vault_exception(workspace_tmp_path):
    import app
    from unittest.mock import patch
    
    with patch("streamlit.error") as mock_err:
        # Passing a directory path raises IsADirectoryError / PermissionError when trying to open as a file
        res = app.save_vault(None, workspace_tmp_path)
        assert res is False
        assert mock_err.called


def test_run_speech_evaluation_agent_missing_audio():
    import app
    res, logs = app.run_speech_evaluation_agent("non_existent_file.wav", "str", "story")
    assert res is False
    assert any("Audio file is missing or empty" in log for log in logs)


def test_run_speech_evaluation_agent_no_api_key(workspace_tmp_path):
    import app
    from unittest.mock import patch
    
    dummy_wav = os.path.join(workspace_tmp_path, "dummy.wav")
    with open(dummy_wav, "wb") as f:
        f.write(b"data")
        
    with patch.dict(os.environ, {}, clear=True):
        res, logs = app.run_speech_evaluation_agent(dummy_wav, "str", "story")
        assert res is None
        assert any("requires manual parental simulation" in log for log in logs)


def test_run_speech_evaluation_agent_api_pass(workspace_tmp_path):
    import app
    from unittest.mock import patch, MagicMock
    
    dummy_wav = os.path.join(workspace_tmp_path, "dummy.wav")
    with open(dummy_wav, "wb") as f:
        f.write(b"data")
        
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.text = "PASS"
    mock_client.models.generate_content.return_value = mock_response
    
    with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}):
        with patch("google.genai.Client", return_value=mock_client):
            res, logs = app.run_speech_evaluation_agent(dummy_wav, "str", "story")
            assert res is True
            assert any("Contacting Gemini API" in log for log in logs)


def test_run_speech_evaluation_agent_api_fail(workspace_tmp_path):
    import app
    from unittest.mock import patch, MagicMock
    
    dummy_wav = os.path.join(workspace_tmp_path, "dummy.wav")
    with open(dummy_wav, "wb") as f:
        f.write(b"data")
        
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.text = "FAIL"
    mock_client.models.generate_content.return_value = mock_response
    
    with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}):
        with patch("google.genai.Client", return_value=mock_client):
            res, logs = app.run_speech_evaluation_agent(dummy_wav, "str", "story")
            assert res is False


def test_run_speech_evaluation_agent_api_exception(workspace_tmp_path):
    import app
    from unittest.mock import patch, MagicMock
    
    dummy_wav = os.path.join(workspace_tmp_path, "dummy.wav")
    with open(dummy_wav, "wb") as f:
        f.write(b"data")
        
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = Exception("API error")
    
    with patch.dict(os.environ, {"GEMINI_API_KEY": "fake_key"}):
        with patch("google.genai.Client", return_value=mock_client):
            res, logs = app.run_speech_evaluation_agent(dummy_wav, "str", "story")
            assert res is None
            assert any("Gemini API audio analysis failed" in log for log in logs)

