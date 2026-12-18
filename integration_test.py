import os, json, sys
from pathlib import Path
root=Path(__file__).resolve().parent.parent/'searchly-integration-data'
root.mkdir(exist_ok=True)
os.environ['LOCALAPPDATA']=str(root)
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import main
from services import Sync, write_json

shared=root/'shared'; shared.mkdir(exist_ok=True)
for name in ('a','b'): (root/name).mkdir(exist_ok=True)
settings=lambda: {'theme':'Midnight','search':'Google','adblock':True}
a={'bookmarks':[{'url':'https://example.com','title':'Example'}]}; b={'bookmarks':[]}
sa=Sync(root/'a',a,settings(),lambda:None,root/'a'/'settings.json',lambda:None)
sb=Sync(root/'b',b,settings(),lambda:None,root/'b'/'settings.json',lambda:None)
sa.cfg={'folder':str(shared)}; sb.cfg={'folder':str(shared)}
sa.run(); sb.run()
assert b['bookmarks']==a['bookmarks']
b['bookmarks'].clear(); sb.run(); sa.run(); assert not a['bookmarks']
print('Sync add and delete OK',flush=True)

ext=root/'extension'; ext.mkdir(exist_ok=True)
(ext/'manifest.json').write_text(json.dumps({'manifest_version':3,'name':'Searchly test extension','version':'1.0'}),encoding='utf-8')
app=QApplication([]); profile=main.QWebEngineProfile('Integration',app)
profile.setPersistentStoragePath(str(root/'profile'))
manager=profile.extensionManager(); result=[]
def done(info):
    result.append(info.isInstalled()); print('Extension install:',info.isInstalled(),info.error(),flush=True)
    if info.isInstalled(): manager.uninstallExtension(info)
    else: app.quit()
manager.installFinished.connect(done)
manager.uninstallFinished.connect(lambda _: app.quit())
QTimer.singleShot(500,lambda: manager.installExtension(str(ext)))
QTimer.singleShot(15000,app.quit)
app.exec()
sys.exit(0 if result and result[0] else 1)
