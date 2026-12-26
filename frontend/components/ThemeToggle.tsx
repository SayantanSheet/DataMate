"use client";

import { Moon, Sun } from "lucide-react";
import { toggleTheme, useDark } from "@/lib/theme";
import { Button } from "./ui";

export function ThemeToggle() {
  const dark = useDark();
  const label = dark ? "Switch to light mode" : "Switch to dark mode";
  return (
    <Button look="quiet" square aria-label={label} title={label} onClick={toggleTheme} data-testid="theme">
      {dark ? <Sun size={17} aria-hidden /> : <Moon size={17} aria-hidden />}
    </Button>
  );
}
