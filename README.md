# AviatorPilot ZeroG

Official ZeroG module repository for Stratosphere themes and the standalone Stratosphere Ford / Lincoln controller on StarPilot `testing`.

## Add in Galaxy

While parked, open **Galaxy -> ZeroG Store -> Sources**, choose **GitHub**, and enter:

```text
DuskyProjects/main
```

Review the repository owner, exact version, and changed files before installing any package.

## Modules

| Module | Kind | Summary |
| --- | --- | --- |
| [Stratosphere StarBoard](modules/stratosphere-starboard) | StarBoard Theme | Three Stratosphere styles (`Stratosphere Night`, `Stratosphere Storm`, `Stratosphere Emerald`) for Galaxy accent color, onroad panels, road colors, and widgets. Mix and prioritize under **Settings -> ZeroG**. |
| [Stratosphere Emblem](modules/stratosphere-emblem) | Theme + Sticker | `Stratosphere Night` onroad colors paired with the `768x256` winged-comma emblem sticker and built-in **Show sticker** toggle. |
| [Stratosphere Ford & Lincoln](modules/stratosphere-ford) | Experimental Port | Lightweight standalone Stratosphere lateral and longitudinal controller with native 100 Hz CD6 Panda safety (`ford_stratosphere.h`) and signed AGNOS Panda firmware receipts for C3, C3 paired, C3X, and C4. Adds `LINCOLN_AVIATOR_MK2` and `LINCOLN_NAVIGATOR_MK4`, preserves stock `BluePilot Curvature`, `BluePilot Angle`, and `StarPilot Controller` (including StarPilot's original defaults), and adds **Stratosphere** as an opt-in 4th choice under **Galaxy -> Ford Controller**. |
| [Stratosphere Complete System](modules/stratosphere-system) | Experimental System | Full Stratosphere experience on StarPilot `testing` (`system: true`, catalog format 5): combines everything in `stratosphere-ford` (standalone lat + long + native 100 Hz CD6 Panda safety + signed AGNOS Panda firmware receipts) with the full Stratosphere C4 Umbra Home, C3X Nightfall, 41 re-paletted Umbra skin PNGs, winged-comma logo, and Stratosphere onroad widget chrome. Requires at least 6 GB free on `/data` to build. |

## Enabling Stratosphere on Ford / Lincoln

1. Install **Stratosphere Ford & Lincoln** in **Galaxy -> ZeroG Store** while parked (builds and verifies the Panda firmware on-device and restarts).
2. While parked, open **Galaxy -> Ford Controller** and select **Stratosphere** (leaving `BluePilot Curvature`, `BluePilot Angle`, or `StarPilot Controller` selected keeps pure stock StarPilot lateral, longitudinal, and 20 Hz safety).
3. Optional tuning toggles live under **Galaxy -> Settings -> ZeroG -> Stratosphere Ford & Lincoln** (`CD6 100 Hz steering`, `Ford ICE non-WOT shift envelope`, `Ford EV regen-first braking`, `Zero-brake manual turn coast`, `Bounded steering AutoTune`, and `Steering gain trim`).

## Recovery & Uninstall

- **Themes (`stratosphere-starboard` / `stratosphere-emblem`):** Disable or uninstall in **Galaxy -> ZeroG Store -> Installed** while parked to restore stock colors immediately.
- **Experimental Port / System (`stratosphere-ford` / `stratosphere-system`):** While parked, switch **Ford Controller** back to **StarPilot Controller** or **BluePilot Angle**, switch **Vehicle Settings** back to **Auto**, disable or uninstall the module in **ZeroG Store**, and restart to restore stock StarPilot and stock Panda firmware. If startup is ever interrupted, use **Safe Mode -> Disable & reboot** to return cleanly to stock StarPilot.

## Upstream Contributions

Shared cross-brand improvements (lane centering, curve speed learning, EnhancedStop, Encouragement, and Comma 4 `locationd` recovery) are submitted directly as upstream pull requests to `StarPilotHQ/StarPilot`, `commaai/openpilot`, `commaai/opendbc`, and `BluePilotDev/bluepilot-lateral` per StarPilot's ZeroG guidelines.
