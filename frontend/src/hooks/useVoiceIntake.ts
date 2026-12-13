import { useCallback, useEffect, useRef, useState } from "react";
import { decodeLongAudio, segments } from "./audioSegments";
import { transcribeAudio } from "../api/client";

export interface VoiceTranscription {
  text: string;
  language: string;
  provider: string;
  confidence: number | null;
}

async function transcribe(blob: Blob, filename: string, language: string): Promise<VoiceTranscription> {
  const mono = await decodeLongAudio(blob);
  if (!mono) return transcribeAudio(blob, filename, language);
  const parts: VoiceTranscription[] = [];
  // Keep ordering stable and limit in-flight uploads even on long recordings.
  const chunks = segments(mono);
  for (;;) {
    const first = chunks.next();
    if (first.done) break;
    const second = chunks.next();
    const pair = second.done ? [first.value] : [first.value, second.value];
    parts.push(...await Promise.all(pair.map(chunk => transcribeAudio(chunk, "part.wav", language))));
  }
  const dominant = parts.reduce((best, part) => part.text.length > best.text.length ? part : best);
  const mixed = parts.some(part => part.language !== dominant.language);
  return {
    ...dominant,
    text: parts.map(part => part.text).join("\n"),
    language: mixed ? "auto" : dominant.language,
    confidence: parts.every(p => p.confidence !== null)
      ? Math.min(...parts.map(p => p.confidence!)) : null,
  };
}

export function useVoiceIntake(language: string) {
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
        : MediaRecorder.isTypeSupported("audio/mp4") ? "audio/mp4" : "";

      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      recorderRef.current = recorder;

      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) chunksRef.current.push(e.data);
      };

      recorder.onstop = async () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || mimeType });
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
          const out = await transcribe(blob, blob.type.includes("mp4") ? "voice-note.mp4" : "voice-note.webm", language);
          resolveStopRef.current?.(out);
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
  }, [cleanupMedia, language]);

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
      return await transcribe(file, file.name, language);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audio transcription failed");
      return null;
    } finally {
      setIsTranscribing(false);
    }
  }, [language]);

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
