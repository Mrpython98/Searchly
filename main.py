import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus, urlparse

from PySide6.QtCore import Qt, QUrl, QStandardPaths, QSize, QTimer
from PySide6.QtGui import QAction, QKeySequence, QIcon, QPixmap, QPainter, QColor, QFont
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QToolButton, QTabWidget, QMenu, QDialog, QListWidget,
    QListWidgetItem, QFileDialog, QMessageBox, QLabel, QInputDialog, QProgressBar,
    QScrollArea, QCompleter)
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineDownloadRequest
from PySide6.QtWebEngineWidgets import QWebEngineView
from extras import SEARCH, load_settings, save_settings, Filter, settings_dialog, Assistant
from services import Extensions, ExtensionPrefs, Sync

ASSETS = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
HOME = QUrl.fromLocalFile(str(ASSETS / 'newtab.html'))
DATA = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'Searchly'
DATA.mkdir(parents=True, exist_ok=True)
STATE = DATA / 'workspace.json'
SETTINGS_PATH = DATA / 'settings.json'
SESSION_PATH = DATA / 'session.json'
settings = load_settings(SETTINGS_PATH)

def read_state():
    try:
        value = json.loads(STATE.read_text(encoding='utf-8'))
        return {k: value.get(k, []) if isinstance(value.get(k, []), list) else []
                for k in ('bookmarks', 'history', 'downloads')}
    except (OSError, ValueError, AttributeError):
        return dict(bookmarks=[], history=[], downloads=[])

state = read_state()

def save_state():
    try:
        temp = STATE.with_suffix('.tmp')
        temp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(STATE)
    except OSError:
        pass

def address_url(text):
    text = text.strip()
    if not text:
        return HOME
    parsed = urlparse(text)
    if parsed.scheme.lower() in ('http', 'https'):
        return QUrl(text)
    if ' ' not in text and ('.' in text or text.startswith('localhost')):
        return QUrl('https://' + text)
    return QUrl(SEARCH[settings['search']] + quote_plus(text))

class Page(QWebEnginePage):
    def __init__(self, profile, window, parent):
        super().__init__(profile, parent)
        self.window = window

    def createWindow(self, kind):
        return self.window.add_tab().page()

    def acceptNavigationRequest(self, url, kind, main_frame):
        if url.scheme().lower() not in ('http', 'https', 'file', 'about', 'data', 'blob', 'javascript'):
            return False
        if url.isLocalFile() and url != HOME and main_frame:
            return False
        return super().acceptNavigationRequest(url, kind, main_frame)

class BookmarkScroll(QScrollArea):
    def wheelEvent(self,event):
        bar=self.horizontalScrollBar()
        if bar.maximum() > 0:
            delta=event.angleDelta().y() or event.angleDelta().x()
            bar.setValue(bar.value()-delta); event.accept()
        else: super().wheelEvent(event)

