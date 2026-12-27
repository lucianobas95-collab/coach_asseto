"""Queue Windows speech for both console and desktop clients."""

import os
import queue
import subprocess
import threading


def speak(text: str):
    # Pass track names as data, never as part of the PowerShell command.
    command = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = 1; $s.Speak($env:ACC_COACH_SPEECH)"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        env={**os.environ, "ACC_COACH_SPEECH": text},
        creationflags=0x08000000,
        check=True,
    )


class SpeechService:
    def __init__(self, *, capacity=2, log=print, speaker=speak):
        self._queue = queue.Queue()
        self._capacity = capacity
        self._log = log
        self._speaker = speaker
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def say(self, text: str):
        if text and self._queue.qsize() < self._capacity:
            self._queue.put(text)

    def stop(self):
        self._queue.put(None)

    def _worker(self):
        while True:
            text = self._queue.get()
            if text is None:
                return
            if self._log:
                self._log(f"\n[COACH] {text}")
            try:
                self._speaker(text)
            except (OSError, subprocess.CalledProcessError) as error:
                if self._log:
                    self._log(f"Falha na síntese de voz: {error}")
