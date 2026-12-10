"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";
import {
  DEMO_POLICY_PRESETS,
  DEMO_USER_EMAIL,
  DEMO_USER_ID,
  DEMO_USER_NAME,
} from "@/lib/constants";

export interface PolicyWorkspaceState {
  userId: string;
  policyId: string;
  holderName: string;
  holderEmail: string;
}

interface PolicyContextValue extends PolicyWorkspaceState {
  setWorkspace: (next: Partial<PolicyWorkspaceState>) => void;
  resetToDemoSeed: () => void;
}

const DEFAULT_STATE: PolicyWorkspaceState = {
  userId: DEMO_USER_ID,
  policyId: DEMO_POLICY_PRESETS[0].policyId,
  holderName: DEMO_USER_NAME,
  holderEmail: DEMO_USER_EMAIL,
};

const STORAGE_KEY = "vericlaim-workspace-v1";

const PolicyContext = createContext<PolicyContextValue>({
  ...DEFAULT_STATE,
  setWorkspace: () => {},
  resetToDemoSeed: () => {},
});

export function PolicyContextProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const [state, setState] = useState<PolicyWorkspaceState>(DEFAULT_STATE);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw) as Partial<PolicyWorkspaceState>;
      setState((prev) => ({
        userId: typeof parsed.userId === "string" ? parsed.userId : prev.userId,
        policyId:
          typeof parsed.policyId === "string" ? parsed.policyId : prev.policyId,
        holderName:
          typeof parsed.holderName === "string"
            ? parsed.holderName
            : prev.holderName,
        holderEmail:
          typeof parsed.holderEmail === "string"
            ? parsed.holderEmail
            : prev.holderEmail,
      }));
    } catch {
      // Ignore invalid local storage state
    }
  }, []);

  const setWorkspace = useCallback((next: Partial<PolicyWorkspaceState>) => {
    setState((prev) => {
      const updated = { ...prev, ...next };
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
      } catch {
        // Ignore storage errors
      }
      return updated;
    });
  }, []);

  const resetToDemoSeed = useCallback(() => {
    setState(DEFAULT_STATE);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(DEFAULT_STATE));
    } catch {
      // Ignore storage errors
    }
  }, []);

  return (
    <PolicyContext.Provider value={{ ...state, setWorkspace, resetToDemoSeed }}>
      {children}
    </PolicyContext.Provider>
  );
}

export function usePolicyContext() {
  return useContext(PolicyContext);
}
