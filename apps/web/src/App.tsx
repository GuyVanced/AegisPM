import { useEffect, useState } from "react";
import { LoginPage } from "./features/auth/LoginPage";
import { applyTheme, getInitialTheme, ThemeMode } from "./shared/theme";

export function App() {
  const [theme, setTheme] = useState<ThemeMode>(() => getInitialTheme());

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  };

  return <LoginPage theme={theme} onToggleTheme={toggleTheme} />;
}