class Browser(QMainWindow):
    def __init__(self, profile, private=False):
        super().__init__()
        self.profile, self.private = profile, private
        self.closed_tabs=[]
        self.setWindowTitle('Searchly' + (' · Private' if private else ''))
        self.resize(1250, 820)
        self.setMinimumSize(720, 480)
        self.setStyleSheet('''
          QMainWindow, QWidget#chrome { background: #101929; color: #e5edf8; }
          QLineEdit { background: #202d41; color: #edf5ff; border: 1px solid #344760;
            border-radius: 17px; padding: 8px 15px; font-size: 14px; selection-background-color: #197c83; }
          QLineEdit:focus { border: 1px solid #49dbc7; }
          QToolButton, QPushButton { color: #e4edf8; background: transparent; border: none;
            border-radius: 8px; padding: 7px; font-size: 16px; }
          QToolButton:hover, QPushButton:hover { background: #283951; }
          QTabWidget::pane { border: 0; }
          QTabBar { background: #101929; }
          QTabBar::tab { background: #182538; color: #aebed1; padding: 10px 16px;
            min-width: 100px; max-width: 210px; border-top-left-radius: 9px; border-top-right-radius: 9px; }
          QTabBar::tab:selected { background: #26374d; color: #ffffff; }
          QMenu, QDialog { background: #182538; color: #e5edf8; }
          QMenu::item:selected { background: #30455f; }
          QListWidget { background: #101929; color: #e5edf8; border: 1px solid #344760; }
          QLabel { color: #e5edf8; }
        ''')
        self.midnight_style = self.styleSheet()
        self.apply_theme()
        root = QWidget(); root.setObjectName('chrome'); self.setCentralWidget(root)
        layout = QVBoxLayout(root); layout.setContentsMargins(8, 7, 8, 0); layout.setSpacing(5)
        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True); self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.sync)
        self.tabs.setCornerWidget(self.button('+', 'New tab (Ctrl+T)', lambda: self.add_tab()), Qt.TopRightCorner)
        bar = QHBoxLayout(); bar.setSpacing(4)
        brand = QLabel(' S '); brand.setStyleSheet('background:#47d9c2;color:#102333;border-radius:8px;font-weight:800;font-size:19px;padding:5px;')
        bar.addWidget(brand)
        self.back = self.button('‹', 'Back', lambda: self.current().back())
        self.forward = self.button('›', 'Forward', lambda: self.current().forward())
        self.reload = self.button('↻', 'Reload', lambda: self.current().reload())
        for b in (self.back, self.forward, self.reload): bar.addWidget(b)
        self.connection=QLabel('NEW'); self.connection.setToolTip('Address scheme'); self.connection.setStyleSheet('font-size:10px;font-weight:700;color:#45bcae;padding:3px;')
        bar.addWidget(self.connection)
        self.address = QLineEdit(); self.address.setPlaceholderText('Search the web or enter an address')
        self.completer=QCompleter(self); self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.completer.setFilterMode(Qt.MatchContains); self.address.setCompleter(self.completer)
        self.address.returnPressed.connect(self.go); bar.addWidget(self.address, 1)
        self.star = self.button('☆', 'Bookmark this page (Ctrl+D)', self.toggle_bookmark)
        bar.addWidget(self.star)
        menu_button = self.button('☰', 'Searchly menu', lambda: None)
        menu = QMenu(menu_button); menu_button.setMenu(menu); menu_button.setPopupMode(QToolButton.InstantPopup)
        self.action(menu, 'New tab', 'Ctrl+T', lambda: self.add_tab())
        self.action(menu, 'Reopen closed tab', 'Ctrl+Shift+T', self.reopen_tab)
        self.action(menu, 'New private window', 'Ctrl+Shift+N', self.private_window)
        menu.addSeparator()
        self.action(menu, 'Bookmarks', 'Ctrl+Shift+O', lambda: self.library('bookmarks'))
        self.action(menu, 'Show or hide bookmarks bar', 'Ctrl+Shift+B', self.toggle_bar)
        self.action(menu, 'History', 'Ctrl+H', lambda: self.library('history'))
        self.action(menu, 'Downloads', 'Ctrl+J', lambda: self.library('downloads'))
        menu.addSeparator()
        self.action(menu, 'Find in page', 'Ctrl+F', self.find)
        self.action(menu, 'Home', 'Alt+Home', lambda: self.current().setUrl(HOME))
        self.action(menu, 'AI assistant', 'Ctrl+Shift+A', self.toggle_assistant)
        self.action(menu, 'Settings', 'Ctrl+Comma', self.settings_dialog)
        self.action(menu, 'Extensions', '', self.extensions)
        self.action(menu, 'Sync bookmarks and settings', '', self.sync_dialog)
        bar.addWidget(menu_button); layout.addLayout(bar)
        self.bookbar=BookmarkScroll(); self.bookbar.setWidgetResizable(True)
        self.bookbar.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.bookbar.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.bookbar.setFixedHeight(42); self.bookbar.setFrameShape(QScrollArea.NoFrame)
        layout.addWidget(self.bookbar)
        self.progress=QProgressBar(); self.progress.setRange(0,100); self.progress.setTextVisible(False)
        self.progress.setFixedHeight(3); self.progress.setStyleSheet('QProgressBar{border:0;background:transparent} QProgressBar::chunk{background:#47d9c2}')
        self.progress.hide(); layout.addWidget(self.progress); layout.addWidget(self.tabs, 1)
        self.session_timer=QTimer(self); self.session_timer.setSingleShot(True)
        self.session_timer.timeout.connect(self.save_session)
        self.refresh_bar(); self.refresh_completion()
        self.shortcut('Ctrl+L', self.focus_address)
        self.shortcut('Ctrl+W', lambda: self.close_tab(self.tabs.currentIndex()))
        self.shortcut('Ctrl+R', lambda: self.current().reload())
        self.shortcut('Alt+Left', lambda: self.current().back())
        self.shortcut('Alt+Right', lambda: self.current().forward())
        self.shortcut('Ctrl+D', self.toggle_bookmark)
        self.shortcut('Ctrl+Tab', lambda: self.cycle_tab(1))
        self.shortcut('Ctrl+Shift+Tab', lambda: self.cycle_tab(-1))
        self.shortcut('Ctrl+=', lambda: self.zoom(0.1))
        self.shortcut('Ctrl+-', lambda: self.zoom(-0.1))
        self.shortcut('Ctrl+0', lambda: self.current().setZoomFactor(1.0))
        for n in range(1,10): self.shortcut(f'Ctrl+{n}', lambda n=n: self.select_tab(n))
        self.assistant = Assistant(self) if not private else None
        if self.assistant:
            self.addDockWidget(Qt.RightDockWidgetArea, self.assistant); self.assistant.hide()
        self.add_tab()

    def refresh_bar(self):
        old=self.bookbar.takeWidget()
        if old: old.deleteLater()
        row=QWidget(); box=QHBoxLayout(row); box.setContentsMargins(3,0,3,0); box.setSpacing(3)
        for mark in state['bookmarks'][:100]:
            url=mark.get('url','')
            if QUrl(url).scheme() not in ('http','https'): continue
            label=(mark.get('title') or url)[:28]
            b=self.button(label, url, lambda checked=False,u=url: self.current().setUrl(QUrl(u)))
            box.addWidget(b)
        if not box.count(): box.addWidget(QLabel('  Bookmarked pages will appear here'))
        box.addStretch(1); self.bookbar.setWidget(row)
        self.bookbar.setVisible(settings['bookmark_bar'])

    def refresh_completion(self):
        rows=[] if self.private else state['bookmarks']+state['history']
        urls=[x.get('url','') for x in rows if isinstance(x,dict)]
        from PySide6.QtCore import QStringListModel
        model=QStringListModel(list(dict.fromkeys(u for u in urls if u))[:500],self.completer)
        previous=self.completer.model(); self.completer.setModel(model)
        if previous: previous.deleteLater()

    def toggle_bar(self):
        settings['bookmark_bar']=not settings['bookmark_bar']; self.refresh_bar()
        try: save_settings(SETTINGS_PATH,settings)
        except OSError as e: QMessageBox.warning(self,'Settings',str(e))

    def queue_session(self):
        if not self.private and hasattr(self,'session_timer') and settings['restore']:
            self.session_timer.start(1200)

    def save_session(self):
        if self.private or not settings['restore']: return
        urls=[]; active=0
        for i in range(self.tabs.count()):
            url=self.tabs.widget(i).url()
            if url == HOME or url.scheme() in ('http','https'):
                if i == self.tabs.currentIndex(): active=len(urls)
                urls.append('home' if url == HOME else url.toString())
        try:
            from services import write_json
            write_json(SESSION_PATH,{'urls':urls,'active':active})
        except OSError: pass

    def restore_session(self):
        if self.private or not settings['restore']: return
        try:
            session=json.loads(SESSION_PATH.read_text(encoding='utf-8'))
            urls=session.get('urls',[])[:50]
            valid=[HOME if u == 'home' else QUrl(u) for u in urls if isinstance(u,str) and (u == 'home' or QUrl(u).scheme() in ('http','https'))]
            if not valid: return
            self.current().setUrl(valid[0])
            for url in valid[1:]: self.add_tab(url)
            self.tabs.setCurrentIndex(max(0,min(int(session.get('active',0)),len(valid)-1)))
        except (OSError,ValueError,TypeError,AttributeError): pass

    def closeEvent(self,event):
        self.save_session(); super().closeEvent(event)

    def apply_theme(self):
        style = self.midnight_style
        if settings['theme'] == 'Daylight':
            colors = {'#101929':'#edf3f8','#202d41':'#ffffff','#edf5ff':'#18304a',
                '#344760':'#b5c7d8','#e4edf8':'#213c56','#283951':'#d7e5f0',
                '#182538':'#e0eaf3','#aebed1':'#425b72','#26374d':'#c9dceb',
                '#ffffff':'#19324a','#e5edf8':'#213c56','#30455f':'#c3d8e9'}
            style = re.sub('|'.join(re.escape(k) for k in colors), lambda m: colors[m.group()], style)
        self.setStyleSheet(style)

    def settings_dialog(self):
        if settings_dialog(self, settings):
            try: save_settings(SETTINGS_PATH, settings)
            except OSError as e: QMessageBox.warning(self, 'Settings', str(e))
            for win in windows: win.apply_theme()
            for win in windows: win.refresh_bar()
            if not settings['restore']:
                try: SESSION_PATH.unlink(missing_ok=True)
                except OSError: pass

    def toggle_assistant(self):
        if not self.assistant:
            QMessageBox.information(self, 'Private window', 'The assistant is available in regular windows.'); return
        self.assistant.setVisible(not self.assistant.isVisible())

    def extensions(self):
        if self.private:
            QMessageBox.information(self,'Extensions','Extensions are unavailable in private windows.'); return
        d=Extensions(self,self.profile); d.exec(); d.deleteLater()

    def sync_dialog(self):
        if self.private:
            QMessageBox.information(self,'Sync','Sync is unavailable in private windows.'); return
        if sync_service: sync_service.dialog(self)

    def cycle_tab(self, step):
        self.tabs.setCurrentIndex((self.tabs.currentIndex()+step) % self.tabs.count())

    def select_tab(self,n):
        self.tabs.setCurrentIndex(self.tabs.count()-1 if n == 9 else min(n-1,self.tabs.count()-1))

    def reopen_tab(self):
        if self.closed_tabs: self.add_tab(QUrl(self.closed_tabs.pop()))

    def zoom(self, step):
        view=self.current(); view.setZoomFactor(max(0.25,min(5.0,view.zoomFactor()+step)))

    def button(self, text, tip, callback):
        b = QToolButton(); b.setText(text); b.setToolTip(tip); b.clicked.connect(callback); return b

    def shortcut(self, key, callback):
        a = QAction(self); a.setShortcut(QKeySequence(key)); a.triggered.connect(callback); self.addAction(a)

    def action(self, menu, name, key, callback):
        a = QAction(name, self); a.setShortcut(QKeySequence(key)); a.triggered.connect(callback)
        menu.addAction(a); self.addAction(a)

    def current(self):
        return self.tabs.currentWidget()

    def add_tab(self, url=None):
        view = QWebEngineView(); view.setPage(Page(self.profile, self, view))
        i = self.tabs.addTab(view, 'New tab'); self.tabs.setCurrentIndex(i)
        view.titleChanged.connect(lambda title, v=view: self.title_changed(v, title))
        view.urlChanged.connect(lambda u, v=view: self.url_changed(v, u))
        view.loadFinished.connect(lambda ok, v=view: self.loaded(v, ok))
        view.loadProgress.connect(lambda n,v=view: self.loading(v,n))
        view.setUrl(url or HOME)
        if url is None: QTimer.singleShot(100, self.focus_address)
        return view

    def close_tab(self, i):
        if i < 0: return
        if self.tabs.count() == 1:
            self.close(); return
        w = self.tabs.widget(i)
        if w.url() == HOME or w.url().scheme() in ('http','https'):
            self.closed_tabs.append(w.url().toString()); self.closed_tabs=self.closed_tabs[-30:]
        self.tabs.removeTab(i); w.deleteLater()
        self.queue_session()

    def title_changed(self, view, title):
        i = self.tabs.indexOf(view)
        if i >= 0: self.tabs.setTabText(i, 'New tab' if view.url() == HOME else (title[:32] or 'Loading…'))

    def url_changed(self, view, url):
        if view == self.current(): self.sync()
        self.queue_session()

    def loading(self, view, percent):
        view._progress=percent
        if view == self.current():
            self.progress.setValue(percent); self.progress.setVisible(percent < 100)

    def loaded(self, view, ok):
        u = view.url().toString()
        if ok and not self.private and view.url().scheme() in ('http', 'https'):
            state['history'].insert(0, {'url': u, 'title': view.title(), 'time': datetime.now().isoformat()})
            state['history'] = state['history'][:3000]; save_state()
            self.refresh_completion()
        if view == self.current(): self.sync()

    def sync(self, *args):
        view = self.current()
        if not view: return
        url = view.url(); self.address.setText('' if url == HOME else url.toString())
        self.connection.setText({'https':'HTTPS','http':'HTTP'}.get(url.scheme(),'NEW'))
        percent=getattr(view,'_progress',100)
        self.progress.setValue(percent); self.progress.setVisible(percent < 100)
        self.back.setEnabled(view.history().canGoBack()); self.forward.setEnabled(view.history().canGoForward())
        marked = any(b.get('url') == url.toString() for b in state['bookmarks'])
        self.star.setText('★' if marked else '☆')
        self.queue_session()

    def focus_address(self):
        self.address.setFocus(); self.address.selectAll()

    def go(self):
        self.current().setUrl(address_url(self.address.text())); self.current().setFocus()

    def toggle_bookmark(self):
        v = self.current(); u = v.url().toString()
        if v.url().scheme() not in ('http', 'https') or self.private: return
        found = next((b for b in state['bookmarks'] if b.get('url') == u), None)
        if found: state['bookmarks'].remove(found)
        else: state['bookmarks'].insert(0, {'url': u, 'title': v.title()})
        save_state(); self.sync(); self.refresh_bar(); self.refresh_completion()

    def library(self, kind):
        d = QDialog(self); d.setWindowTitle(kind.title()); d.resize(630, 420)
        l = QVBoxLayout(d); items = QListWidget(); l.addWidget(items)
        rows = [] if self.private and kind == 'history' else state[kind]
        for row in rows:
            item = QListWidgetItem((row.get('title') or row.get('url') or row.get('path', '')) + '\n' + (row.get('url') or row.get('path', '')))
            item.setData(Qt.UserRole, row); items.addItem(item)
        def open_item(item):
            row = item.data(Qt.UserRole); d.accept()
            if kind == 'downloads':
                from PySide6.QtGui import QDesktopServices
                if row.get('path'): QDesktopServices.openUrl(QUrl.fromLocalFile(row['path']))
            elif row.get('url'): self.add_tab(QUrl(row['url']))
        items.itemDoubleClicked.connect(open_item)
        controls = QHBoxLayout(); l.addLayout(controls)
        op = QPushButton('Open selected'); op.clicked.connect(lambda: open_item(items.currentItem()) if items.currentItem() else None); controls.addWidget(op)
        if kind != 'bookmarks' and not self.private:
            clear = QPushButton('Clear list'); clear.clicked.connect(lambda: (state[kind].clear(), save_state(), items.clear())); controls.addWidget(clear)
        if kind == 'bookmarks' and not self.private:
            remove = QPushButton('Remove selected')
            def remove_item():
                item = items.currentItem()
                if item:
                    row = item.data(Qt.UserRole)
                    if row in state[kind]: state[kind].remove(row)
                    save_state(); items.takeItem(items.row(item)); self.refresh_bar(); self.refresh_completion(); self.sync()
            remove.clicked.connect(remove_item); controls.addWidget(remove)
        d.exec()

    def find(self):
        text, ok = QInputDialog.getText(self, 'Find in page', 'Find')
        if ok: self.current().findText(text)

    def private_window(self):
        profile = QWebEngineProfile(QApplication.instance())
        install_filter(profile)
        wire_downloads(profile, True)
        win = Browser(profile, True); windows.append(win); win.show()

