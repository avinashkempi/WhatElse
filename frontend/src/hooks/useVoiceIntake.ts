import { useCallback, useEffect, useRef, useState } from "react";
import { transcribeAudio } from "../api/client";

export interface VoiceTranscription {
  text: string;
  language: string;
  provider: string;
}

export function useVoiceIntake() {
  const [isRecording, setIsRecording] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [durationSec, setDurationSec] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);
  const resolveStopRef = useRef<((res: VoiceTranscription | null) => void) | null>(null);

  const cleanupMedia = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    recorderRef.current = null;
  }, []);

  useEffect(() => cleanupMedia, [cleanupMedia]);

  const startRecording = useCallback(async () => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("Microphone capture is unavailable in this browser.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];

      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : "audio/webm";

      const recorder = new MediaRecorder(stream, { mimeType });
      recorderRef.current = recorder;

      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) chunksRef.current.push(e.data);
      };

      recorder.onstop = async () => {
        const blob = new Blob(chunksRef.current, { type: mimeType });
        cleanupMedia();
        setIsRecording(false);

        if (blob.size === 0) {
          setError("No audio captured. Please try again.");
          resolveStopRef.current?.(null);
          resolveStopRef.current = null;
          return;
        }

        setIsTranscribing(true);
        try {
          const out = await transcribeAudio(blob, "voice-note.webm");
          resolveStopRef.current?.({
            text: out.text,
            language: out.language,
            provider: out.provider,
          });
        } catch (err) {
          const msg = err instanceof Error ? err.message : "Transcription failed";
          setError(msg);
          resolveStopRef.current?.(null);
        } finally {
          setIsTranscribing(false);
          resolveStopRef.current = null;
        }
      };

      setDurationSec(0);
      recorder.start(250);
      setIsRecording(true);
      timerRef.current = window.setInterval(() => {
        setDurationSec((prev) => prev + 1);
      }, 1000);
    } catch (err) {
      cleanupMedia();
      setIsRecording(false);
      setError(err instanceof Error ? err.message : "Microphone permission denied.");
    }
  }, [cleanupMedia]);

  const stopRecording = useCallback((): Promise<VoiceTranscription | null> => {
    return new Promise((resolve) => {
      const rec = recorderRef.current;
      if (!rec || rec.state === "inactive") {
        resolve(null);
        return;
      }
      resolveStopRef.current = resolve;
      rec.stop();
    });
  }, []);

  const transcribeFile = useCallback(async (file: File): Promise<VoiceTranscription | null> => {
    setError(null);
    setIsTranscribing(true);
    try {
      const out = await transcribeAudio(file, file.name);
      return { text: out.text, language: out.language, provider: out.provider };
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audio transcription failed");
      return null;
    } finally {
      setIsTranscribing(false);
    }
  }, []);

  return {
    isRecording,
    isTranscribing,
    durationSec,
    error,
    clearError: () => setError(null),
    startRecording,
    stopRecording,
    transcribeFile,
  };
}
