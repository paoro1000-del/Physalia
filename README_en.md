# Physalia

English | [日本語](README.md)

Physalia is a local toolkit for exploring defensive deception as a way to increase attacker effort and create opportunities for detection and response. It explains selected security measures and prepares synthetic samples for controlled evaluation; it does not deploy generated artifacts or integrate with production authentication or network monitoring services. Effects depend on the attacker and deployment and are not guaranteed. Directory Maze, Encoding Maze, Infinite Stream and Ransomware Decoy Flood are available for isolated testing with an explicit startup option.

## Windows x64 download

1. Select `Physalia-Windows-x64.zip` on the [Releases page](https://github.com/paoro1000-del/Physalia/releases). If it is unavailable, use the source instructions below.
2. Right-click the ZIP, select **Extract All**, then double-click `Physalia.exe`. Keep the `_internal` folder beside it. No Git or Python installation is required.
3. If the browser does not open, use the URL printed in the console. Press Ctrl+C in the console to stop the server. Closing the browser leaves the server running.

Launch the same EXE or its shortcut next time. To update, stop the app and extract the new version into a separate folder. Settings persist in `%LOCALAPPDATA%\Physalia\app_config.json` (initial port 8765, log level INFO), with logs in the adjacent `logs` folder. Save generated files and operator records separately outside the app folder.

## Setup and launch from source

Install Python 3.11–3.14, then open a terminal and download the source:

```sh
git clone https://github.com/paoro1000-del/Physalia.git
cd Physalia
```

Start the app from the downloaded folder using the instructions for your operating system.

**Windows (PowerShell)**

For your first setup, install Python once:

1. Open the [official Python 3.14.10 download page](https://www.python.org/downloads/release/python-31410/).
2. Download and run **Windows installer (64-bit)** near the bottom of the page.
3. Select **Install Now**. Once installation is complete, start the app.

To start the app, double-click `start_windows.bat` or run this command in PowerShell:

```powershell
.\start_windows.bat
```

On Windows, the app opens in a separate window. Press `Ctrl+C` in that window to stop it; the app exits without a batch-job confirmation prompt.

**macOS / Linux (terminal)**

```sh
sh ./start_unix.sh
```

On Linux, install Python 3.11–3.14 and ensure `venv` is available before starting. Some distributions provide `venv` as a separate package, such as `python3-venv`. The launch script looks for a supported Python version and displays guidance if it cannot find one. See the [quick-start guide](docs/quickstart_en.md) for installation help.

The launch script creates a virtual environment, installs the pinned dependencies on first launch, and starts the app in your browser. First-time installation requires internet access to download the packages.

Application logs are written daily to `logs/YYYYMMDD_app.log` under the project folder. At startup, logs that are at least seven days old are deleted. Set `log_level` in the root `app_config.json` to `DEBUG`, `INFO`, `WARNING` or `ERROR`; the checked-in development setting is `DEBUG`; missing or invalid configuration falls back to `INFO`. Each completed HTTP request gets one `INFO` summary with a correlation ID, method, safe route category, status, response bytes, elapsed milliseconds and outcome, for example `request_completed id=… method=GET route=home status=200 response_bytes=… elapsed_ms=… outcome=ok`. `DEBUG` adds processing stages and exception traces. Request bodies, URL paths, query strings, canary tokens and peer addresses are not logged.

## What you can do

The tool explains the purpose, workings, and considerations for each security measure and generates sample files and code. Use these materials to decide whether a measure is suitable for your organization's environment and operations.

[Fake Trap](docs/measures/fake-trap.md#english) offers eight status pages, three games, five simulated human checks including traffic lights with image replacement, two mixed modes, and four operational reviews. On a normal launch, choose **One game**, **Continuous human checks** or **Three-step recovery review**, then **Try without monitoring**. Three successful rounds reveal a fictional administrator record by default. Continuous mode offers more tasks until exit. No privileges are granted, and scripts can ignore the page or explore other paths in parallel. An optional ZIP links a fictional access request queue to the challenge. Monitoring defaults to off. Choose page load or, for interactive variants, the first attempt, first pass or completion.

Choose **Administrative access handover** under [Static Decoy Portal](docs/measures/static-decoy-portal.md#english) to cross-reference fictional requests, approval history and roles. **Access register recovery** uses branching backup histories with grants and revocations to replay in order. **Administrative delegations** follows dated approvals to identify one of three possible groups. Clear the URL field for offline use. Select **Check expected result (operator only)** after generation. The API also returns the expected match in the private inventory under `handover_trace`, `restore_trace` or `routing_trace`.

The four preview methods are disabled by default in both the UI and the API. For an isolated evaluation, run `python app.py --preview-methods --open` in the project virtual environment or `.\Physalia.exe --preview-methods` in the Windows distribution. The option applies only to that server instance. Generation does not deploy files or start delivery or monitoring.

Path Maze creates a finite folder tree using a Windows, Unix-like or macOS naming profile. It aims to increase selection work during manual investigation or when important-file search tools include decoys among their candidates, potentially burying genuine files. Classification, automatic filtering and bulk or parallel processing can reduce the effect; delay or missed targets are not guaranteed. Sparse Decoy creates a synthetic file with a large logical size and small initial allocation. Additional work is only possible when a process handles the full file without recognizing sparse regions; partial processing and size exclusions reduce the effect. Writes and copies may consume the logical size and disrupt operations or recovery, so monitor free capacity. It does not stop ransomware. The extension is cosmetic; the content does not match that format.

Sparse Decoy can also download an uncompressed TAR for deployment on another OS. It uses GNU PAX sparse format 1.0, which records the logical file size and populated extents without storing the large holes. Extract with GNU tar or bsdtar on the target. See the [quick-start guide](docs/quickstart_en.md) for extraction and allocation checks; generic extractors may allocate the full logical size. Keep the operator-only inventory separate.

Path Maze creates a finite folder tree using a Windows, Unix-like or macOS naming profile. It aims to increase selection work during manual investigation or when important-file search tools include decoys among their candidates, potentially burying genuine files. Classification, automatic filtering and bulk or parallel processing can reduce the effect; delay or missed targets are not guaranteed. Sparse Decoy creates a synthetic file with a large logical size and small initial allocation. Additional work is only possible when a process handles the full file without recognizing sparse regions; partial processing and size exclusions reduce the effect. Writes and copies may consume the logical size and disrupt operations or recovery, so monitor free capacity. It does not stop ransomware. The extension is cosmetic; the content does not match that format.

The generated samples support evaluation and adoption decisions. You arrange deployment and monitoring service integration in your own environment.

Physalia automatically prepares a local canary page URL at startup for same-PC checks. The **Canary page** displays contacts and request metadata such as the source IP and browser information; up to 500 events stay in memory. The URL uses `127.0.0.1`, so another PC cannot contact this instance and the source IP is normally `127.0.0.1`. The log is cleared when the app stops. Samples in the same session share the initial URL; a restart creates a new one. For production use, publish a canary page over HTTPS at a location reachable from external networks, then use that page's URL in your samples.

When a browser opens the canary page, it can also report screen size, time zone, available processors, GPU information and automation flags. Requests that do not run JavaScript have only HTTP metadata. These values can be missing or falsified and cannot identify a sandbox or attacker. Use the feature only in an environment where you have permission, and review applicable laws and organizational rules.

The canary page also requests browser permission to access location. If allowed, the contact log records the reported coordinates, accuracy and other available position data. A previously granted permission may avoid a new prompt. The HTTP contact is still recorded if permission is denied or location is unavailable. Browser or OS location services may use network services.

To host your own canary destination in an isolated environment, download the homepage kit at the bottom of the Canary page. It contains an HTML/CSS/JavaScript page, a Python standard-library logging server, and Japanese and English setup guides. Use an HTTPS reverse proxy with access controls for external hosting.

## Note

Do not upload generated decoy files or settings to a public Git repository. If generated decoys or their patterns become public, someone could compare them with deployed files and identify the decoys. Keep generated files private and use them in an isolated testing environment.

## Documentation

- [Security measures](.github/README.md#security-measures-and-対策一覧)
- [First sample](docs/quickstart_en.md)
- [Deployment and response](docs/deployment_en.md)
- [Log review](docs/log-review-guide_en.md)
- [Evaluation](docs/deception_evaluation.md)
- [Security policy](SECURITY.md)

For a dedicated directory holding one generated artifact, add `--strict-deployment` to flag every entry except verified primary artifact downloads, including subdirectories. Use the default check for shared directories or extracted ZIP contents. Both modes check the supplied inventory filename as well as its recorded name and report each matching private copy by relative path.

License: [Apache License 2.0](LICENSE)

The version number is maintained in [VERSION](VERSION). Restart the app after changing it to update the display.