windows = []
sync_service = None

def refresh_windows():
    for win in windows:
        if not win.private:
            win.apply_theme(); win.refresh_bar(); win.refresh_completion(); win.sync()

def install_filter(profile):
    profile._searchly_filter = Filter(settings, profile)
    profile.setUrlRequestInterceptor(profile._searchly_filter)

def wire_downloads(profile, private=False):
    def requested(download):
        folder = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        suggested = Path(folder) / Path(download.downloadFileName()).name
        path, _ = QFileDialog.getSaveFileName(None, 'Save download', str(suggested))
        if not path:
            download.cancel(); return
        p = Path(path); download.setDownloadDirectory(str(p.parent)); download.setDownloadFileName(p.name)
        download.accept()
        def finished():
            if download.isFinished() and download.state() == QWebEngineDownloadRequest.DownloadCompleted:
                if not private:
                    state['downloads'].insert(0, {'path': str(p), 'title': p.name, 'url': download.url().toString()}); save_state()
        download.isFinishedChanged.connect(finished)
    profile.downloadRequested.connect(requested)

def main():
    global sync_service
    app = QApplication(sys.argv); app.setApplicationName('Searchly'); app.setOrganizationName('Searchly')
    profile = QWebEngineProfile('Searchly', app)
    profile.setPersistentStoragePath(str(DATA / 'profile')); profile.setCachePath(str(DATA / 'cache'))
    install_filter(profile)
    profile._extension_prefs=ExtensionPrefs(profile,DATA/'extension-prefs.json')
    wire_downloads(profile)
    win = Browser(profile); windows.append(win); win.restore_session(); win.show()
    sync_service=Sync(DATA,state,settings,save_state,SETTINGS_PATH,refresh_windows)
    def automatic_sync():
        if sync_service.cfg.get('folder'):
            try: sync_service.run()
            except (OSError,ValueError,TypeError) as e: win.statusBar().showMessage('Sync unavailable: '+str(e),10000)
    timer=QTimer(app); timer.timeout.connect(automatic_sync); timer.start(120000)
    QTimer.singleShot(1000,automatic_sync)
    return app.exec()

if __name__ == '__main__':
    sys.exit(main())
