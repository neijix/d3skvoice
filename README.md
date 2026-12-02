# D3SKVOICE

Local speech-to-text for macOS and Windows, built on whisper.cpp (`large-v3-turbo`: Metal on
macOS; Vulkan, CUDA or CPU on Windows). Tap a global key (Right Option by default), speak French
(Quebec) and English mixed, tap again, and the text is typed into the active app; or hold the key
for push-to-talk. Everything runs on your computer and nothing leaves it.

## Install

Take the file for your system from the
[releases page](https://github.com/neijix/d3skvoice/releases/latest).

| System | File |
|---|---|
| Linux | `d3skvoice-<version>-linux-all.deb` |
| macOS | `d3skvoice-<version>-macos-all.pkg` |
| Windows (x64) | `d3skvoice-<version>-windows-x86_64-setup.exe` |

- **Linux**: `sudo apt install ./d3skvoice-<version>-linux-all.deb`, then run `d3skvoice-setup`.
- **macOS**: open the `.pkg`; it unpacks a setup folder beside it and opens Terminal on it.
- **Windows**: run the `.exe`; it unpacks a setup folder beside it and opens the wizard.

The wizard asks where to install, where to keep your vocabulary and replacements, the port, whether
to start at login and whether to start now. The speech model (about 1.6 GB) is downloaded at install
time. To remove the program, run the same setup with `--uninstall --dir <folder>`.

## Update

The Update button in the page looks for a newer release here, downloads it and installs it in the
folder the program already lives in, keeping your settings. No GitHub account or sign-in is needed.
Every release carries `SHA256SUMS` and `SHA256SUMS.sig`; the app verifies the signature against the
public key built into it before it installs anything.

## License and security

Free to use and redistribute unmodified. All rights reserved. This repository holds no source
code. See [LICENSE](LICENSE) and [SECURITY.md](SECURITY.md).
