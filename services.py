import json
import os
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urlparse
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QPushButton,
    QFileDialog, QMessageBox, QLabel, QInputDialog)
from extras import DEFAULTS, SEARCH

class ExtensionPrefs:
    def __init__(self, profile, path):
        self.manager=profile.extensionManager(); self.path=path; self.enabled=set()
        try: self.enabled=set(json.loads(path.read_text(encoding='utf-8')))
        except (OSError,ValueError,TypeError): pass
        self.manager.loadFinished.connect(self.restore_one)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(1500,self.restore)
    def restore_one(self, ext):
        if ext.isInstalled() and ext.id() in self.enabled: self.manager.setExtensionEnabled(ext,True)
    def restore(self):
        for ext in self.manager.extensions(): self.restore_one(ext)
    def set_enabled(self, ext, enabled):
        self.manager.setExtensionEnabled(ext,enabled)
        if ext.isInstalled():
            if enabled: self.enabled.add(ext.id())
            else: self.enabled.discard(ext.id())
            write_json(self.path,sorted(self.enabled))

def write_json(path, value):
    fd, name = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f: json.dump(value, f, ensure_ascii=False, indent=2)
        os.replace(name, path)
    finally:
        if os.path.exists(name): os.unlink(name)

class Extensions(QDialog):
    def __init__(self, parent, profile):
        super().__init__(parent); self.setWindowTitle('Searchly extensions'); self.resize(580,400)
        self.manager=profile.extensionManager(); self.prefs=profile._extension_prefs; self.layout_=QVBoxLayout(self)
        note=QLabel('Install trusted Manifest V3 extensions from a folder or ZIP containing manifest.json. Some Chrome APIs may be unavailable.'); note.setWordWrap(True); self.layout_.addWidget(note)
        self.items=QListWidget(); self.layout_.addWidget(self.items)
        row=QHBoxLayout(); self.layout_.addLayout(row)
        for label,fn in [('Install folder',self.install),('Install ZIP',self.install_zip),('Enable / disable',self.toggle),('Uninstall',self.remove)]:
            b=QPushButton(label); b.clicked.connect(fn); row.addWidget(b)
        self.manager.installFinished.connect(self.finished_install)
        self.manager.uninstallFinished.connect(self.finished_remove)
        self.refresh()
    def refresh(self):
        self.items.clear(); self.entries=[]
        for ext in self.manager.extensions():
            self.entries.append(ext)
            self.items.addItem(f"{ext.name()}  ·  {'Enabled' if ext.isEnabled() else 'Disabled'}")
    def selected(self):
        i=self.items.currentRow(); return self.entries[i] if 0 <= i < len(self.entries) else None
    def install(self):
        folder=QFileDialog.getExistingDirectory(self,'Select extension folder')
        if not folder: return
        try:
            manifest=json.loads((Path(folder)/'manifest.json').read_text(encoding='utf-8'))
            self.validate_install(folder,manifest)
        except (OSError,ValueError,AttributeError) as e:
            QMessageBox.warning(self,'Extension',str(e)); return
    def install_zip(self):
        path,_=QFileDialog.getOpenFileName(self,'Select extension ZIP','','ZIP archives (*.zip)')
        if not path: return
        try:
            with zipfile.ZipFile(path) as z:
                if z.getinfo('manifest.json').file_size > 1000000: raise ValueError('Manifest is too large.')
                manifest=json.loads(z.read('manifest.json'))
            self.validate_install(path,manifest)
        except (OSError,ValueError,KeyError,AttributeError,zipfile.BadZipFile) as e:
            QMessageBox.warning(self,'Extension',str(e))
    def validate_install(self,path,manifest):
        if manifest.get('manifest_version') != 3: raise ValueError('Only Manifest V3 is supported.')
        if QMessageBox.question(self,'Install extension','Install this extension? Extensions can access website data. Install only from a trusted source.') != QMessageBox.Yes: return
        self.manager.installExtension(path)
    def finished_install(self, ext):
        if not ext.isInstalled(): QMessageBox.warning(self,'Extension',ext.error() or 'Installation failed.')
        else: self.prefs.set_enabled(ext, True)
        self.refresh()
    def toggle(self):
        ext=self.selected()
        if ext: self.prefs.set_enabled(ext, not ext.isEnabled()); self.refresh()
    def remove(self):
        ext=self.selected()
        if ext and ext.isInstalled() and QMessageBox.question(self,'Uninstall','Remove this extension?') == QMessageBox.Yes:
            self.manager.uninstallExtension(ext)
    def finished_remove(self, ext):
        if ext.error(): QMessageBox.warning(self,'Extension',ext.error())
        else:
            self.prefs.enabled.discard(ext.id()); write_json(self.prefs.path,sorted(self.prefs.enabled))
        self.refresh()

