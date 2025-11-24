'''
ReQueue Add-on
Author: MK
Version: 3.7.0 
'''
from aqt import mw, gui_hooks
from aqt.qt import *
from aqt.utils import tooltip, showWarning
import json
import os
import sys
import traceback

ADDON_PATH = os.path.dirname(__file__)
CONFIG_FILE = os.path.join(ADDON_PATH, "user_config.json")

DEFAULT_CONFIG = {
    "cooldownDistance": 15,
    "shortcutKey": "Ctrl+Shift+U"
}

class ReQueueManager:
    def __init__(self):
        self.heldCards = []
        self.reviewCount = 0
        self.config = DEFAULT_CONFIG.copy()
        self.shortcutInstance = None
        self.processingAnswer = False
        self.loadConfig()

    def loadConfig(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    raw = json.load(f)
                    self.config = self.validateConfig(raw)
            except:
                self.config = DEFAULT_CONFIG.copy()

    def validateConfig(self, cfg):
        clean = DEFAULT_CONFIG.copy()
        if "cooldownDistance" in cfg and isinstance(cfg["cooldownDistance"], int):
            clean["cooldownDistance"] = cfg["cooldownDistance"]
        if "shortcutKey" in cfg and isinstance(cfg["shortcutKey"], str):
            clean["shortcutKey"] = cfg["shortcutKey"]
        return clean

    def saveConfig(self):
        try:
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except:
            print("ReQueue: Save failed")

    def resetSession(self):
        try:
            if self.heldCards and mw.col:
                self.unburyAllHeld()
        except:
            pass
        finally:
            self.heldCards.clear()
            self.reviewCount = 0
            self.processingAnswer = False

    def unburyCard(self, cardId, targetQueue):
        if targetQueue is None or not mw.col or not mw.col.db:
            return False
        try:
            card = mw.col.get_card(cardId)
            # Only unbury if currently buried (-2 user, -3 sched)
            if card.queue in (-2, -3):
                card.queue = targetQueue
                mw.col.update_card(card)
                return True
        except:
            return False # Card likely deleted
        return False

    def unburyAllHeld(self):
        didUnbury = False
        for cardId, origQueue, _ in list(self.heldCards):
            if self.unburyCard(cardId, origQueue):
                didUnbury = True
        
        if didUnbury:
            try:
                mw.col.reset()
            except:
                pass

    def onAnswered(self, reviewer, card, ease):
        if self.processingAnswer: return
        self.processingAnswer = True
        
        try:
            mw.lastReviewedCid = card.id
            self.reviewCount += 1
            cooldown = self.config.get("cooldownDistance", 15)
            toRemove = []
            didUnbury = False

            for i, (cardId, origQueue, buriedAt) in enumerate(self.heldCards):
                if (self.reviewCount - buriedAt) >= cooldown:
                    if self.unburyCard(cardId, origQueue):
                        didUnbury = True
                    toRemove.append(i)

            for i in reversed(toRemove):
                self.heldCards.pop(i)
            
            if didUnbury:
                mw.col.reset()
        except:
            traceback.print_exc()
        finally:
            self.processingAnswer = False

    def performUndoAndReshuffle(self):
        if not mw.reviewer or not getattr(mw, 'lastReviewedCid', None):
            tooltip("No card to requeue", period=1500)
            return
        
        cardId = mw.lastReviewedCid
        cooldown = self.config.get("cooldownDistance", 15)

        # Prevent duplicates
        for heldId, _, buriedAt in self.heldCards:
            if heldId == cardId:
                remaining = max(0, cooldown - (self.reviewCount - buriedAt))
                tooltip(f"Already requeued! ({remaining} left)", period=2000)
                return

        try:
            if not mw.col.undo_status().undo:
                tooltip("Nothing to undo", period=1500)
                return
            mw.col.undo()
        except:
            tooltip("Undo failed", period=1500)
            return

        try:
            card = mw.col.get_card(cardId)
            savedQueue = card.queue
            
            # Don't hijack already suspended/buried cards
            if savedQueue in (-1, -2, -3):
                tooltip("Restored (keeping original status)", period=2000)
                return
            
            card.queue = -2
            mw.col.update_card(card)
            
            self.heldCards.append((cardId, savedQueue, self.reviewCount))
            mw.col.reset()
            
            if mw.reviewer:
                mw.reviewer.nextCard()

            # Handle empty deck scenario
            if not getattr(mw.reviewer, 'card', None):
                self.unburyAllHeld()
                if mw.reviewer: mw.reviewer.nextCard()
                self.heldCards.clear()
                tooltip("Deck empty: returned cards immediately", period=2500)
            else:
                count = len(self.heldCards)
                tooltip(f"Requeued ({count} cards hidden)", period=2000)

        except:
            traceback.print_exc()
            tooltip("Critical error during requeue", period=2000)

requeueManager = ReQueueManager()

class DashboardDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ReQueue Settings")
        self.resize(500, 450)
        self.cfg = requeueManager.config.copy()
        self.recording = False
        self.buildUI()
    
    def keyPressEvent(self, event):
        if not self.recording:
            super().keyPressEvent(event)
            return
        
        key = event.key()
        mods = event.modifiers()
        
        if key in (Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta):
            return
        
        keyText = QKeySequence(key).toString()
        parts = []
        
        if mods & Qt.KeyboardModifier.ControlModifier: parts.append("Ctrl")
        if mods & Qt.KeyboardModifier.AltModifier: parts.append("Alt")
        if mods & Qt.KeyboardModifier.ShiftModifier: parts.append("Shift")
        if mods & Qt.KeyboardModifier.MetaModifier: parts.append("Meta")
        if keyText: parts.append(keyText)
        
        self.shortcutEdit.setText("+".join(parts))
        self.stopRecording()
    
    def startRecording(self):
        self.recording = True
        self.recordBtn.setText("Press keys...")
        self.recordBtn.setStyleSheet("background-color: #d32f2f; color: white;")
        self.shortcutEdit.clear()
    
    def stopRecording(self):
        self.recording = False
        self.recordBtn.setText("Record")
        self.recordBtn.setStyleSheet("")
    
    def doSave(self):
        if self.recording: self.stopRecording()
        requeueManager.config["cooldownDistance"] = self.cooldownSpin.value()
        requeueManager.config["shortcutKey"] = self.shortcutEdit.text()
        requeueManager.saveConfig()
        refreshShortcut()
        tooltip("Saved", period=1000)
        self.accept()
        
    def buildUI(self):
        layout = QVBoxLayout()
        
        infoBox = QGroupBox("Info")
        l = QVBoxLayout()
        l.addWidget(QLabel("Undo review -> Bury card -> Auto-unbury after cooldown."))
        infoBox.setLayout(l)
        layout.addWidget(infoBox)
        
        settingsBox = QGroupBox("Configuration")
        sl = QVBoxLayout()
        
        # Cooldown
        cl = QHBoxLayout()
        cl.addWidget(QLabel("Cooldown Distance:"))
        self.cooldownSpin = QSpinBox()
        self.cooldownSpin.setRange(1, 999)
        self.cooldownSpin.setValue(self.cfg.get("cooldownDistance", 15))
        cl.addWidget(self.cooldownSpin)
        cl.addStretch()
        sl.addLayout(cl)
        
        # Shortcut
        scl = QHBoxLayout()
        scl.addWidget(QLabel("Shortcut:"))
        self.shortcutEdit = QLineEdit()
        self.shortcutEdit.setText(self.cfg.get("shortcutKey", "Ctrl+Shift+U"))
        self.shortcutEdit.setReadOnly(True) 
        scl.addWidget(self.shortcutEdit)
        self.recordBtn = QPushButton("Record")
        self.recordBtn.clicked.connect(self.startRecording)
        scl.addWidget(self.recordBtn)
        sl.addLayout(scl)
        
        settingsBox.setLayout(sl)
        layout.addWidget(settingsBox)
        
        # Buttons
        btns = QHBoxLayout()
        save = QPushButton("Save")
        save.clicked.connect(self.doSave)
        close = QPushButton("Cancel")
        close.clicked.connect(self.reject)
        btns.addStretch()
        btns.addWidget(save)
        btns.addWidget(close)
        layout.addLayout(btns)
        
        self.setLayout(layout)

def onProfileWillClose():
    requeueManager.resetSession()

def openDashboard():
    dlg = DashboardDialog(mw)
    dlg.exec()

def refreshShortcut():
    if requeueManager.shortcutInstance:
        requeueManager.shortcutInstance.setEnabled(False)
        requeueManager.shortcutInstance.setParent(None)
        requeueManager.shortcutInstance = None
        
    seq = requeueManager.config.get("shortcutKey", "Ctrl+Shift+U")
    if not seq.strip(): return
    try:
        sc = QShortcut(QKeySequence(seq), mw)
        sc.setContext(Qt.ShortcutContext.ApplicationShortcut)
        sc.activated.connect(requeueManager.performUndoAndReshuffle)
        requeueManager.shortcutInstance = sc
    except:
        print(f"ReQueue: Invalid shortcut {seq}")

def setupMenu():
    try:
        a = QAction("ReQueue Settings", mw)
        a.triggered.connect(openDashboard)
        mw.form.menuTools.addAction(a)
    except: pass

gui_hooks.reviewer_did_answer_card.append(requeueManager.onAnswered)
gui_hooks.profile_will_close.append(onProfileWillClose)
gui_hooks.main_window_did_init.append(refreshShortcut)
gui_hooks.main_window_did_init.append(setupMenu)
