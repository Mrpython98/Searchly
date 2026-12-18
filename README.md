# Searchly

Searchly is a Windows desktop browser built with Qt WebEngine, which uses Chromium.

## Start

Extract the entire folder, then double-click **Start Searchly.bat**. The first run installs PySide6 into a local virtual environment and requires Python 3.10+ with the Windows Python launcher and an internet connection. Subsequent runs reuse that environment.

## Features

- Tabs, address and Google search bar, back, forward, reload and home
- Bookmarks, history, downloads and find in page
- Private windows with an off-the-record browser profile
- Local browser data in `%LOCALAPPDATA%\Searchly`
- Midnight and Daylight interface themes, search engine selection, and basic ad-domain filtering
- Optional AI sidebar using an OpenAI API key entered for the current session. API requests may incur charges. Only the message entered is sent.
- Tab cycling and page zoom shortcuts
- Bookmarks bar, address suggestions, loading progress, recently closed tabs and optional session restore. Private tabs are excluded from saved sessions.
- Manifest V3 extensions from ZIP or folder, with enable, disable and uninstall controls
- Opt-in shared-folder sync for bookmarks and settings. The shared file is plaintext. History, cookies, passwords, extension data and API keys are excluded. Sync runs at startup and every two minutes. Concurrent edits can conflict.

Use the menu for shortcuts and lists. Private windows do not save Searchly history or bookmarks. Downloads you explicitly save remain on disk. Google Chrome account sync and Chrome Web Store one-click installation are unavailable. Some extensions and sites may limit embedded browser features or sign-in.
