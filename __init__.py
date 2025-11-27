'''
ReQueue Add-on
Author: MK
Version: 3.9.0
'''
from aqt import mw, gui_hooks
from aqt.qt import *
from .manager import reQueueManager
from .gui import openDashboard

def onProfileWillClose():
    reQueueManager.resetSession()
