import json
from urllib.parse import quote_plus
from PySide6.QtCore import QObject, Signal, QUrl, QByteArray
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor
from PySide6.QtWidgets import (QDialog, QFormLayout, QCheckBox, QComboBox, QDialogButtonBox,
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout, QTextBrowser, QLineEdit, QPushButton, QLabel, QInputDialog)

SEARCH = {'Google':'https://www.google.com/search?q=', 'Bing':'https://www.bing.com/search?q=',
          'DuckDuckGo':'https://duckduckgo.com/?q='}
DEFAULTS = {'theme':'Midnight', 'search':'Google', 'adblock':True, 'restore':True, 'bookmark_bar':True}
BLOCKED = ('doubleclick.net','googlesyndication.com','googleadservices.com','adnxs.com',
           'adsrvr.org','taboola.com','outbrain.com','amazon-adsystem.com')

def load_settings(path):
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
        result = DEFAULTS | {k:raw[k] for k in DEFAULTS if k in raw}
        if result['theme'] not in ('Midnight','Daylight'): result['theme']='Midnight'
        if result['search'] not in SEARCH: result['search']='Google'
        result['adblock'] = result['adblock'] is True
        for k in ('restore','bookmark_bar'): result[k] = result[k] is True
        return result
    except (OSError, ValueError, TypeError): return DEFAULTS.copy()

def save_settings(path, settings):
    temp = path.with_suffix('.tmp'); temp.write_text(json.dumps(settings, indent=2), encoding='utf-8'); temp.replace(path)

class Filter(QWebEngineUrlRequestInterceptor):
    def __init__(self, settings, parent):
        super().__init__(parent); self.settings=settings
    def interceptRequest(self, info):
        if not self.settings['adblock']: return
        host=info.requestUrl().host().lower().rstrip('.')
        if any(host == d or host.endswith('.'+d) for d in BLOCKED): info.block(True)

def settings_dialog(parent, settings):
    d=QDialog(parent); d.setWindowTitle('Searchly settings'); d.setMinimumWidth(380)
    form=QFormLayout(d); theme=QComboBox(); theme.addItems(['Midnight','Daylight']); theme.setCurrentText(settings['theme'])
    search=QComboBox(); search.addItems(list(SEARCH)); search.setCurrentText(settings['search'])
    block=QCheckBox('Block requests to a small list of ad domains'); block.setChecked(settings['adblock'])
    restore=QCheckBox('Restore regular tabs on startup'); restore.setChecked(settings['restore'])
    bookmarks=QCheckBox('Show bookmarks bar'); bookmarks.setChecked(settings['bookmark_bar'])
    form.addRow('Interface theme',theme); form.addRow('Search engine',search); form.addRow('Ad blocking',block)
    form.addRow('Session',restore); form.addRow('Bookmarks',bookmarks)
    buttons=QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel); form.addRow(buttons)
    buttons.accepted.connect(d.accept); buttons.rejected.connect(d.reject)
    if d.exec():
        settings.update(theme=theme.currentText(),search=search.currentText(),adblock=block.isChecked(),
                        restore=restore.isChecked(),bookmark_bar=bookmarks.isChecked()); return True
    return False

class Assistant(QDockWidget):
    def __init__(self, parent):
        super().__init__('Searchly Assistant', parent); self.key=''; self.model='gpt-4.1-mini'; self.busy=False
        self.net=QNetworkAccessManager(self)
        body=QWidget(); layout=QVBoxLayout(body)
        note=QLabel('Connect an OpenAI API key to send messages. API usage may incur charges.'); note.setWordWrap(True); layout.addWidget(note)
        connect=QPushButton('Configure API'); connect.clicked.connect(self.configure); layout.addWidget(connect)
        self.chat=QTextBrowser(); self.chat.setOpenExternalLinks(False); layout.addWidget(self.chat,1)
        self.input=QLineEdit(); self.input.setPlaceholderText('Ask a question'); self.input.returnPressed.connect(self.send)
        layout.addWidget(self.input); self.send_button=QPushButton('Send'); self.send_button.clicked.connect(self.send); layout.addWidget(self.send_button)
        self.setWidget(body); self.setMinimumWidth(280)
    def configure(self):
        key,ok=QInputDialog.getText(self,'OpenAI API','API key (kept in memory for this session)',QLineEdit.Password)
        if not ok: return
        model,ok=QInputDialog.getText(self,'OpenAI API','Model ID',text=self.model)
        if ok and key.strip() and model.strip():
            self.key=key.strip(); self.model=model.strip(); self.chat.append('API configured for this session.')
    def send(self):
        msg=self.input.text().strip()
        if not msg or self.busy: return
        if not self.key:
            self.chat.append('Configure an API key first.'); return
        self.input.clear(); self.chat.insertPlainText('\nYou: '+msg+'\n')
        req=QNetworkRequest(QUrl('https://api.openai.com/v1/responses'))
        req.setHeader(QNetworkRequest.ContentTypeHeader,'application/json')
        req.setRawHeader(b'Authorization',('Bearer '+self.key).encode())
        payload=json.dumps({'model':self.model,'input':msg,'store':False}).encode()
        self.busy=True; self.send_button.setEnabled(False)
        reply=self.net.post(req,QByteArray(payload)); reply.finished.connect(lambda: self.finish(reply))
    def finish(self, reply):
        try:
            data=json.loads(bytes(reply.readAll()))
            if reply.error(): raise ValueError(data.get('error',{}).get('message',reply.errorString()))
            parts=[c.get('text','') for item in data.get('output',[]) for c in item.get('content',[]) if c.get('type')=='output_text']
            self.chat.insertPlainText('Assistant: '+ ('\n'.join(parts) or 'No text returned.')+'\n')
        except (ValueError, TypeError, AttributeError) as e: self.chat.insertPlainText('Request failed: '+str(e)+'\n')
        self.busy=False; self.send_button.setEnabled(True); reply.deleteLater()
