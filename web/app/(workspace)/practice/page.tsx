"use client";
import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Setup } from "./setup";
import { Interview } from "./interview";
import type { Session } from "./types";

function Practice() {
  const id = useSearchParams().get("session");
  const router = useRouter();
  const [initial, setInitial] = useState<Session>();
  if (id)
    return (
      <Interview
        key={id}
        id={id}
        initial={initial?.session_id === id ? initial : undefined}
      />
    );
  return (
    <Setup
      onStart={(session) => {
        setInitial(session);
        router.replace(
          "/practice?session=" + encodeURIComponent(session.session_id),
        );
      }}
    />
  );
}

export default function PracticePage() {
  return (
    <Suspense fallback={<p>Đang tải buổi luyện tập…</p>}>
      <Practice />
    </Suspense>
  );
}
