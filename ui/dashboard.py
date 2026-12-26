import collections
import threading
from pathlib import Path
import json

from gi.repository import Gtk, Adw, Gdk, GLib
from hardware import backend as hw

CSS = """
window { background: #12171d; color: #eef4f7; }
headerbar { background: #161d25; }
.sidebar { background: #171e26; padding: 16px; }
.brand { font-weight: 800; font-size: 18px; color: #71eff2; }
.page-title { font-size: 28px; font-weight: 800; }
.section-title { font-size: 19px; font-weight: 700; }
.muted { color: #a6b6c1; }
.metric { background: #1c2630; border: 1px solid #2b3b47; border-radius: 14px; padding: 16px; }
.metric-value { font-weight: 800; font-size: 29px; color: #81f0f3; }
.panel { background: #1c2630; border: 1px solid #2b3b47; border-radius: 14px; padding: 18px; }
button.nav { padding: 12px; margin-bottom: 4px; }
button.nav:checked { background: #23404a; color: #95f6f7; }
button.suggested-action { background: #6fe5e7; color: #10262c; }
progressbar trough { min-height: 6px; background: #33434d; border-radius: 6px; }
progressbar progress { background: #72e9eb; border-radius: 6px; }
"""
MODE_NAMES = {"low-power": "Eco", "quiet": "Quiet", "balanced": "Balanced",
              "balanced-performance": "Performance", "performance": "Turbo / highest"}
SCHEMES = {"Cyan": ["00ffff"]*4, "Ice": ["0066ff","00caff","92ffff","0066ff"],
           "Aurora": ["6b36ff","00c9ff","00ff9c","7d4cff"],
           "Ember": ["ff2200","ff7700","ffb000","ff4400"],
           "Violet": ["aa44ff"]*4, "White": ["ffffff"]*4}
CONFIG = Path.home() / ".config/predator-control/schemes.json"

def box(vertical=True, gap=12, css=None):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=gap)
    if css:
        b.add_css_class(css)
    return b

def label(value="", css=None, wrap=False):
    l = Gtk.Label(label=value, xalign=0)
    l.set_wrap(wrap)
    if css:
        l.add_css_class(css)
    return l

def button(text, callback, css=None):
    b = Gtk.Button(label=text)
    b.connect("clicked", callback)
    if css:
        b.add_css_class(css)
    return b

def fmt(value, suffix="", decimals=0):
    return "—" if value is None else f"{value:,.{decimals}f}{suffix}"

def mode_name(s):
    return MODE_NAMES.get(s, s or "Unavailable")

