import os
import sys
from pathlib import Path
os.environ['LOCALAPPDATA'] = str(Path(__file__).resolve().parent.parent / 'searchly-test-data')
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import main
app = QApplication([])
profile = main.QWebEngineProfile('Test', app)
profile.setPersistentStoragePath(str(main.DATA / 'test-profile'))
main.install_filter(profile)
win = main.Browser(profile)
win.show()
results = []
def check():
    results.append(('home', win.current().url() == main.HOME))
    win.add_tab()
    results.append(('two tabs', win.tabs.count() == 2))
    win.close_tab(1)
    results.append(('close tab', win.tabs.count() == 1))
    results.append(('search', 'google.com/search' in main.address_url('test search').toString()))
    results.append(('url', main.address_url('example.com').toString() == 'https://example.com'))
    win.toggle_assistant()
    results.append(('assistant', win.assistant is not None and win.assistant.isVisible()))
    main.settings['theme']='Daylight'; win.apply_theme()
    results.append(('theme', '#edf3f8' in win.styleSheet()))
    main.settings['search']='Bing'
    results.append(('search setting', 'bing.com' in main.address_url('test search').toString()))
    main.settings['search']='Google'; main.settings['theme']='Midnight'
    results.append(('bookmarks bar', win.bookbar is not None))
    win.closed_tabs.append(main.HOME.toString()); win.reopen_tab()
    results.append(('reopen',win.tabs.count()==2))
    win.save_session()
    results.append(('session file',main.SESSION_PATH.exists()))
    win.close_tab(1)
    print(results, flush=True)
    app.quit()
QTimer.singleShot(4000, check)
QTimer.singleShot(15000, app.quit)
app.exec()
sys.exit(0 if len(results) == 11 and all(v for _, v in results) else 1)
