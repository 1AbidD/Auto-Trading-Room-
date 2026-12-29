---
name: HFM Trading Desk
description: Midnight Enamel Route Console for real-time local HFM MT5 monitoring and TradingAgents execution
colors:
  midnight-enamel: "#0C1423"
  midnight-deep: "#09101C"
  slate-enamel: "#131F35"
  slate-raised: "#1A2945"
  route-band: "#0F1A2E"
  hairline-border: "#273C60"
  structural-border: "#5475AB"
  porcelain-ink: "#F4F7FB"
  ice-slate: "#A8BAD6"
  cobalt-signal: "#5C9AFF"
  cobalt-label: "#8BB9FF"
  cobalt-ink: "#061020"
  cobalt-wash: "#192E54"
  emerald-buy: "#42D48A"
  emerald-label: "#5AE09B"
  emerald-wash: "#142F35"
  amber-hold: "#F2BA56"
  amber-label: "#F7C86E"
  amber-wash: "#302A25"
  scarlet-halt: "#FF8591"
  scarlet-label: "#FFA3AC"
  scarlet-wash: "#321C2A"
typography:
  display:
    fontFamily: "Red Hat Mono, ui-monospace, monospace"
    fontSize: "2rem"
    fontWeight: 700
    lineHeight: 1.08
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "1.2rem"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.015em"
  title:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 700
    lineHeight: 1.4
  body:
    fontFamily: "Barlow, system-ui, sans-serif"
    fontSize: "0.90625rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Red Hat Mono, ui-monospace, monospace"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.35
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
spacing:
  xs: "6px"
  sm: "10px"
  md: "16px"
  lg: "20px"
components:
  button-primary:
    backgroundColor: "{colors.cobalt-signal}"
    textColor: "{colors.cobalt-ink}"
    rounded: "{rounded.sm}"
    padding: "6px 13px"
  button-secondary:
    backgroundColor: "{colors.slate-raised}"
    textColor: "{colors.porcelain-ink}"
    rounded: "{rounded.sm}"
    padding: "6px 13px"
  button-amber:
    backgroundColor: "{colors.amber-wash}"
    textColor: "{colors.amber-label}"
    rounded: "{rounded.sm}"
    padding: "6px 13px"
  button-danger:
    backgroundColor: "{colors.scarlet-wash}"
    textColor: "{colors.scarlet-label}"
    rounded: "{rounded.sm}"
    padding: "6px 13px"
  module-card:
    backgroundColor: "{colors.slate-enamel}"
    textColor: "{colors.porcelain-ink}"
    rounded: "{rounded.md}"
    padding: "14px 16px"
---

# Design System: HFM Trading Desk

## Overview

**Creative North Star: "The Midnight Enamel Route Console"**

HFM Trading Desk is a night-shift operational console built for multi-hour dim-room monitoring of live HFM MetaTrader 5 positions and locally trained trading models. Inspired by midnight-blue enamel metropolitan transit diagrams, the system treats a 5-stage multi-agent decision pipeline as a scannable schematic route above a calm, high-contrast three-column workstation.

The interface rejects glowing neon dark-mode clichés, glassmorphism blur, decorative emoji, and identical KPI card walls. Depth is created strictly through stepped enamel surfaces, crisp 1px borders, and disciplined semantic color that activates only when live trading data or system state demands attention.

**Key Characteristics:**
- Deep midnight-blue enamel surfaces tuned for prolonged dark-room readability with verified WCAG AA contrast across every pairing.
- Single-row desktop command bar paired with a full-width 5-station horizontal schematic pipeline route.
- Tabular numeric alignment across all live Bid/Ask quotes, spreads, RSI bars, SL/TP levels, and SQLite ledger rows.
- Three distinct responsive states (desktop 3-column, tablet 2-column, mobile single-column with pinned bottom navigation).

## Colors

The palette pairs three stepped midnight-enamel neutral grounds with cobalt for active navigation/primary actions and three high-contrast semantic signal inks reserved exclusively for live market and risk states.

### Primary
- **Cobalt Signal** (`colors.cobalt-signal`, `#5C9AFF`): Primary action fills ("Jalankan Analisis"), focus rings, and active conduit progression. Paired with dark **Cobalt Ink** (`#061020`) for 6.82:1 text contrast.
- **Cobalt Label & Wash** (`#8BB9FF` on `#192E54`): Active tab state, active timeframe border, and selected navigation markers (6.72:1 contrast).

### Semantic Signals
- **Emerald Buy** (`#42D48A` / `#5AE09B` on `#142F35`): Strictly reserved for `BUY` verdicts, positive P/L, approved risk gates, active HFM LIVE status, and zero-blocker confirmations (8.45:1+ contrast).
- **Amber Hold** (`#F2BA56` / `#F7C86E` on `#302A25`): Reserved for `HOLD` verdicts, `AUTO_DEMO` mode badges, guarded DEMO execution actions, and non-fatal notices (9.06:1+ contrast).
- **Scarlet Halt** (`#FF8591` / `#FFA3AC` on `#321C2A`): Reserved for `HALT` controls, `SELL` verdicts, stop-loss levels, overbought RSI (`>= 70`), and error states (7.07:1+ contrast).

### Neutral
- **Midnight Enamel & Deep** (`#0C1423`, `#09101C`): Primary page canvas and recessed progress tracks/table headers.
- **Slate Enamel & Raised** (`#131F35`, `#1A2945`): Primary operational panels, sticky command header, secondary buttons, and hover states.
- **Hairline & Structural Borders** (`#273C60`, `#5475AB`): Quiet structural dividers and WCAG 1.4.11 compliant (>= 3.5:1) interactive control boundaries.
- **Porcelain Ink & Ice Slate** (`#F4F7FB`, `#A8BAD6`): Primary text (15.33:1+) and secondary metadata labels (8.36:1+).

