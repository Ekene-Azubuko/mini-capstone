import { useEffect, useMemo, useState } from "react";

import { loadDashboardSnapshot, uploadEnrollmentRecording } from "../services/dashboardService.js";

export function useDashboardData(user) {
  const [snapshot, setSnapshot] = useState(null);
  const [currentPromptIndex, setCurrentPromptIndex] = useState(0);
  const [submitStatus, setSubmitStatus] = useState("idle");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user?.id) {
      return undefined;
    }
    let active = true;
    setError("");
    loadDashboardSnapshot(user.id)
      .then((data) => {
        if (active) {
          setSnapshot(data);
          setCurrentPromptIndex(0);
        }
      })
      .catch((err) => {
        if (active) {
          setError(err.message || "Could not load dashboard data.");
        }
      });
    return () => {
      active = false;
    };
  }, [user?.id]);

  useEffect(() => {
    if (!user?.id || !shouldPollTraining(snapshot)) {
      return undefined;
    }

    let active = true;
    const intervalId = window.setInterval(() => {
      loadDashboardSnapshot(user.id)
        .then((data) => {
          if (active) {
            setSnapshot(data);
            setCurrentPromptIndex(0);
          }
        })
        .catch(() => {
          // Keep the last good snapshot visible during transient polling failures.
        });
    }, 5000);

    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, [user?.id, snapshot?.adapterStatus?.status, snapshot?.trainingActivity?.status]);

  const currentPrompt = snapshot?.promptBatch[currentPromptIndex] || null;

  const pipeline = useMemo(() => {
    if (!snapshot) {
      return [];
    }
    return snapshot.pipeline || [];
  }, [snapshot]);

  async function submitRecording(audioBlob) {
    if (!snapshot || !currentPrompt || submitStatus === "reviewing") {
      return false;
    }

    setSubmitStatus("reviewing");
    setError("");

    try {
      await uploadEnrollmentRecording({
        userId: user.id,
        sessionId: snapshot.session.id,
        prompt: currentPrompt,
        file: audioBlob,
      });
      const nextSnapshot = await loadDashboardSnapshot(user.id);
      setSnapshot(nextSnapshot);
      setCurrentPromptIndex(0);
      setSubmitStatus("done");
      return true;
    } catch (err) {
      setError(err.message || "Could not submit this recording.");
      setSubmitStatus("error");
      return false;
    }
  }

  function resetSubmitStatus() {
    setSubmitStatus("idle");
  }

  return {
    snapshot,
    currentPrompt,
    currentPromptIndex,
    promptCount: snapshot?.promptBatch.length || 0,
    pipeline,
    submitStatus,
    error,
    submitRecording,
    resetSubmitStatus,
  };
}

function shouldPollTraining(snapshot) {
  if (!snapshot) {
    return false;
  }
  return ["queued", "training"].includes(snapshot.trainingActivity?.status)
    || ["queued", "training"].includes(snapshot.adapterStatus?.status);
}
