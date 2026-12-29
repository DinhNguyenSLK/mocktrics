import { useEffect, useState } from "react";
import { message } from "@/lib/api";
import type { Feedback } from "./types";

export async function loadFeedback(
  id: string,
  source?: Feedback["source"],
): Promise<Feedback | null> {
  const query = source ? "?source=" + source : "";
  const response = await fetch("/api/practice/" + id + "/feedback" + query, {
    cache: "no-store",
  });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("Chưa thể tải kết quả luyện tập.");
  return response.json();
}
export function useFeedback(id: string) {
  const [result, setResult] = useState<Feedback | null>();
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    loadFeedback(id)
      .then((value) => {
        if (active) setResult(value);
      })
      .catch((err) => {
        if (active) setError(message(err));
      });
    return () => {
      active = false;
    };
  }, [id]);

  return { result, setResult, error, setError };
}
