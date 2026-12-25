# XiphLoad

A Windows download manager built with Python, PySide6 and HTTPX. Add an HTTP or HTTPS link, choose a destination and start now or queue it. XiphLoad can split files into byte ranges when the server supports it and fall back to a single stream when needed.

- Pause, resume, search and filter downloads, set concurrency and speed limits, and inspect segment progress.
- Use the optional Chromium extension to send links and supported media to the desktop app.
- Extract supported media with yt-dlp and merge streams with FFmpeg. Download only content you have permission to save.
- Inspect file hashes and request a local Windows Defender scan when available. A scan cannot establish that a file is safe.

## Run from source

Use Windows, Python 3.13 and PowerShell. From the repository root run

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Closing the main window can leave the app running in the notification area. Use the tray menu to quit completely.

## Browser extension

Open the extensions manager in a Chromium browser, enable developer mode, choose **Load unpacked** and select the `browser_extension` directory. Start the desktop app and check for **Connected**. You can disable automatic interception in the popup and continue using manual link sharing.

The app receives links on 127.0.0.1 port 47391. The browser may cancel its download once the desktop app accepts the request. Confirm the transfer in the desktop dialog. Cancelling that dialog may require starting the download again.

## Test and build

Use Node.js 24 for the extension tests. The Windows workflow builds the portable EXE with pinned dependencies.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m pytest -q
node --test tests/extension.test.cjs
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm XiphLoad.spec
```

The local build at `dist/XiphLoad.exe` is unsigned. Windows may block it. Keep Windows security protections enabled.

## Uninstall

Quit from the tray, remove the extension using the browser's extensions manager and delete the portable app or checkout. If you no longer need history and settings, remove the `.idm_downloader` folder under your home directory. Downloaded files remain in the destinations you chose.

## Code signing policy

**Status: pending.** No SignPath sponsorship or trusted release is claimed. The planned attribution after acceptance is “Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).”

- Authors are repository maintainers with write access. Reviewers are maintainers responsible for reviewing outside changes, including dependencies and workflows.
- Signing approvers are repository owners explicitly assigned to the SignPath approval group. Every signing request requires manual approval and a verified build from the main branch.
- Contributors with signing or repository write access must use multi-factor authentication. No signing keys are stored in this repository.

See the [signing setup](signpath/README.md), [privacy policy](PRIVACY.md) and [security reporting instructions](SECURITY.md).

## License

XiphLoad source is distributed under the [MIT license](LICENSE). Dependencies have their own terms. See [third-party notices](LICENSES.html).
