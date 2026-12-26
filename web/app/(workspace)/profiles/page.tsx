"use client";
import { useState } from "react";
import { ProfileForm } from "@/components/practice-profile";
import { Profile, Results } from "./results";

export default function Profiles() {
  const [result, setResult] = useState<Profile>();
  return (
    <>
      <div className="heading">
        <div>
          <h1>Phân tích JD & CV</h1>
          <p>
            Đối chiếu yêu cầu tuyển dụng với bằng chứng trong CV để chuẩn bị
            phỏng vấn.
          </p>
        </div>
      </div>
      {result ? (
        <Results profile={result} clear={() => setResult(undefined)} />
      ) : (
        <ProfileForm onProfile={setResult} />
      )}
    </>
  );
}
