# AviatorPilot ZeroG

Official ZeroG module repository for AviatorPilot themes and Ford / Lincoln vehicle support on StarPilot `testing`.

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
| [AviatorPilot Ford & Lincoln](modules/aviator-ford) | Experimental Port | Adds `LINCOLN_AVIATOR_MK2` and `LINCOLN_NAVIGATOR_MK4`, brings the unified Stratosphere steering controller (`20 Hz`, stock StarPilot Panda firmware with no board reflash), natural Ford ICE non-WOT acceleration envelope, set-speed PID hold, Mach-E/Lightning regen-first braking, zero-brake manual turn coast, and Nexteer EPS health protection across 15 Ford & Lincoln models. |

## Recovery & Uninstall

- **Themes (`stratosphere-starboard` / `stratosphere-emblem`):** Disable or uninstall in **Galaxy -> ZeroG Store -> Installed** while parked to restore stock colors immediately.
- **Experimental Port (`aviator-ford`):** Switch **Vehicle Settings** back to **Auto**, disable or uninstall `aviator-ford` in **ZeroG Store** while parked, and restart. If startup is ever interrupted, use **Safe Mode -> Disable & reboot** to return cleanly to stock StarPilot.

## Upstream Contributions

Shared cross-brand improvements (lane centering, curve speed learning, EnhancedStop, Encouragement, and Comma 4 `locationd` recovery) are submitted directly as upstream pull requests to `StarPilotHQ/StarPilot`, `commaai/openpilot`, `commaai/opendbc`, and `BluePilotDev/bluepilot-lateral` per StarPilot's ZeroG guidelines.
