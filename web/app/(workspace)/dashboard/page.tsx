"use client";
import { redirect } from "next/navigation";
import { useWorkspace } from "@/lib/workspace";
import { CandidateDashboard } from "./candidate-dashboard";

export default function Dashboard() {
  const { user } = useWorkspace();
  if (user.role === "admin") redirect("/admin/operations");
  return <CandidateDashboard />;
}
