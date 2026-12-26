"""No writes during monitoring; all commands use fixed argv lists."""
import csv
import json
import os
from pathlib import Path
import re
import shlex
import subprocess

PROFILE = Path("/sys/firmware/acpi/platform_profile")
CHOICES = Path("/sys/firmware/acpi/platform_profile_choices")
PROFILES = ("low-power", "quiet", "balanced", "balanced-performance", "performance")
UBUNTU_PROFILES = ("power-saver", "balanced", "performance")
HELPER = "/usr/local/libexec/predator-control-profile"
KBRGB = "/usr/local/bin/kbrgb"
NATIVE = {"breathe", "neon", "wave", "zoom", "meteor", "twinkle"}
EFFECTS = {"rainbow", "aurora", "ocean", "fire", "snake", "ripple", "prism", "matrix", "candle", "breathe"}
HEX = re.compile(r"^[0-9a-fA-F]{6}$")


def read(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None


def run(args, timeout=5):
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout or f"Exit {result.returncode}").strip())
    return result.stdout.strip()


def optional(args, timeout=5):
    try:
        return run(args, timeout)
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        return None


def number(value):
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def first_sensor(data, prefix):
    return next((v for k, v in data.items() if k.startswith(prefix)), {})


def sensor_value(chip, group, field=None):
    values = chip.get(group, {})
    if field:
        return number(values.get(field))
    return next((number(v) for k, v in values.items() if k.endswith("_input")), None)


def parse_sensors(raw):
    try:
        chips = json.loads(raw or "{}")
    except (ValueError, TypeError):
        chips = {}
    acer = first_sensor(chips, "acer-")
    cpu = first_sensor(chips, "coretemp-")
    drives = [sensor_value(v, "Composite") for k, v in chips.items() if k.startswith("nvme-")]
    return {
        "fan1": sensor_value(acer, "fan1"), "fan2": sensor_value(acer, "fan2"),
        "cpu_temp": sensor_value(cpu, "Package id 0"),
        "acer_temps": [sensor_value(acer, f"temp{i}") for i in (1, 2, 3)],
        "ssd_temps": [v for v in drives if v is not None],
    }


def parse_gpu(raw):
    fields = ("name", "gpu_temp", "gpu_load", "vram_used", "vram_total", "gpu_power", "gpu_limit")
    rows = list(csv.reader((raw or "").splitlines(), skipinitialspace=True))
    if not rows or len(rows[0]) != len(fields):
        return {}
    row = rows[0]
    return dict(zip(fields, [row[0]] + [number(v) for v in row[1:]]))


def battery():
    out = {}
    for p in Path("/sys/class/power_supply").glob("*"):
        if read(p / "type") != "Battery":
            continue
        out["battery_percent"] = number(read(p / "capacity"))
        out["battery_status"] = read(p / "status")
        out["battery_cycles"] = number(read(p / "cycle_count"))
        for stem in ("energy", "charge"):
            full = number(read(p / (stem + "_full")))
            design = number(read(p / (stem + "_full_design")))
            if full is not None and design:
                out["battery_health"] = 100 * full / design
                break
        break
    return out


def rgb_state():
    raw = optional([KBRGB, "status"])
    if raw is None:
        return {}
    return {key.strip(): value.strip() for line in raw.splitlines() if ":" in line
            for key, value in [line.split(":", 1)] if key.strip()}


def static_state(saved):
    """Return (brightness, colors) if saved command uses static hex colors."""
    try:
        parts = shlex.split(saved or "")
        brightness = 100
        if parts[:1] == ["-b"]:
            brightness = int(parts[1])
            parts = parts[2:]
        if len(parts) in (1, 4) and all(HEX.fullmatch(c) for c in parts):
            return max(0, min(100, brightness)), parts * 4 if len(parts) == 1 else parts
    except (ValueError, IndexError):
        pass
    return None


def snapshot(gpu_enabled=True):
    data = parse_sensors(optional(["sensors", "-j"]))
    data["profile"] = read(PROFILE)
    data["choices"] = (read(CHOICES) or "").split()
    data["ubuntu_profile"] = optional(["powerprofilesctl", "get"])
    data["model"] = read("/sys/class/dmi/id/product_name")
    data["bios"] = read("/sys/class/dmi/id/bios_version")
    data["kernel"] = os.uname().release
    data["driver"] = "acer_wmi" if Path("/sys/module/acer_wmi").exists() else (
        "linuwu_sense" if Path("/sys/module/linuwu_sense").exists() else "Unavailable")
    data.update(battery())
    try:
        import psutil
        data["cpu_load"] = psutil.cpu_percent(interval=0.12)
        mem = psutil.virtual_memory()
        data["ram_used"] = (mem.total - mem.available) / 1024**3
        data["ram_total"] = mem.total / 1024**3
    except (ImportError, OSError):
        pass
    if gpu_enabled:
        data.update(parse_gpu(optional(["nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw,power.limit", "--format=csv,noheader,nounits"], 5)))
    data["rgb"] = rgb_state()
    return data


def set_hardware(mode):
    if mode not in PROFILES or mode not in (read(CHOICES) or "").split():
        raise ValueError("Unsupported hardware profile")
    if not Path(HELPER).is_file():
        raise RuntimeError("Hardware-profile helper not installed. See README.md.")
    run(["pkexec", HELPER, mode], timeout=120)
    actual = read(PROFILE)
    if actual != mode:
        raise RuntimeError(f"Requested {mode}; hardware reports {actual or 'unavailable'}.")


def set_ubuntu(mode):
    if mode not in UBUNTU_PROFILES:
        raise ValueError("Unsupported Ubuntu profile")
    run(["powerprofilesctl", "set", mode], timeout=30)
    actual = optional(["powerprofilesctl", "get"])
    if actual != mode:
        raise RuntimeError(f"Requested {mode}; Ubuntu reports {actual or 'unavailable'}.")


def set_rgb(brightness, colors):
    if len(colors) not in (1, 4) or any(not HEX.fullmatch(c) for c in colors):
        raise ValueError("Use one or four RRGGBB colors.")
    if not 0 <= brightness <= 100:
        raise ValueError("Brightness must be 0–100.")
    run([KBRGB, "-b", str(brightness), *colors], timeout=15)


def set_effect(name, brightness, color, native=True, speed=5):
    if not 0 <= brightness <= 100 or not HEX.fullmatch(color):
        raise ValueError("Invalid brightness or color.")
    if native:
        if name not in NATIVE or not 0 <= speed <= 10:
            raise ValueError("Invalid native effect or speed.")
        args = [KBRGB, "-b", str(brightness), "-s", str(speed), "native", name]
        if name in {"breathe", "meteor", "twinkle"}:
            args.append(color)
    else:
        if name not in EFFECTS:
            raise ValueError("Unknown software effect.")
        args = [KBRGB, "-b", str(brightness), name]
        if name in {"snake", "ripple", "breathe"}:
            args.append(color)
    run(args, timeout=15)


def rgb_action(action):
    if action not in {"restore", "off"}:
        raise ValueError("Invalid action")
    run([KBRGB, action], timeout=15)
