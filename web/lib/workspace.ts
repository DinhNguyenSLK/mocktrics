import { createContext, useContext } from "react";
import type { User, Catalog } from "./api";
export type Goal = {
  target_role: "backend" | "frontend";
  target_level: "intern" | "junior" | null;
};
export type Workspace = { user: User; catalog: Catalog; goal: Goal | null };
export const Context = createContext<
  (Workspace & { setGoal: (goal: Goal | null) => void }) | null
>(null);
export function useWorkspace() {
  return useContext(Context)!;
}

export function usePracticeGoal() {
  const { goal } = useWorkspace();
  if (!goal?.target_level) throw new Error("Missing candidate practice goal");
  return { target_role: goal.target_role, target_level: goal.target_level };
}
