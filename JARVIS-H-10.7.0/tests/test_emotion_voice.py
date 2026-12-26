from pathlib import Path
import shutil
import subprocess
import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which('node')

@pytest.mark.skipif(NODE is None, reason='Node.js is not installed')
def test_emotion_voice_heuristics_and_safe_prosody():
    result = subprocess.run(
        [NODE, str(ROOT / 'tests/frontend/test_emotion_voice.cjs')],
        capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'assertions passed' in result.stdout

def test_adaptive_voice_settings_are_nested_under_voice():
    import yaml
    config = yaml.safe_load((ROOT / 'config/config.yaml').read_text(encoding='utf-8'))
    voice = config['voice']
    assert voice['adaptive_emotion']['enabled_by_default'] is True
    assert voice['adaptive_emotion']['intensity'] == 'subtle'
    assert 'adaptive_emotion' not in config['wake_word']

@pytest.mark.skipif(NODE is None, reason='Node.js is not installed')
def test_showrunner_face_expression_director():
    result = subprocess.run(
        [NODE, str(ROOT / 'tests/frontend/test_face_expressions.cjs')],
        capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'face expression assertions passed' in result.stdout
