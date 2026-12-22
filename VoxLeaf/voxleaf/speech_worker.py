"""Desktop-only isolation. Exiting a worker returns native allocator pools to the OS."""
import multiprocessing as mp
import threading


def _serve(pipe, method):
    from .local_speech import LocalSpeech, LocalSpeechError
    infer = getattr(LocalSpeech(), method)
    with pipe:
        try:
            while (args := pipe.recv()) is not None:
                try:
                    pipe.send((0, infer(*args)))
                except LocalSpeechError as error:
                    pipe.send((error.status, str(error)))
                except Exception as error:
                    pipe.send((503, f"Local speech failed ({type(error).__name__}). Check model installation."))
                del args
        except (EOFError, OSError):
            pass


class SpeechWorker:
    def __init__(self, method, idle):
        self.method, self.idle = method, idle
        self.lock = threading.RLock()
        self.process = self.timer = self.pipe = None

    def _expire(self):
        with self.lock:
            if self.timer is threading.current_thread():
                self.close()

    def close(self):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if self.process:
                self.pipe.close()
                self.process.join(2)
                if self.process.is_alive():
                    self.process.terminate()
                    self.process.join()
                self.process.close()
                self.process = self.pipe = None

    def __call__(self, *args):
        from .local_speech import LocalSpeechError
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if not self.process or not self.process.is_alive():
                self.close()
                ctx = mp.get_context('spawn')
                parent, child = ctx.Pipe()
                proc = ctx.Process(target=_serve, args=(child, self.method), daemon=True)
                try:
                    proc.start()
                except Exception:
                    parent.close()
                    raise
                finally:
                    child.close()
                self.process, self.pipe = proc, parent
            try:
                self.pipe.send(args)
                status, value = self.pipe.recv()
            except (EOFError, OSError) as error:
                self.close()
                raise LocalSpeechError("Speech worker stopped. Retry playback or voice input.") from error
            self.last_used=__import__("time").monotonic()
            self.timer = threading.Timer(self.idle, self._expire)
            self.timer.daemon = True
            self.timer.start()
            if status:
                raise LocalSpeechError(value, status)
            return value
