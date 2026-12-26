#!/usr/bin/python3
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw
from ui.dashboard import Dashboard

class PredatorControl(Adw.Application):
    def __init__(self):
        super().__init__(application_id="com.predator.control")
    def do_activate(self):
        window = self.get_active_window()
        if window is None:
            Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
            window = Dashboard(self)
        window.present()

if __name__ == "__main__":
    PredatorControl().run()
