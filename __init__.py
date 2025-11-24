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
        pass
