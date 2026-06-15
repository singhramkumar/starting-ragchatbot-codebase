# Frontend Changes — Dark/Light Theme Toggle

Adds a user-controllable theme toggle (dark ↔ light) to the Course Materials Assistant frontend. The implementation uses CSS custom properties driven by a `data-theme` attribute on `<html>`, with the user's choice persisted to `localStorage`.

## Files changed

- `frontend/index.html`
- `frontend/style.css`
- `frontend/script.js`

## 1. `frontend/index.html`

- Added a `<button id="themeToggle" class="theme-toggle">` immediately inside `<body>`, before `.container`. Placing it outside the main flex container lets it sit as a fixed top-right control independent of the layout.
- The button contains two inline SVGs:
  - `.theme-icon-sun` — sun icon, shown when the active theme is **light** (clicking it switches to dark).
  - `.theme-icon-moon` — moon icon, shown when the active theme is **dark** (clicking it switches to light).
- Accessibility attributes:
  - `type="button"` so it never submits a form.
  - `aria-label` (kept in sync from JS) describes the action that will happen on click.
  - `aria-pressed` reflects whether light mode is currently active.
  - SVGs are marked `aria-hidden="true"` since the label provides the accessible name.
- Bumped the `style.css` and `script.js` cache-busting query string from `?v=10` to `?v=11`.

## 2. `frontend/style.css`

### CSS variables — two themes

- The existing `:root` block is now explicitly the **dark theme** (default). A new `--code-bg` variable was added so inline/code-block backgrounds can re-theme.
- Added `[data-theme="light"]` with a full set of overrides:
  - `--background: #f8fafc`, `--surface: #ffffff`, `--surface-hover: #e2e8f0`
  - `--text-primary: #0f172a`, `--text-secondary: #475569`
  - `--border-color: #cbd5e1`
  - `--assistant-message: #e2e8f0` (light grey bubble vs. the dark grey used in dark mode)
  - `--code-bg: rgba(15, 23, 42, 0.06)` for readable code blocks on light surfaces
  - `--welcome-bg: #dbeafe`, `--welcome-border: #2563eb`
  - Primary blue (`#2563eb`) is intentionally kept across both themes to preserve brand identity and contrast against either background.
- Contrast: dark text (`#0f172a`) on light backgrounds (`#f8fafc` / `#ffffff`) and light text (`#f1f5f9`) on dark backgrounds both clear WCAG AA for body text.

### Smooth transitions

- Added `transition: background-color 0.3s ease, color 0.3s ease;` to `body`.
- Added a shared transition rule for surfaces and interactive elements (`.sidebar`, `.chat-main`, `.chat-container`, `.chat-messages`, `.chat-input-container`, `.message-content`, `.stat-item`, `.suggested-item`, `#chatInput`, `.theme-toggle`) so theme swaps animate smoothly across background, color, border, and shadow.

### Code-block theming

- `.message-content code` and `.message-content pre` now reference `var(--code-bg)` instead of the hard-coded `rgba(0, 0, 0, 0.2)`, which was nearly invisible on light backgrounds.

### Theme toggle button styles

- `.theme-toggle` is `position: fixed` at `top: 1.25rem; right: 1.25rem;` with `z-index: 100` so it stays in the top-right above all content.
- 44×44 circular pill (≥44px touch target), themed `background`, `color`, and `border-color` so it matches whichever theme is active.
- Hover: lifts 1px, swaps to `--surface-hover`, and recolors the border/icon to the primary blue.
- `:focus-visible`: 3px focus ring using `--focus-ring` plus a primary-blue border — fully keyboard-navigable.
- Both icons are absolutely positioned inside the button and cross-fade with an opacity + rotate/scale transition (300–400 ms). The active-theme icon is visible; the other is rotated and scaled down to 0 opacity.
- Mobile (`max-width: 768px`): toggle shrinks to 40×40 and moves to `top: 0.75rem; right: 0.75rem;` to avoid crowding the sidebar.

## 3. `frontend/script.js`

### Theme state management

- Added constants `THEME_STORAGE_KEY = 'rag-chatbot-theme'`, `THEME_DARK`, `THEME_LIGHT`.
- `applyStoredTheme()` runs at script load (before `DOMContentLoaded`) so the saved theme is applied to `<html>` before the page paints — prevents a flash of the wrong theme on reload.
- `getCurrentTheme()` reads the `data-theme` attribute from `<html>`.
- `setTheme(theme, { persist })` sets `data-theme`, optionally writes to `localStorage`, and updates the toggle's `aria-pressed`/`aria-label`. `localStorage` access is wrapped in try/catch so private-mode browsers don't break.
- `updateToggleA11y(theme)` swaps `aria-label` between "Switch to light theme" and "Switch to dark theme" and keeps `aria-pressed` accurate.
- `toggleTheme()` flips between dark and light and persists.

### Wiring

- Added `themeToggle` to the DOM-element list; bound `click` → `toggleTheme` in `setupEventListeners()`. Keyboard activation (Enter / Space) is handled natively by `<button>`.
- After elements are looked up on `DOMContentLoaded`, `updateToggleA11y(getCurrentTheme())` syncs the button's a11y state to whatever theme the pre-DOM `applyStoredTheme()` call applied.

## Behavior summary

- **Default**: dark theme (matches the prior look — no visual change for users who don't interact with the toggle).
- **Click / Enter / Space** on the top-right button: toggles to the opposite theme with a 300 ms cross-fade between sun and moon icons and a 300 ms transition of all themed surfaces.
- **Persistence**: choice survives page reloads via `localStorage` under `rag-chatbot-theme`.
- **Accessibility**: focusable, has a descriptive `aria-label` that reflects the next action, `aria-pressed` reflects current state, visible focus ring, ≥44px touch target.