**The Signal-Only Color Rule.** Semantic emerald, amber, and scarlet never decorate neutral chrome. If a panel or badge carries color, it reports a live trading state.

## Typography

**Body & UI Font:** Barlow (fallback: system-ui, -apple-system, sans-serif)
**Numeric & Telemetry Font:** Red Hat Mono (fallback: ui-monospace, SFMono-Regular, monospace)

**Character:** Barlow provides compact European wayfinding clarity for Indonesian controls and dense multi-agent prose, while Red Hat Mono enforces strict `tabular-nums` alignment so live 2-second price ticks never jitter horizontally.

### Hierarchy
- **Display Price** (700, 2rem, 1.08 line-height, -0.025em): Live HFM Bid price readout in the Market column.
- **Headline** (700, 1.2rem, 1.25 line-height): Application wordmark (`<h1>`) and modal titles.
- **Title** (700, 0.875rem, 1.4 line-height): Panel headings (`<h3>`) and 5-station route labels.
- **Body** (400, 0.90625rem, 1.55 line-height, max 72ch): TradingAgents thesis summaries, Bull/Bear arguments, and risk notes.
- **Label / Telemetry** (600, 0.75rem, 1.35 line-height): Status tags, timeframe RSI values, indicator key-value rows, and ledger columns.

**The Tabular Stability Rule.** Every live price, RSI reading, spread, balance, and order level formats with fixed decimal precision inside `font-variant-numeric: tabular-nums`.

## Layout

- **Desktop (`>= 1180px`):** Single-row sticky command header -> full-width 5-station schematic route bar -> asymmetric 3-column operational desk (`308px` live feed & 7-TF RSI | flexible `minmax(0, 1fr)` verdict & agent debate | `348px` MT5 DEMO account, execution ticket & open positions).
- **Tablet (`720px - 1179px`):** 2-column grid pairing Live HFM Feed and MT5 DEMO Account/Positions side-by-side above a full-width Verdict & Debate section.
- **Mobile (`< 720px`):** Static top command bar (preventing tall sticky chrome from stealing viewport), single-column flow, horizontally scrollable route rail, `>= 44px` tap targets on all interactive controls, and a pinned 3-tab bottom navigation bar with reserved bottom padding and safe-area inset.

## Elevation & Depth

Surfaces sit flat by default using tonal stepping (`#09101C` -> `#0C1423` -> `#131F35` -> `#1A2945`) and 1px hairline borders rather than drop shadows. Only modal dialogs (`settingsModal`) cast a structural shadow (`0 20px 50px rgba(0, 0, 0, 0.55)`) over a dark scrim (`rgba(5, 9, 18, 0.8)`) to separate focus cleanly.

**The Matte Enamel Rule.** Zero backdrop blur, zero outer neon glow, and zero card drop shadows in the main workspace.

## Shapes

Sharp architectural radii establish control hierarchy without pill clutter: `4px` (`sm`) for buttons, selects, inputs, timeframe rows, and status tags; `6px` (`md`) for workspace modules and alert banners; `8px` (`lg`) exclusively for elevated modal dialogs; circular (`50%`) strictly for the 5 schematic route station nodes and 7px live status dots.

## Components

### Buttons
- **Shape:** Crisp rectangular (`4px`), minimum `36px` height on desktop and `44px` on mobile, with base-layer `cursor: pointer`.
- **Primary:** Cobalt Signal fill (`#5C9AFF`) with Cobalt Ink text (`#061020`) for "Jalankan Analisis" and "Simpan Konfigurasi".
- **Amber / Guarded Action:** Amber Wash (`#302A25`) with Amber border and text for "Eksekusi DEMO" and "Resume HALT".
- **Danger:** Scarlet Wash (`#321C2A`) with Scarlet border and text for "HALT".
- **Focus & Motion:** High-contrast 2px cobalt `:focus-visible` outline with 2px offset; 150ms hover/active transitions disabled automatically under `prefers-reduced-motion: reduce`.

### 5-Station Schematic Route Bar (Signature Component)
Five porcelain-ringed circular nodes linked by a continuous horizontal conduit line mapping `Market Analyst` -> `Bull vs Bear` -> `Trader Proposal` -> `Risk Veto Gate` -> `Portfolio Final`. Each node dynamically changes ring and status color (`buy`, `sell`, `hold`, `focus`, `loading`) as an analysis runs.

### Interactive Multi-Timeframe RSI Rows
Seven native `<button aria-pressed>` rows (`M1` through `D1`) combining timeframe code, proportional 0-100 horizontal progress bar (turning emerald when selected or scarlet at `>= 70`), and fixed-decimal RSI readout.

## Do's and Don'ts

### Do:
- **Do** keep live HFM Bid/Ask/Spread, 7-TF RSI, active AI verdict, open MT5 positions, and the HALT button visible in the first desktop viewport.
- **Do** pair every color state with explicit text (never convey BUY/SELL/error by color alone).
- **Do** verify every new color pair with `contrast-check.py` to guarantee `>= 4.5:1` for text and `>= 3.0:1` for interactive edges.

### Don't:
- **Don't** add decorative emoji, em dashes (`—`), neon box-shadow glow, glassmorphism blur, or looping pulse animations.
- **Don't** display invented positions, placeholder PnL, or fake performance metrics when MT5 or backtests return empty data.
- **Don't** leave `id` targets inside containers overwritten by `innerHTML` updates.
