Searchly for Windows (64-bit)

1. Extract the entire ZIP to a folder.
2. Open the Searchly folder and run Searchly.exe.
3. Keep the _internal folder beside Searchly.exe.

Searchly uses Qt WebEngine (Chromium). It supports tabs, Google search,
bookmarks, history, downloads, find in page and private windows.
Use the menu at the top right to explore commands and shortcuts.

Searchly 4 adds a bookmarks bar, address suggestions, loading progress,
reopen-closed-tab shortcuts and optional regular-session restoration.
Change restoration and the bookmarks bar in Settings. Private tabs are never
included in saved sessions. Use Ctrl+Shift+T to reopen a closed tab.

Settings includes Midnight and Daylight themes, a choice of search engine,
and a basic ad-domain filter. The AI assistant is available from the menu.
Configure an OpenAI API key to send messages. API usage can incur charges.
The key stays in memory for the current session. Page contents are not sent
automatically. The assistant sends each message individually.

Extensions opens the Manifest V3 extension manager. Install a trusted ZIP or
folder with manifest.json at its root. Enable, disable or uninstall from the
list. Some Chrome APIs and extensions may be incompatible. Chrome Web Store
one-click installation is unavailable.

To sync, open the menu and select Sync bookmarks and settings on each device.
Choose the same shared folder, such as a locally synced OneDrive folder.
Searchly checks it at startup and every two minutes while running. The shared
JSON file is plain text. History, passwords, cookies, extension data and API
keys are excluded. Avoid simultaneous edits on different devices. The last
local change wins if both sides edit the same item between syncs.

Browser data is stored under %LOCALAPPDATA%\Searchly.
Private windows do not save Searchly history or bookmarks. Files you choose
to download remain on disk. Google Chrome account sync is unavailable.
Some sites may restrict embedded browsers or sign-in.

This portable build is unsigned. Windows may display a publisher warning.
Only run software from a source you trust.
