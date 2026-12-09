# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 VideoChannel Studio contributors
"""Small offline CPU synthesis process; packaged separately from the desktop UI."""
import argparse
import json
from pathlib import Path
import sys
import wave

if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parent / 'vendor'))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', required=True)
    parser.add_argument('--config', required=True)
    parser.add_argument('--text-file', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--speed', type=float, default=1.0)
    args = parser.parse_args()
    if not .75 <= args.speed <= 1.35:
        parser.error('speed must be between 0.75 and 1.35')
    text = Path(args.text_file).read_text(encoding='utf-8').strip()
    if not text or len(text) > 20000:
        parser.error('text must contain 1 to 20000 characters')
    import onnxruntime
    from piper_tts import PiperVoice, PiperConfig, SynthesisConfig
    # Restrict CPU parallelism and providers, and do not enable resource downloads.
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 4
    options.inter_op_num_threads = 1
    config = PiperConfig.from_dict(json.loads(Path(args.config).read_text(encoding='utf-8')))
    voice = PiperVoice(config=config, session=onnxruntime.InferenceSession(
        args.model, sess_options=options, providers=['CPUExecutionProvider']))
    with wave.open(args.output, 'wb') as output:
        voice.synthesize_wav(text, output, syn_config=SynthesisConfig(
            length_scale=1.0 / args.speed, noise_scale=.5, noise_w_scale=.333,
            sentence_silence=.15, normalize_audio=True, volume=.9))
    print(json.dumps({'sample_rate':config.sample_rate, 'characters':len(text)}))

if __name__ == '__main__':
    main()
