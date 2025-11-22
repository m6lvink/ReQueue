'''
ReQueue Add-on
Author: MK
'''
from aqt import mw, gui_hooks
from aqt.qt import *
from aqt.utils import tooltip, openLink
import json
import os
import sys

# Multi-card tracking
heldCards = []  # List of tuples: (card_id, original_queue, buried_at_count)
reviewCount = 0  # Total cards reviewed in session

addonPath = os.path.dirname(__file__)
configFile = os.path.join(addonPath, "user_config.json")

def getDefaultShortcut():
    return "Ctrl+Shift+U"

def loadConfig():
    if os.path.exists(configFile):
        try:
            with open(configFile, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return {"cooldownDistance": 15, "shortcutKey": getDefaultShortcut()}

def saveConfig(cfg):
    try:
        with open(configFile, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except:
        pass

def unburyCard(card_id, target_queue):
    if target_queue is None:
        return False
    try:
        card = mw.col.get_card(card_id)
        if card.queue in (-2, -3):
            card.queue = target_queue
            mw.col.update_card(card)
            return True
    except:
        pass
    return False

def onAnswered(reviewer, card, ease):
    global heldCards, reviewCount
    
    if not hasattr(mw, 'lastReviewedCid'):
        mw.lastReviewedCid = None
    mw.lastReviewedCid = card.id
    
    reviewCount += 1
    
    # Check all held cards and unbury if ready
    cfg = loadConfig()
    cooldown = cfg.get("cooldownDistance", 15)
    
    cards_to_remove = []
    did_unbury = False

    for i, (card_id, orig_queue, buried_at) in enumerate(heldCards):
        cards_since = reviewCount - buried_at
        if cards_since >= cooldown:
            if unburyCard(card_id, orig_queue):
                did_unbury = True
            cards_to_remove.append(i)

    # Remove unburied cards from list (reverse order to preserve indices)
    for i in reversed(cards_to_remove):
        heldCards.pop(i)
    
    # Only reset the collection once, outside the loop
    if did_unbury:
        try:
            mw.col.reset()
        except:
            pass

def undoAndReshuffle():
    global heldCards, reviewCount
    
    if not mw.reviewer:
        tooltip("Must be in review mode", period=1500)
        return
    
    if not hasattr(mw, 'lastReviewedCid') or not mw.lastReviewedCid:
        tooltip("No card to requeue", period=1500)
        return
    
    try:
        status = mw.col.undo_status()
        if not status or not status.undo:
            tooltip("Nothing to undo", period=1500)
            return
    except:
        tooltip("Nothing to undo", period=1500)
        return
    
    cfg = loadConfig()
    cooldown = cfg.get("cooldownDistance", 15)
    card_id = mw.lastReviewedCid
    
    # Check if card already in held list
    for held_id, orig_queue, buried_at in heldCards:
        if held_id == card_id:
            cards_since = reviewCount - buried_at
            remaining = max(0, cooldown - cards_since)
            tooltip(f"Already requeued, will reappear in {remaining} cards", period=2000)
            return
    
    try:
        mw.col.undo()
    except:
        tooltip("Failed to undo", period=1500)
        return
    
    try:
        card = mw.col.get_card(card_id)
        saved_queue = card.queue
        
        if saved_queue in (-1, -2, -3):
            tooltip("Card already buried or suspended", period=1500)
            return
        
        card.queue = -2
        mw.col.update_card(card)
    except:
        tooltip("Failed to bury card", period=1500)
        return
    
    # add to held cards list
    heldCards.append((card_id, saved_queue, reviewCount))
    
    try:
        mw.col.reset()
    except:
        pass
    
    try:
        mw.reviewer.nextCard()
    except:
        pass
    
    if not getattr(mw.reviewer, 'card', None):
        # No more cards, unbury all immediately
        for card_id, orig_queue, _ in heldCards:
            unburyCard(card_id, orig_queue)
        try:
            mw.col.reset()
            mw.reviewer.nextCard()
        except:
            pass
        heldCards.clear()
        tooltip("Cards requeued (no other cards)", period=2500)
    else:
        num_held = len(heldCards)
        if num_held == 1:
            tooltip(f"Card requeued - will reappear after {cooldown} cards", period=2500)
        else:
            tooltip(f"{num_held} cards requeued - will reappear after {cooldown} cards each", period=2500)

def clearOnContextChange(*args, **kwargs):
    global heldCards, reviewCount
    
    # Unbury all held cards
    for card_id, orig_queue, _ in heldCards:
        if unburyCard(card_id, orig_queue):
            try:
                mw.col.reset()
            except:
                pass
    
    heldCards.clear()
    reviewCount = 0

class DashboardDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ReQueue")
        self.resize(500, 400)
        self.cfg = loadConfig()
        self.recording = False
        self.buildUI()
    
    def keyPressEvent(self, event):
        if not self.recording:
            super().keyPressEvent(event)
            return
        
        key = event.key()
        modifiers = event.modifiers()
        
        if key in (Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta):
            return
        
        keyText = QKeySequence(key).toString()
        parts = []
        
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            parts.append("Ctrl")
        if modifiers & Qt.KeyboardModifier.AltModifier:
            parts.append("Alt")
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            parts.append("Shift")
        if modifiers & Qt.KeyboardModifier.MetaModifier:
            parts.append("Cmd" if sys.platform == "darwin" else "Meta")
        
        if keyText:
            parts.append(keyText)
        
        self.shortcutEdit.setText("+".join(parts))
        self.stopRecording()
    
    def startRecording(self):
        self.recording = True
        self.recordBtn.setText("Press keys...")
        self.recordBtn.setStyleSheet("background-color: #f44336; color: white; padding: 5px;")
        self.shortcutEdit.clear()
    
    def stopRecording(self):
        self.recording = False
        self.recordBtn.setText("Record")
        self.recordBtn.setStyleSheet("")
    
    def copyShortcut(self):
        shortcut = self.shortcutEdit.text()
        if shortcut:
            QApplication.clipboard().setText(shortcut)
            tooltip("Copied", period=1000)
    
    def triggerUndo(self):
        self.close()
        undoAndReshuffle()
    
    def buildUI(self):
        layout = QVBoxLayout()
        
        infoBox = QGroupBox()
        infoBox.setStyleSheet("QGroupBox { border: 1px solid #666; border-radius: 5px; margin-top: 10px; padding-top: 10px; }")
        infoLayout = QVBoxLayout()
        
        title = QLabel("ReQueue: Undo & Reshuffle")
        title.setStyleSheet("font-weight: bold; font-size: 14px;")
        infoLayout.addWidget(title)
        
        desc = QLabel("Undo accidentally revealed cards and reshuffle them back into your deck. Supports multiple cards per session.")
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #888; font-size: 11px;")
        infoLayout.addWidget(desc)
        
        infoLayout.addSpacing(10)
        
        likeLabel = QLabel("Enjoying this add-on?")
        likeLabel.setStyleSheet("font-weight: bold; font-size: 12px;")
        infoLayout.addWidget(likeLabel)
        
        reviewLabel = QLabel("Leave a review or share suggestions!")
        reviewLabel.setWordWrap(True)
        reviewLabel.setStyleSheet("color: #888; font-size: 11px;")
        infoLayout.addWidget(reviewLabel)
        
        linkBtn = QPushButton("Leave a Review / Suggestions")
        linkBtn.clicked.connect(lambda: openLink("https://ankiweb.net/shared/info/1247565211"))
        linkBtn.setStyleSheet("text-align: left; padding: 5px;")
        infoLayout.addWidget(linkBtn)
        
        infoBox.setLayout(infoLayout)
        layout.addWidget(infoBox)
        
        layout.addSpacing(15)
        
        actionBox = QGroupBox("Quick Action")
        actionLayout = QVBoxLayout()
        
        undoBtn = QPushButton("Undo and Reshuffle Last Card")
        undoBtn.clicked.connect(self.triggerUndo)
        undoBtn.setStyleSheet("padding: 8px; font-weight: bold;")
        actionLayout.addWidget(undoBtn)
        
        actionBox.setLayout(actionLayout)
        layout.addWidget(actionBox)
        
        layout.addSpacing(15)
        
        settingsBox = QGroupBox("Settings")
        settingsLayout = QVBoxLayout()
        
        cooldownLayout = QHBoxLayout()
        cooldownLabel = QLabel("Cooldown Distance:")
        cooldownLabel.setStyleSheet("font-weight: bold;")
        cooldownLayout.addWidget(cooldownLabel)
        
        self.cooldownSpin = QSpinBox()
        self.cooldownSpin.setMinimum(1)
        self.cooldownSpin.setMaximum(100)
        self.cooldownSpin.setValue(self.cfg.get("cooldownDistance", 15))
        cooldownLayout.addWidget(self.cooldownSpin)
        
        cooldownLayout.addWidget(QLabel("cards"))
        cooldownLayout.addStretch()
        settingsLayout.addLayout(cooldownLayout)
        
        cooldownDesc = QLabel("Cards to review before requeued cards reappear")
        cooldownDesc.setStyleSheet("color: #888; font-size: 10px; margin-left: 20px;")
        settingsLayout.addWidget(cooldownDesc)
        
        settingsLayout.addSpacing(10)
        
        shortcutLayout = QHBoxLayout()
        shortcutLabel = QLabel("Keyboard Shortcut:")
        shortcutLabel.setStyleSheet("font-weight: bold;")
        shortcutLayout.addWidget(shortcutLabel)
        
        self.shortcutEdit = QLineEdit()
        self.shortcutEdit.setText(self.cfg.get("shortcutKey", getDefaultShortcut()))
        self.shortcutEdit.setMaximumWidth(200)
        shortcutLayout.addWidget(self.shortcutEdit)
        
        self.recordBtn = QPushButton("Record")
        self.recordBtn.setMinimumWidth(70)
        self.recordBtn.clicked.connect(self.startRecording)
        shortcutLayout.addWidget(self.recordBtn)
        
        copyBtn = QPushButton("Copy")
        copyBtn.setMinimumWidth(50)
        copyBtn.clicked.connect(self.copyShortcut)
        shortcutLayout.addWidget(copyBtn)
        
        settingsLayout.addLayout(shortcutLayout)
        
        shortcutDesc = QLabel("Record or type manually (default: Ctrl+Shift+U, restart required)")
        shortcutDesc.setStyleSheet("color: #888; font-size: 10px; margin-left: 20px;")
        shortcutDesc.setWordWrap(True)
        settingsLayout.addWidget(shortcutDesc)
        
        settingsBox.setLayout(settingsLayout)
        layout.addWidget(settingsBox)
        
        layout.addSpacing(10)
        
        usageBox = QGroupBox("Usage")
        usageLayout = QVBoxLayout()
        
        usageText = QLabel(
            "1. Review cards normally\n"
            "2. If you accidentally reveal a card too early:\n"
            "   * Click a button (Again/Hard/Good/Easy)\n"
            "   * Immediately press Ctrl+Shift+U\n"
            "3. The card is undone and buried\n"
            "4. It reappears after the cooldown distance\n\n"
            "You can undo multiple cards. Each tracks its own cooldown."
        )
        usageText.setStyleSheet("font-size: 11px;")
        usageLayout.addWidget(usageText)
        
        usageBox.setLayout(usageLayout)
        layout.addWidget(usageBox)
        
        layout.addStretch()
        
        btnBox = QHBoxLayout()
        btnBox.addStretch()
        
        saveBtn = QPushButton("Save")
        saveBtn.clicked.connect(self.doSave)
        saveBtn.setDefault(True)
        
        closeBtn = QPushButton("Close")
        closeBtn.clicked.connect(self.reject)
        
        btnBox.addWidget(saveBtn)
        btnBox.addWidget(closeBtn)
        layout.addLayout(btnBox)
        
        self.setLayout(layout)
    
    def doSave(self):
        if self.recording:
            self.stopRecording()
        
        self.cfg["cooldownDistance"] = self.cooldownSpin.value()
        self.cfg["shortcutKey"] = self.shortcutEdit.text()
        
        saveConfig(self.cfg)
        tooltip("Saved. Restart Anki for shortcut changes.", period=2000)
        self.accept()

def openDashboard():
    dlg = DashboardDialog(mw)
    dlg.exec()

def setupShortcut():
    try:
        cfg = loadConfig()
        # IMPORTANT: Assign to mw to prevent Garbage Collection of the shortcut
        mw.requeue_shortcut = QShortcut(QKeySequence(cfg.get("shortcutKey", getDefaultShortcut())), mw)
        mw.requeue_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        mw.requeue_shortcut.activated.connect(undoAndReshuffle)
    except:
        pass

def setupMenu():
    try:
        action = QAction("ReQueue Settings", mw)
        action.triggered.connect(openDashboard)
        mw.form.menuTools.addAction(action)
    except:
        pass

gui_hooks.reviewer_did_answer_card.append(onAnswered)
gui_hooks.state_will_change.append(clearOnContextChange)
gui_hooks.profile_will_close.append(clearOnContextChange)
gui_hooks.main_window_did_init.append(setupShortcut)
gui_hooks.main_window_did_init.append(setupMenu)
