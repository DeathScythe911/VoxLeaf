"""Optional local CPU speech engines. No cloud requests or automatic model downloads.

Install with setup-offline-ai.ps1 and use downloaded models in DATA_DIR/models.
Web clients receive audio, but model weights and uploaded books remain server-side.
"""
import asyncio
import importlib.util
import io
import logging
import os
import threading
import wave
import zipfile
from .speech_worker import SpeechWorker
from pathlib import Path
from . import config

log = logging.getLogger('voxleaf.local_speech')

# Kokoro 1.0's voice packs identify their language with the first letter.
KOKORO_LANGUAGES = {
    'a': ('en-US', 'en-us'), 'b': ('en-GB', 'en-gb'),
    'e': ('es-ES', 'es'), 'f': ('fr-FR', 'fr-fr'),
    'h': ('hi-IN', 'hi'), 'i': ('it-IT', 'it'),
    'j': ('ja-JP', 'ja'), 'p': ('pt-BR', 'pt-br'),
    'z': ('zh-CN', 'zh'),
}


def cpu_options(opts):
    # Keep some capacity for Qt, playback and the OS. Idle desktop workers
    # still exit, so their scratch buffers never stay allocated indefinitely.
    available = getattr(os, "process_cpu_count", os.cpu_count)() or 2
    if hasattr(os, "sched_getaffinity"):
        available = min(available, len(os.sched_getaffinity(0)))
    lean = os.getenv("VOXLEAF_LOW_RAM") == "1"
    opts.enable_cpu_mem_arena = opts.enable_mem_pattern = not lean
    opts.intra_op_num_threads = max(1, min(4 if lean else 6, available - 1))
    opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return opts


class LocalSpeechError(Exception):
    def __init__(self, message, status=503):
        super().__init__(message)
        self.status = status


