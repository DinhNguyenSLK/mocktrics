import { createContext, useContext } from "react";
import type { User, Catalog } from "./api";
export const Context = createContext<{ user: User; catalog: Catalog } | null>(
  null,
);
export function useWorkspace() {
  return useContext(Context)!;
}
