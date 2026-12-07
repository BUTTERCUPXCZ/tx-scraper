import { useState } from "react";

const KEY = "txds.reviewerName";

/** The reviewer's name, remembered in this machine's webview storage so the dialogs can prefill it. Not a login. */
export function useReviewerName(): [string, (name: string) => void] {
  const [name, setName] = useState(() => localStorage.getItem(KEY) ?? "");
  const remember = (value: string) => {
    setName(value);
    if (value.trim()) localStorage.setItem(KEY, value.trim());
  };
  return [name, remember];
}
