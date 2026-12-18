# Rule 03 — Anti-Slop UI & Design System Enforcement

All frontend code under `apps/web/src/` MUST comply with `docs/blueprint/09-ux-ia-and-design-system.md` and pass `python scripts/check_design_system.py`:

1. **Palette ("Industrial Slate & Precision Amber"):** Use only semantic CSS variables from `apps/web/src/styles/tokens.css` and mapped Tailwind classes. No arbitrary hex literals (`bg-[#...]`, `text-[#...]`) outside `tokens.css`.
2. **No SaaS Gradient Slop:** `linear-gradient`, `bg-gradient-*`, and purple/violet/indigo hexes (`#7c3aed`, `#8b5cf6`, `#6366f1`) are banned.
3. **No Emoji UI Icons:** Zero Unicode pictographic emojis in JSX/TSX/strings. Use `lucide-react` exclusively (`strokeWidth={1.75}`).
4. **No Glassmorphism or Nested Cards:** No `backdrop-filter: blur` outside modal backdrops; max 1 card border elevation level.
5. **No Lorem or Fake Metrics:** No `lorem`, `ipsum`, `TODO_COPY`, `John Doe`, or hardcoded KPI numbers.
6. **Self-Hosted Offline Fonts:** Only self-hosted `Inter` and `JetBrains Mono` WOFF2 in `apps/web/public/fonts/` (zero Google Fonts requests).
7. **Spatial Rhythm & 8 States:** Approved 4px spacing scale tokens only; components handle all 8 states (Empty, Loading, Partial, Error, Permission-Denied, Offline, Conflict 409, Success) with WCAG 2.2 AA accessibility.
