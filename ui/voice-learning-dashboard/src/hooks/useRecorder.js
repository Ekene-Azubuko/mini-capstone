import { useEffect, useRef, useState } from "react";

export function useRecorder() {
  const [status, setStatus] = useState("idle");
  const [durationSeconds, setDurationSeconds] = useState(0);
  const [audioBlob, setAudioBlob] = useState(null);
  const [audioUrl, setAudioUrl] = useState("");
  const [error, setError] = useState("");

  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const timerRef = useRef(null);

  useEffect(() => {
    return () => {
      stopTracks();
      clearTimer();
      if (audioUrl) {
        URL.revokeObjectURL(audioUrl);
      }
    };
  }, [audioUrl]);

  async function startRecording() {
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("This browser cannot access microphone recording.");
      setStatus("unavailable");
      return;
    }

    try {
      reset();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      streamRef.current = stream;
      recorderRef.current = recorder;
      chunksRef.current = [];

      recorder.addEventListener("dataavailable", (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      });

      recorder.addEventListener("stop", () => {
        const blob = new Blob(chunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        const url = URL.createObjectURL(blob);
        setAudioBlob(blob);
        setAudioUrl(url);
        setStatus("ready");
        stopTracks();
      });

      recorder.start();
      setStatus("recording");
      setError("");
      timerRef.current = window.setInterval(() => {
        setDurationSeconds((value) => Number((value + 0.1).toFixed(1)));
      }, 100);
    } catch (err) {
      setError(err.message || "Microphone access was not available.");
      setStatus("unavailable");
      stopTracks();
      clearTimer();
    }
  }

  function stopRecording() {
    if (recorderRef.current?.state === "recording") {
      recorderRef.current.stop();
      clearTimer();
    }
  }

  function reset() {
    clearTimer();
    stopTracks();
    chunksRef.current = [];
    recorderRef.current = null;
    setDurationSeconds(0);
    setAudioBlob(null);
    setError("");
    setStatus("idle");
    setAudioUrl((currentUrl) => {
      if (currentUrl) {
        URL.revokeObjectURL(currentUrl);
      }
      return "";
    });
  }

  function clearTimer() {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }

  function stopTracks() {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  }

  return {
    status,
    durationSeconds,
    audioBlob,
    audioUrl,
    error,
    startRecording,
    stopRecording,
    reset,
  };
}