def clean_snapshot(raw):
    if not isinstance(raw,dict): raise ValueError('Invalid sync file')
    marks={}
    for b in raw.get('bookmarks',[])[:10000]:
        if not isinstance(b,dict): continue
        u=b.get('url','')
        if isinstance(u,str) and urlparse(u).scheme in ('http','https') and urlparse(u).hostname:
            marks[u]={'url':u,'title':str(b.get('title',u))[:500]}
    s=raw.get('settings',{}); s=s if isinstance(s,dict) else {}
    prefs={k:s.get(k,v) for k,v in DEFAULTS.items()}
    if prefs['theme'] not in ('Midnight','Daylight'): prefs['theme']='Midnight'
    if not isinstance(prefs['search'],str) or prefs['search'] not in SEARCH: prefs['search']='Google'
    prefs['adblock']=prefs['adblock'] is True
    for k in ('restore','bookmark_bar'): prefs[k]=prefs[k] is True
    return {'bookmarks':list(marks.values()),'settings':prefs}

def merge(base, local, remote):
    # Preserve remote changes unless the same item changed locally since the last sync.
    def combine(b,l,r):
        out=dict(r)
        for k in b.keys() | l.keys():
            if b.get(k) != l.get(k):
                if k in l: out[k]=l[k]
                else: out.pop(k,None)
        return out
    def marks(s): return {b['url']:b for b in s['bookmarks']}
    m=combine(marks(base),marks(local),marks(remote))
    order=list(dict.fromkeys([b['url'] for b in local['bookmarks']]+list(m)))
    return {'bookmarks':[m[u] for u in order if u in m],
            'settings':combine(base['settings'],local['settings'],remote['settings'])}

class Sync:
    def __init__(self, data, state, settings, save, settings_path, changed):
        self.config=data/'sync-local.json'; self.state=state; self.settings=settings
        self.save=save; self.settings_path=settings_path; self.changed=changed
        self.cfg={}
        try:
            cfg=json.loads(self.config.read_text(encoding='utf-8'))
            if isinstance(cfg,dict): self.cfg=cfg
        except (OSError,ValueError): pass
    def run(self):
        folder=self.cfg.get('folder')
        if not folder: raise ValueError('Sync is not configured')
        path=Path(folder)/'searchly-sync.json'
        if not path.parent.is_dir(): raise OSError('Shared folder is unavailable')
        local=clean_snapshot({'bookmarks':self.state['bookmarks'],'settings':self.settings})
        base=clean_snapshot(self.cfg.get('baseline') or {'bookmarks':[],'settings':self.settings})
        exists=path.exists()
        remote=clean_snapshot(json.loads(path.read_text(encoding='utf-8'))) if exists else local
        result=merge(base,local,remote)
        if not exists or result != remote: write_json(path, {'version':1,**result})
        self.state['bookmarks'][:]=result['bookmarks']; self.settings.update(result['settings'])
        from extras import save_settings
        self.save(); save_settings(self.settings_path,self.settings)
        self.cfg['baseline']=result; write_json(self.config,self.cfg); self.changed()
    def dialog(self,parent):
        if self.cfg.get('folder'):
            choice=QMessageBox.question(parent,'Searchly sync','Sync now? Choose No to disconnect this device.',QMessageBox.Yes|QMessageBox.No|QMessageBox.Cancel)
            if choice == QMessageBox.No:
                self.cfg={}; write_json(self.config,self.cfg); return
            if choice != QMessageBox.Yes: return
        else:
            if QMessageBox.question(parent,'Enable sync','Choose a shared folder (for example OneDrive). Bookmarks and settings will be stored there in plain text. Use the same folder on your other devices. Enable sync?') != QMessageBox.Yes: return
            folder=QFileDialog.getExistingDirectory(parent,'Choose shared sync folder')
            if not folder: return
            self.cfg={'folder':folder}; write_json(self.config,self.cfg)
        try: self.run(); QMessageBox.information(parent,'Searchly sync','Bookmarks and settings synced.')
        except (OSError,ValueError,TypeError) as e: QMessageBox.warning(parent,'Sync failed',str(e))