class LocalSpeech:
    def __init__(self):
        self.narrator = SpeechWorker('_tts_sync', 90)
        self.microphone = SpeechWorker('_stt_sync', 20)
        self._tts_gate = asyncio.Semaphore(1)
        self._stt_gate = asyncio.Semaphore(1)
        self._tts = None
        self._stt = None
        self._tts_lock = threading.RLock()
        self._stt_lock = threading.RLock()

    @property
    def model_dir(self) -> Path:
        return Path(os.environ.get('LOCAL_SPEECH_MODEL_DIR') or config.DATA_DIR / 'models').expanduser().resolve()

    @property
    def tts_ready(self):
        try:
            installed = importlib.util.find_spec('kokoro_onnx') is not None
        except (ValueError, ImportError):
            installed = False
        return installed and all((self.model_dir / name).is_file() for name in ('kokoro-v1.0.onnx', 'voices-v1.0.bin'))

    @property
    def stt_ready(self):
        try:
            installed = importlib.util.find_spec('faster_whisper') is not None
        except (ValueError, ImportError):
            installed = False
        return installed and all((self.model_dir/'whisper-base'/name).is_file() for name in ('model.bin','config.json','tokenizer.json','vocabulary.txt'))

    @property
    def status(self):
        return {
            'tts_ready': self.tts_ready, 'stt_ready': self.stt_ready,
            'tts_name': 'Kokoro 82M (local)', 'stt_name': 'Whisper base (local)',
            'note': 'Local models run on the computer hosting VoxLeaf. Download once, then run offline.',
        }

    def _kokoro(self):
        if not self.tts_ready:
            raise LocalSpeechError('Kokoro is not installed. Run setup-offline-ai.ps1 from the VoxLeaf folder.')
        with self._tts_lock:
            if self._tts is None:
                try:
                    import onnxruntime as ort
                    ort.disable_telemetry_events()
                    from kokoro_onnx import Kokoro
                    opts = cpu_options(ort.SessionOptions())
                    power=getattr(self,'_power','Balanced')
                    providers=['CPUExecutionProvider']
                    if power=='Eco':
                        opts.intra_op_num_threads=2
                        opts.enable_cpu_mem_arena=opts.enable_mem_pattern=False
                    if power=='Turbo':opts.intra_op_num_threads=min(12,os.cpu_count() or 4)
                    if power=='GPU':
                        providers=[p for p in ['CUDAExecutionProvider','DmlExecutionProvider'] if p in ort.get_available_providers()]+providers
                        opts.enable_mem_pattern=False
                    session = ort.InferenceSession(str(self.model_dir / 'kokoro-v1.0.onnx'),
                                                   sess_options=opts, providers=providers)
                    self._tts = Kokoro.from_session(session, str(self.model_dir / 'voices-v1.0.bin'))
                except (RuntimeError,ValueError,OSError) as exc:
                    raise LocalSpeechError('Kokoro could not load. Rerun the model installer to verify its files.') from exc
            return self._tts

    def _whisper(self):
        if not self.stt_ready:
            raise LocalSpeechError('Whisper is not installed. Run setup-offline-ai.ps1 from the VoxLeaf folder.')
        with self._stt_lock:
            if self._stt is None:
                from faster_whisper import WhisperModel
                try:
                    self._stt = WhisperModel(str(self.model_dir / 'whisper-base'), device='cpu', compute_type='int8',cpu_threads=2,num_workers=1,local_files_only=True)
                except (RuntimeError,ValueError,OSError) as exc:
                    raise LocalSpeechError('Whisper could not load. Check its downloaded files and server memory.') from exc
            return self._stt

    def _voices_sync(self):
        try:
            with zipfile.ZipFile(self.model_dir / 'voices-v1.0.bin') as pack:
                names = sorted(name[:-4] for name in pack.namelist() if name.endswith('.npy'))
        except (OSError, zipfile.BadZipFile) as error:
            raise LocalSpeechError('Invalid Kokoro voice pack. Verify downloaded models.') from error
        result = []
        for voice in names:
            if not isinstance(voice, str) or not voice or voice[0] not in KOKORO_LANGUAGES:
                continue
            language, _ = KOKORO_LANGUAGES[voice[0]]
            result.append({
                'name': 'local:' + voice,
                'label': voice.replace('_', ' ').title(),
                'languages': [language],
                'family': 'Kokoro · free/offline',
                'engine': 'local',
                'supports_pitch_and_speed': False,
            })
        return result

    async def voices(self):
        return await asyncio.to_thread(self._voices_sync) if self.tts_ready else []

    @staticmethod
    def validate_voice(voice, language, voices):
        match = next((v for v in voices if v['name'] == voice), None)
        if not match or language not in match['languages']:
            raise LocalSpeechError('Select a supported Kokoro voice and its matching language.', 422)
        return match

    def _tts_sync(self, text, voice, language, speed, recipe=None):
        if len(text) > 1300:
            raise LocalSpeechError('Passage is too long for local narration.', 422)
        prefix = voice.removeprefix('local:')
        if not voice.startswith('local:') or not prefix or prefix[0] not in KOKORO_LANGUAGES:
            raise LocalSpeechError('Unrecognized local voice.', 422)
        expected_lang, lang_arg = KOKORO_LANGUAGES[prefix[0]]
        if language != expected_lang:
            raise LocalSpeechError('Voice language does not match the selected language.', 422)
        if not 0.5 <= speed <= 2.0:
            raise LocalSpeechError('Local narration speed must be between 0.5 and 2.0.', 422)
        with self._tts_lock:
            power=(recipe or {}).get('power','Balanced')
            if power!=getattr(self,'_power','Balanced'):
                self._tts=None
                self._power=power
            engine = self._kokoro()
            if prefix not in engine.get_voices():
                raise LocalSpeechError('That voice is not included in the local model.', 422)
            try:
                if recipe:
                    from .studio import render
                    samples,sample_rate,ticks=render(engine,text,prefix,speed,lang_arg,recipe)
                else:
                    from .studio import timed
                    samples,sample_rate,ticks=timed(engine,text,prefix,speed,lang_arg)
            except (ValueError, RuntimeError) as exc:
                log.warning('Local synthesis failed: %s', exc)
                raise LocalSpeechError('Kokoro could not narrate this passage. Try another voice or language.', 422) from exc
        import numpy as np
        pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype('<i2')
        result = io.BytesIO()
        with wave.open(result, 'wb') as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(sample_rate)
            writer.writeframes(pcm.tobytes())
        from .studio import TimedWav
        data=TimedWav(result.getvalue())
        data.ticks=ticks
        return data

    async def synthesize(self, text, voice, language, speed=1.0, recipe=None):
        if not self.tts_ready:
            raise LocalSpeechError('Kokoro has not been installed. Run setup-offline-ai.ps1.')
        async with self._tts_gate:
            return await asyncio.to_thread(self.narrator if config.ENV == "desktop" else self._tts_sync, text, voice, language, speed, *([recipe] if recipe else []))

    def _stt_sync(self, raw):
        with self._stt_lock:
            model = self._whisper()
            try:
                segments, _ = model.transcribe(io.BytesIO(raw), beam_size=5, condition_on_previous_text=False)
                return ' '.join(segment.text.strip() for segment in segments).strip()
            except (ValueError, RuntimeError, OSError) as exc:
                log.warning('Local voice decoding failed: %s', exc)
                raise LocalSpeechError('Unable to decode the microphone clip for local recognition.', 422) from exc

    async def recognize(self, raw):
        if not self.stt_ready:
            raise LocalSpeechError('Whisper is not installed. Run setup-offline-ai.ps1.')
        async with self._stt_gate:
            return await asyncio.to_thread(self.microphone if config.ENV == "desktop" else self._stt_sync, raw)


local_speech = LocalSpeech()
