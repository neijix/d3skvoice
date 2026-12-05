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
| Windows (x64) | `d3skvoice-<version>-windows-x86_64-setup.exe` |
| Linux (x86_64 only) | `d3skvoice-<version>-linux-x86_64.tar.gz` |
| macOS | `d3skvoice-<version>-macos-all.pkg` |

- **Windows**: run the setup. Its pages ask for the install folder, the ports, the settings
  folder, start at login and start now. Silent: `setup.exe /S /D=<folder>` (add `/R` to start the
  app again after an update). Remove it from Apps & features; it asks before it deletes your data
  or settings, and keeps both when you decline.
- **Linux**: unpack the tar, then run `./setup.sh install <folder>` (`--start`, `--autostart`,
  `--port`, `--engine-port` and `--config` are optional). `./setup.sh uninstall <folder>` keeps
  your data unless you add `--delete-data` or `--delete-settings`.
- **macOS**: open the `.pkg`; it puts a setup folder beside it and opens Terminal on it.

The setup does not download the speech model (about 1.6 GB). The app downloads it the first time
it starts, and its page shows each step and the progress. Dictation works when the download ends.

An install made by an earlier release (its Windows installer, its Debian package or the Python
wizard) is not updated. Uninstall it and reinstall with the files above; copy its `data/` folder
by hand to keep your history.

## Update

The Update button in the page looks for a newer release here and installs it in the folder the
program already lives in, keeping your data and settings. On Windows and Linux it runs the new
version's setup and shows each step in the page. No GitHub account or sign-in is needed.
Every release carries `SHA256SUMS` and `SHA256SUMS.sig`; the app verifies the signature against the
public key built into it before it installs anything.

## License and security

Free to use and redistribute unmodified. All rights reserved. This repository holds no source
code. See [LICENSE](LICENSE) and [SECURITY.md](SECURITY.md).
