export const rejectionReasonLabels = {
  too_short: "Too short",
  too_much_silence: "Too much silence",
  clipping_or_distortion: "Clipping or distortion",
  low_speech_content: "Low speech content",
  incomplete_read: "Incomplete read",
  poor_prompt_match: "Poor prompt match",
};

export const rejectionReasonHelp = {
  too_short: "Try reading the whole prompt at a natural pace.",
  too_much_silence: "Start speaking a little sooner and stop soon after the prompt is done.",
  clipping_or_distortion: "Move the microphone a little farther away and avoid shouting.",
  low_speech_content: "Make sure your voice is clear and the room is quiet enough.",
  incomplete_read: "Read every word in the prompt before stopping.",
  poor_prompt_match: "Read the prompt exactly as written so the clip can teach the right phrase.",
};
