import { create } from "zustand";

export type SheetName = "settings" | "status" | "intro" | "goal" | "show" | "help" | null;

interface UiState {
  sheet: SheetName;
  showText: string | null;
  showSpoken: boolean;
  partnerView: boolean;
  devOpen: boolean;
  confetti: number;
  enrolling: boolean;
  open: (sheet: SheetName) => void;
  close: () => void;
  show: (text: string, spoken: boolean) => void;
  set: (p: Partial<UiState>) => void;
}

export const useUi = create<UiState>()((set) => ({
  sheet: null,
  showText: null,
  showSpoken: true,
  partnerView: false,
  devOpen: false,
  confetti: 0,
  enrolling: false,
  open: (sheet) => set({ sheet }),
  close: () => set({ sheet: null }),
  show: (text, spoken) => set({ sheet: "show", showText: text, showSpoken: spoken }),
  set: (p) => set(p),
}));