class Metric(Gtk.Box):
    def __init__(self, title, detail="", history=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.add_css_class("metric")
        self.set_hexpand(True)
        self.append(label(title, "muted"))
        self.value = label("—", "metric-value")
        self.append(self.value)
        self.detail = label(detail, "muted", True)
        self.append(self.detail)
        self.values = collections.deque(maxlen=36)
        self.chart = None
        if history:
            self.chart = Gtk.DrawingArea()
            self.chart.set_content_height(42)
            self.chart.set_draw_func(self.draw)
            self.append(self.chart)

    def update(self, value, detail=None, sample=None):
        self.value.set_text(value)
        if detail is not None:
            self.detail.set_text(detail)
        if self.chart is not None:
            self.values.append(sample)
            self.chart.queue_draw()

    def draw(self, area, cr, w, h):
        points = list(self.values)
        cr.set_source_rgba(.42, .75, .80, .20)
        cr.set_line_width(1)
        for p in (.25, .75):
            cr.move_to(0, h*p)
            cr.line_to(w,h*p)
        cr.stroke()
        valid = [v for v in points if v is not None]
        if len(valid) < 2:
            return
        lo, hi = min(valid), max(valid)
        span = max((hi-lo), 8)
        cr.set_source_rgb(.44, .91, .93)
        cr.set_line_width(2)
        started = False
        for i, v in enumerate(points):
            if v is None:
                if started: cr.stroke()
                started = False
                continue
            x = i*w/max(1,len(points)-1)
            y = h-4-(v-lo)*(h-8)/span
            if started:
                cr.line_to(x,y)
            else:
                cr.move_to(x,y)
                started = True
        cr.stroke()

class Dashboard(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Predator Control Center", default_width=1080, default_height=735)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.polling = False
        self.busy = False
        self.closed = False
        self.loaded_rgb = False
        self.data = {}
        self.schemes = dict(SCHEMES)
        try:
            extra = json.loads(CONFIG.read_text())
            self.schemes.update({n:c for n,c in extra.items() if isinstance(n,str) and isinstance(c,list) and len(c)==4 and all(isinstance(x,str) and hw.HEX.fullmatch(x) for x in c)})
        except (OSError, ValueError, AttributeError):
            pass
        self.actions = []
        self.connect("close-request", self.on_close)

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        header.set_title_widget(label("Predator Control", "brand"))
        toolbar.add_top_bar(header)
        self.toast = Adw.ToastOverlay()
        self.toast.set_child(toolbar)
        self.set_content(self.toast)
        root = box(False, 0)
        toolbar.set_content(root)
        sidebar = box(True, 6, "sidebar")
        sidebar.set_size_request(205, -1)
        root.append(sidebar)
        sidebar.append(label("PREDATOR", "brand"))
        self.model_label = label("PHN16S-71", "muted", True)
        sidebar.append(self.model_label)
        sidebar.append(Gtk.Separator())
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        root.append(self.stack)
        self.nav = []
        for name, title, builder in [
            ("overview", "Overview", self.build_overview),
            ("performance", "Performance", self.build_performance),
            ("lighting", "Keyboard RGB", self.build_lighting),
            ("system", "System", self.build_system)]:
            page = builder()
            scroller = Gtk.ScrolledWindow()
            scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroller.set_child(page)
            self.stack.add_named(scroller, name)
            nav = Gtk.ToggleButton(label=title)
            nav.add_css_class("nav")
            if self.nav: nav.set_group(self.nav[0])
            nav.connect("toggled", self.switch, name)
            self.nav.append(nav)
            sidebar.append(nav)
        self.nav[0].set_active(True)
        spacer = Gtk.Box(vexpand=True)
        sidebar.append(spacer)
        self.side_status = label("Reading hardware…", "muted", True)
        sidebar.append(self.side_status)
        self.timer = GLib.timeout_add_seconds(3, self.refresh)
        self.refresh()

    def on_close(self, *args):
        self.closed = True
        GLib.source_remove(self.timer)
        return False

    def switch(self, b, name):
        if b.get_active():
            self.stack.set_visible_child_name(name)

    def page(self, title, description=None):
        p = box(True, 17)
        p.set_margin_top(24); p.set_margin_bottom(24)
        p.set_margin_start(26); p.set_margin_end(26)
        p.append(label(title, "page-title"))
        if description:
            p.append(label(description, "muted", True))
        return p

    def panel(self, title=None):
        p = box(True, 12, "panel")
        if title: p.append(label(title, "section-title"))
        return p

    def act(self, name, callback, css=None):
        b = button(name, callback, css)
        self.actions.append(b)
        return b

    def build_overview(self):
        p = self.page("Overview", "Live hardware telemetry")
        self.profile_card = self.panel("Active modes")
        self.mode_text = label("Reading profiles…", "metric-value", True)
        self.profile_card.append(self.mode_text)
        p.append(self.profile_card)
        self.metrics = {}
        for specs in [
            [("cpu","CPU package","Temperature",True), ("gpu","GPU","Temperature",True)],
            [("fan1","Fan 1","Actual fan speed",True), ("fan2","Fan 2","Actual fan speed",True)],
            [("ram","Memory","System RAM",False), ("battery","Battery","Charge and health",False)]]:
            r = box(False)
            for key,title,detail,chart in specs:
                self.metrics[key] = Metric(title,detail,chart)
                r.append(self.metrics[key])
            p.append(r)
        self.poll_gpu = Gtk.CheckButton(label="Monitor NVIDIA GPU (may keep it awake)")
        self.poll_gpu.set_active(True)
        p.append(self.poll_gpu)
        return p

    def build_performance(self):
        p = self.page("Performance", "Acer firmware cooling mode and Ubuntu power policy are separate controls.")
        a = self.panel("Acer hardware profile")
        self.current_hardware = label("Reading…", "metric-value")
        a.append(self.current_hardware)
        self.hw_select = Gtk.DropDown.new_from_strings([f"{mode_name(x)}  ·  {x}" for x in hw.PROFILES])
        a.append(self.hw_select)
        self.hw_btn = self.act("Apply hardware mode", lambda _: self.apply_hardware(), "suggested-action")
        a.append(self.hw_btn)
        a.append(label("Administrator authentication is required. The firmware controls fans automatically.", "muted", True))
        p.append(a)
        u = self.panel("Ubuntu power profile")
        self.current_ubuntu = label("Reading…", "metric-value")
        u.append(self.current_ubuntu)
        self.ubuntu_select = Gtk.DropDown.new_from_strings(list(hw.UBUNTU_PROFILES))
        u.append(self.ubuntu_select)
        u.append(self.act("Apply Ubuntu mode", lambda _: self.do_work("Ubuntu profile", hw.set_ubuntu, hw.UBUNTU_PROFILES[self.ubuntu_select.get_selected()]), "suggested-action"))
        p.append(u)
        c = self.panel("Cooling")
        self.cooling = label("Reading fan speeds…", wrap=True)
        c.append(self.cooling)
        c.append(label("Manual fan curves and maximum-RPM override are not exposed by the current stock driver. Changing profiles may increase both cooling and power draw.", "muted", True))
        p.append(c)
        p.append(label("Your existing boot service selects the hardware performance profile on restart. This app changes the current session only; firmware may also change it on AC/battery transitions.", "muted", True))
        return p

    def build_lighting(self):
        p = self.page("Keyboard RGB", "Four zones • static colors and controller-native animations")
        current = self.panel("Last saved lighting command")
        self.rgb_saved = label("Reading…", "muted", True)
        current.append(self.rgb_saved)
        r = box(False)
        r.append(self.act("Restore last", lambda _: self.do_work("Restore lighting",hw.rgb_action,"restore")))
        r.append(self.act("Lights off", lambda _: self.do_work("Lights off",hw.rgb_action,"off")))
        current.append(r)
        p.append(current)

        static = self.panel("Colors & brightness")
        self.colors = []
        r = box(False)
        for i in range(4):
            col = box(True, 5)
            col.set_hexpand(True)
            col.append(label(f"Zone {i+1}", "muted"))
            cb = Gtk.ColorButton()
            cb.set_title(f"Zone {i+1} color")
            rgba = Gdk.RGBA()
            rgba.parse("#00ffff")
            cb.set_rgba(rgba)
            cb.set_hexpand(True)
            col.append(cb)
            self.colors.append(cb)
            r.append(col)
        static.append(r)
        self.brightness = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,0,100,1)
        self.brightness.set_value(90); self.brightness.set_digits(0); self.brightness.set_draw_value(True)
        static.append(label("Brightness (%)"))
        static.append(self.brightness)
        static.append(self.act("Apply four-zone colors", lambda _: self.do_work("Keyboard colors",hw.set_rgb,self.bright(),self.get_colors()),"suggested-action"))
        p.append(static)

        schemes = self.panel("Color schemes")
        self.scheme_options = Gtk.ComboBoxText()
        for name in self.schemes: self.scheme_options.append_text(name)
        self.scheme_options.set_active(0)
        schemes.append(self.scheme_options)
        r = box(False)
        r.append(self.act("Apply scheme",self.apply_scheme,"suggested-action"))
        r.append(button("Load into editor",self.load_scheme))
        schemes.append(r)
        r = box(False)
        self.scheme_entry = Gtk.Entry(placeholder_text="Name a custom scheme",hexpand=True)
        r.append(self.scheme_entry)
        r.append(button("Save colors",self.save_scheme))
        schemes.append(r)
        p.append(schemes)

        anim = self.panel("Animation")
        self.effect_type = Gtk.DropDown.new_from_strings(["Controller-native", "Software"])
        self.effect_name = Gtk.ComboBoxText()
        self.effect_type.connect("notify::selected", self.effects_changed)
        anim.append(self.effect_type); anim.append(self.effect_name)
        self.effects_changed()
        self.speed = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,0,10,1)
        self.speed.set_value(5); self.speed.set_digits(0); self.speed.set_draw_value(True)
        anim.append(label("Native speed (0–10)"))
        anim.append(self.speed)
        anim.append(self.act("Start animation",self.apply_effect,"suggested-action"))
        anim.append(label("Uses the brightness above; color-aware effects use zone 1. Native effects run on the controller. Software effects may use a background process.", "muted", True))
        p.append(anim)
        return p

    def build_system(self):
        p = self.page("System")
        self.system_panel = self.panel("Hardware & firmware")
        self.sys_labels = {}
        for name in ("Model","Kernel","BIOS","Driver","GPU","GPU power","VRAM","Battery","Battery health","Charge cycles","SSD temperatures","Acer temperature sensors"):
            r = box(False,8)
            l = label(name,"muted")
            l.set_size_request(170,-1)
            r.append(l)
            val = label("—",wrap=True)
            val.set_hexpand(True)
            r.append(val)
            self.sys_labels[name] = val
            self.system_panel.append(r)
        p.append(self.system_panel)
        info = self.panel("Keyboard shortcut")
        info.append(label("Predator logo → opens this application. The separate mode button is not detected by the current Linux driver.",wrap=True))
        p.append(info)
        return p

    def bright(self): return int(self.brightness.get_value())
    def get_colors(self):
        out = []
        for cb in self.colors:
            c = cb.get_rgba()
            out.append("".join(f"{round(v*255):02x}" for v in (c.red,c.green,c.blue)))
        return out

    def put_colors(self, colors):
        for cb,c in zip(self.colors,colors):
            rgba = Gdk.RGBA()
            rgba.parse("#"+c)
            cb.set_rgba(rgba)

    def load_scheme(self, *_):
        name = self.scheme_options.get_active_text()
        if name in self.schemes: self.put_colors(self.schemes[name])

    def apply_scheme(self,*_):
        self.load_scheme()
        self.do_work("Color scheme",hw.set_rgb,self.bright(),self.get_colors())

    def save_scheme(self,*_):
        name = self.scheme_entry.get_text().strip()
        if not name or len(name)>60 or name in SCHEMES:
            self.message("Enter a new scheme name, up to 60 characters.")
            return
        colors = self.get_colors()
        candidate = dict(self.schemes)
        candidate[name] = colors
        try:
            CONFIG.parent.mkdir(parents=True,exist_ok=True)
            temporary = CONFIG.with_suffix(".tmp")
            temporary.write_text(json.dumps({n:c for n,c in candidate.items() if n not in SCHEMES}, indent=2))
            temporary.replace(CONFIG)
        except OSError as e:
            self.message(str(e)); return
        if name not in self.schemes: self.scheme_options.append_text(name)
        self.schemes = candidate
        self.scheme_options.set_active(list(self.schemes).index(name))
        self.message("Color scheme saved.")

    def effects_changed(self,*_):
        self.effect_name.remove_all()
        options = hw.NATIVE if self.effect_type.get_selected()==0 else hw.EFFECTS
        for name in sorted(options): self.effect_name.append_text(name)
        self.effect_name.set_active(0)

    def apply_effect(self,*_):
        self.do_work("Animation",hw.set_effect,self.effect_name.get_active_text(),self.bright(),self.get_colors()[0],self.effect_type.get_selected()==0,int(self.speed.get_value()))

    def apply_hardware(self):
        mode = hw.PROFILES[self.hw_select.get_selected()]
        self.do_work("Hardware profile",hw.set_hardware,mode)

    def message(self,text):
        if not self.closed: self.toast.add_toast(Adw.Toast.new(str(text)))

    def set_busy(self,busy):
        self.busy = busy
        for b in self.actions: b.set_sensitive(not busy)
        if not busy:
            self.hw_btn.set_sensitive(Path(hw.HELPER).is_file() and bool(self.data.get("choices")))

    def do_work(self,title,func,*args):
        if self.busy: return
        self.set_busy(True)
        self.side_status.set_text(title+"…")
        def worker():
            err = None
            try: func(*args)
            except Exception as e: err = str(e)
            GLib.idle_add(self.work_done,title,err)
        threading.Thread(target=worker,daemon=True).start()

    def work_done(self,title,err):
        if self.closed: return False
        self.set_busy(False)
        self.message(f"{title}: {err}" if err else f"{title} applied.")
        self.refresh()
        return False

    def refresh(self):
        if self.closed: return False
        if self.polling or self.busy: return True
        self.polling = True
        gpu = self.poll_gpu.get_active()
        def worker():
            try: data,err=hw.snapshot(gpu),None
            except Exception as e: data,err={},str(e)
            GLib.idle_add(self.show_data,data,err)
        threading.Thread(target=worker,daemon=True).start()
        return True

    def show_data(self,d,err):
        self.polling = False
        if self.closed: return False
        if err:
            self.side_status.set_text("Monitoring error: "+err)
            return False
        if self.busy: return False
        first = not self.data
        self.data = d
        cpu,gpu,f1,f2 = (d.get(k) for k in ("cpu_temp","gpu_temp","fan1","fan2"))
        m = self.metrics
        m["cpu"].update(fmt(cpu," °C"),fmt(d.get("cpu_load"),"%")+" utilization",cpu)
        m["gpu"].update(fmt(gpu," °C"),fmt(d.get("gpu_load"),"%")+" utilization" if self.poll_gpu.get_active() else "Monitoring paused",gpu)
        m["fan1"].update(fmt(f1," RPM"),"Automatic firmware control",f1)
        m["fan2"].update(fmt(f2," RPM"),"Automatic firmware control",f2)
        m["ram"].update(fmt(d.get("ram_used")," GB",1), "of "+fmt(d.get("ram_total")," GB",1))
        m["battery"].update(fmt(d.get("battery_percent"),"%"),d.get("battery_status") or "Unavailable")
        profile=d.get("profile")
        ubuntu=d.get("ubuntu_profile")
        self.mode_text.set_text(f"{mode_name(profile)}  /  Ubuntu: {ubuntu or 'Unavailable'}")
        self.current_hardware.set_text(f"{mode_name(profile)} ({profile})" if profile else "Unavailable")
        self.current_ubuntu.set_text(ubuntu or "Unavailable")
        self.cooling.set_text(f"Fan 1: {fmt(f1,' RPM')}   •   Fan 2: {fmt(f2,' RPM')}")
        if first:
            if profile in hw.PROFILES: self.hw_select.set_selected(hw.PROFILES.index(profile))
            if ubuntu in hw.UBUNTU_PROFILES: self.ubuntu_select.set_selected(hw.UBUNTU_PROFILES.index(ubuntu))
        self.hw_btn.set_sensitive(Path(hw.HELPER).is_file() and bool(d.get("choices")))
        rgb=d.get("rgb",{})
        self.rgb_saved.set_text((rgb.get("saved") or "Unavailable") + "  •  " + (rgb.get("daemon") or "daemon state unavailable"))
        if not self.loaded_rgb:
            saved = hw.static_state(rgb.get("saved"))
            if saved:
                self.brightness.set_value(saved[0]); self.put_colors(saved[1])
            self.loaded_rgb=True
        sysvals = {
            "Model":d.get("model"),"Kernel":d.get("kernel"),"BIOS":d.get("bios"),"Driver":d.get("driver"),
            "GPU":d.get("name"),"GPU power":fmt(d.get("gpu_power")," W",1),
            "VRAM":fmt(d.get("vram_used")," MiB")+" / "+fmt(d.get("vram_total")," MiB"),
            "Battery":fmt(d.get("battery_percent"),"%")+" • "+(d.get("battery_status") or "Unavailable"),
            "Battery health":fmt(d.get("battery_health"),"%",1),"Charge cycles":fmt(d.get("battery_cycles")),
            "SSD temperatures":" / ".join(fmt(v," °C",1) for v in d.get("ssd_temps",[])),
            "Acer temperature sensors":" / ".join(fmt(v," °C") for v in d.get("acer_temps",[]))}
        for key,val in sysvals.items(): self.sys_labels[key].set_text(val or "—")
        self.model_label.set_text(d.get("model") or "PHN16S-71")
        self.side_status.set_text("Live • "+(d.get("driver") or "Driver unavailable"))
        return False
