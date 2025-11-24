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
        pass
