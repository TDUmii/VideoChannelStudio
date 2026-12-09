"""Bounded real-model comparison against a known synthetic Vietnamese script.

Run explicitly: python test_speech_quality.py. This is evidence for one quiet,
noisy fixture, not a general accuracy benchmark or proof of user-clip words.
"""
import hashlib
import json
from pathlib import Path
import re
import unicodedata

import speech


def words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize('NFC', text).casefold(), re.UNICODE)


def word_errors(reference, actual):
    expected, observed = words(reference), words(actual)
    row = list(range(len(observed) + 1))
    for i, left in enumerate(expected, 1):
        current = [i]
        for j, right in enumerate(observed, 1):
            current.append(min(current[-1] + 1, row[j] + 1, row[j-1] + (left != right)))
        row = current
    return {'reference_words': len(expected), 'word_errors': row[-1],
            'word_error_rate': row[-1] / max(1, len(expected))}


def main():
    root = Path(__file__).resolve().parent / 'tests_output' / 'v1_5_asr_upgrade' / 'known_script'
    root.mkdir(parents=True, exist_ok=True)
    script = 'Xin chào. Đây là giọng đọc tiếng Việt được tạo trên máy tính.'
    voice = speech.synthesize_voice(script, root)
    quiet = root / 'quiet_noisy_vietnamese.wav'
    speech.run_command(['ffmpeg', '-v', 'error', '-i', voice['output'], '-f', 'lavfi', '-i',
        'anoisesrc=color=white:amplitude=0.0002:sample_rate=22050:duration=4:seed=42',
        '-filter_complex', '[0:a]volume=0.008[v];[v][1:a]amix=inputs=2:normalize=0:duration=first[a]',
        '-map', '[a]', '-c:a', 'pcm_s16le', '-y', quiet])
    before = hashlib.sha256(quiet.read_bytes()).hexdigest()
    results = []
    for profile, preprocess in [('fast', False), ('accurate', True)]:
        result = speech.transcribe_video(quiet, root, {'profile': profile, 'preprocess': preprocess, 'language': 'vi'})
        results.append({'profile': profile, 'preprocess': preprocess, 'transcript': result['transcript'],
                        'errors': word_errors(script, result['transcript']), 'metrics': result['metrics'],
                        'report_json': result['report_json']})
    assert hashlib.sha256(quiet.read_bytes()).hexdigest() == before
    assert results[1]['metrics']['audio']['peak_amplitude'] <= .951
    assert results[1]['errors']['word_error_rate'] <= results[0]['errors']['word_error_rate']
    comparison = {'pass': True, 'scope': 'One synthetic standard-voice Vietnamese script, attenuated and mixed with deterministic white noise.',
                  'reference_text': script, 'quiet_source': str(quiet), 'source_unchanged': True,
                  'source_sha256': before, 'results': results,
                  'limitations': 'This proves only the bounded fixture. Real Shopee names, numbers and words still require review.'}
    (root / 'comparison.json').write_text(json.dumps(comparison, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(comparison, ensure_ascii=True, indent=2))


if __name__ == '__main__':
    main()
