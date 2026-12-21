import js from "@eslint/js";
import tseslint from "typescript-eslint";
import boundaries from "eslint-plugin-boundaries";
import reactHooks from "eslint-plugin-react-hooks";

export default tseslint.config(
  { ignores: ["dist", "src/api/generated.ts", "node_modules", "playwright-report", "test-results"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    plugins: {
      boundaries,
      "react-hooks": reactHooks,
    },
    settings: {
      "boundaries/elements": [
        { type: "shared", pattern: "src/shared/*" },
        { type: "api", pattern: "src/api/*" },
        { type: "feature", pattern: "src/features/*", capture: ["featureName"] },
        { type: "app", pattern: "src/*.{ts,tsx}" },
      ],
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "boundaries/element-types": [
        "error",
        {
          default: "disallow",
          rules: [
            { from: "shared", allow: ["shared", "api"] },
            { from: "api", allow: ["api"] },
            { from: "feature", allow: ["shared", "api", ["feature", { featureName: "${from.featureName}" }]] },
            { from: "app", allow: ["shared", "api", "feature", "app"] },
          ],
        },
      ],
    },
  }
);
