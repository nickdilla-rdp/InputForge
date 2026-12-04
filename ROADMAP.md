# Roadmap

Stages are goals, not commitments to driver or game compatibility.

- **0.1 — functional foundation**: XInput input monitor, editable profiles, keyboard/mouse output, hold/toggle/turbo, curves, test suite and build pipeline.
- **0.2 — desktop workbench & installation**: Interactive controller diagram, live curve graph, branded installer and versioned preview releases.
- **0.3 — input coverage**: Raw Input and HID adapters; keyboard/mouse as sources; device IDs; PlayStation and Nintendo adapters; multi-device inputs; accessible UI and localization.
- **0.4 — virtual outputs**: evaluate maintained, appropriately licensed, signed virtual-controller APIs. Xbox and PlayStation output backends, clear optional-driver installation and removal. Windows x64/ARM64 testing. No custom kernel driver until security review and signing.
- **0.5 — advanced profiles**: shift layers, chords, macro sequences with cancel/release handling, process-based profile switching, gyro and touchpad.
- **0.6 — usability**: tray mode, profile library, visual controller layout, game-specific compatibility notes.
- **1.0 — release**: reproducible CI, integration and hardware tests, documented support matrix, packaging, code-signing strategy, security and accessibility review.

## Compatibility
Windows 10/11 desktop, x64 first; ARM64 after testing. No promise of support for every controller or game. No anti-cheat evasion, kernel security bypass, or unofficial modified drivers.
