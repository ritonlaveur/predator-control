# Predator Control Center for Linux

A native, lightweight GTK 4 / Libadwaita application for monitoring and controlling compatible Acer Predator laptops. It brings hardware telemetry, firmware performance profiles and four-zone keyboard lighting into a single desktop application.

**Status:** early release, v0.1. Verified on one Acer Predator Helios Neo 16S AI (PHN16S-71) running Ubuntu. Other laptops are not validated.

This is an independent project, not an official Acer product or a replacement for Acer firmware.

## Screenshots

### Live hardware monitoring

![Overview](docs/images/overview.png)

### Performance and cooling

![Performance](docs/images/performance.png)

### Keyboard RGB customization

![Keyboard RGB](docs/images/keyboard-rgb.png)

### System information

![System](docs/images/system.png)

## Features

| Feature | v0.1 |
| --- | --- |
| CPU temperature, usage and system RAM | Supported |
| NVIDIA GPU temperature, usage, VRAM and power | Supported when NVIDIA utilities are working |
| Two fan RPM readings and recent history | Supported through Acer's hardware sensors |
| Acer firmware performance modes | Supported on PHN16S-71 with a compatible kernel driver |
| Ubuntu power profiles | Supported through power-profiles-daemon |
| Four-zone RGB, brightness, static schemes and animations | Supported through kbrgb |
| Custom named RGB schemes | Stored locally |
| Battery charge, health, cycle count and SSD temperatures | Shown where the hardware exposes them |
| Predator logo button launcher | Optional GNOME shortcut; validated on X11 |
| Manual fan curves, battery charge limit, MUX control | Not implemented |
| Physical rectangular thermal-mode button | Not working on the tested configuration |

No cloud account, API token, telemetry service, Python virtual environment or custom kernel module is required by this application. It reads local system interfaces and calls existing local utilities.

## Supported hardware and software

### Tested configuration

| Component | Tested setup |
| --- | --- |
| Laptop | Acer Predator Helios Neo 16S AI, DMI name `Predator PHN16S-71` |
| CPU | Intel Core Ultra 9 275HX |
| GPU | NVIDIA GeForce RTX 5070 Ti Laptop GPU |
| OS | Ubuntu 24.04, GNOME, X11 |
| Kernel | `7.0.0-56-generic` (observed on the test machine; not a minimum version) |
| BIOS | V1.21 |
| Acer driver | In-kernel `acer_wmi`, with `predator_v4=1` |
| Keyboard controller | ENE KB5130 (`ENEK5130`, I²C HID, `0CF2:5130`) |
| Secure Boot | Enabled |
| RGB utility | [kbrgb](https://github.com/shwetankg07/kbrgb), tested checkout `3fc431c` |

The complete GUI was tested on this configuration, including changing colors and firmware modes and opening the app with the logo key. The application is not tied to a particular kernel build; it depends on the interfaces exposed by the installed kernel and firmware. Do not install an unsupported kernel or flash firmware just to use this program.

Other Acer laptops may expose similar read-only telemetry, but the privileged profile helper deliberately refuses to write on other DMI models. A kbrgb-compatible keyboard alone does not establish full compatibility with this application.

## Quick start

### 1. Install prerequisites

On Ubuntu 24.04 (with a graphical desktop):

```bash
sudo apt update
sudo apt install git python3-gi python3-gi-cairo gir1.2-gtk-4.0 \
  gir1.2-adw-1 python3-psutil lm-sensors power-profiles-daemon pkexec
```

The application uses the distribution's Python interpreter (`/usr/bin/python3`) and GTK bindings. Do not install them with pip into a virtual environment.

For NVIDIA telemetry, use the distribution-supported NVIDIA driver and utilities appropriate for your machine. If the driver already works, leave it in place:

```bash
nvidia-smi
```

GPU monitoring is optional and can be switched off in Overview. Querying NVIDIA sensors can wake a sleeping discrete GPU.

### 2. Download and install this repository

On the repository's GitHub page, use **Code → Download ZIP**, extract it, open a terminal in the extracted directory and run:

```bash
bash install.sh
```

Alternatively, clone the repository using its GitHub clone URL and run the same installer from the checkout. It supports a checkout directly at `~/predator-control` as well as installation from a separate folder.

The installer uses `~/predator-control` as the application location and creates a desktop launcher. It backs up app-owned files that it replaces. It does not modify your Git repository configuration, load kernel modules, change Secure Boot, configure keyboard shortcuts, add privileged policies or install the optional root helper.

### 3. Check native Acer driver support

First inspect the machine's existing state; do not replace a functioning driver.

```bash
cat /sys/class/dmi/id/product_name
uname -r
lsmod | grep -E 'acer_wmi|linuwu_sense|facer'
modinfo -p acer_wmi
cat /sys/firmware/acpi/platform_profile_choices
cat /sys/firmware/acpi/platform_profile
sensors
powerprofilesctl list
```

The tested laptop exposes:

```text
low-power quiet balanced balanced-performance performance
```

The Acer `hwmon` sensor block provides readings named `fan1` and `fan2`.

If this is exactly the PHN16S-71, the stock module is not loaded, no competing Acer platform driver is active, and `modinfo -p acer_wmi` lists `predator_v4`, you can test loading it:

```bash
sudo modprobe acer_wmi predator_v4=1
```

If the module is already loaded, another modprobe call will not necessarily change its parameters. Check `/sys/module/acer_wmi/parameters/predator_v4` if present. Do not force-unload a live platform driver.

If the stock module is blacklisted by a previous installation of another Acer driver, inspect that installation and its documented rollback procedure first. Do not load competing drivers or blindly remove blacklist files. This project was validated with the stock driver, not Linuwu-Sense or facer.

If your system does not expose the profile interface, the app may still work for read-only monitoring and RGB, but firmware mode selection will not work. Stop rather than guessing firmware methods.

### 4. Enable Acer performance mode changes (optional)

The graphical app does not run as root. Inspect the small helper before installing its root-owned copy:

```bash
cat ~/predator-control/services/predator-control-profile

sudo install -D -o root -g root -m 0755 \
  ~/predator-control/services/predator-control-profile \
  /usr/local/libexec/predator-control-profile
```

Profile changes use `pkexec` with the desktop's administrator authentication agent. The helper accepts only the five profile identifiers above, verifies the exact supported laptop model and validates the selected mode against the kernel's available choices.

There is no passwordless sudo policy. Do not run the graphical program with sudo or weaken device or sysfs permissions.

The Acer firmware profile is separate from Ubuntu's power policy. The highest setting can raise fan RPM, performance and power consumption; it does not guarantee lower temperatures. The firmware retains control of cooling. The GUI displays raw kernel profile identifiers along with approximate human-friendly names.

### 5. Install keyboard RGB support (optional)

This feature depends on the independent [kbrgb](https://github.com/shwetankg07/kbrgb) project. The app calls `/usr/local/bin/kbrgb`. It does not include or download the third-party utility itself.

Check for the supported keyboard controller:

```bash
grep -l ENEK5130 /sys/class/hidraw/*/device/uevent
```

If kbrgb is already installed and functional at the path above, skip installation. Otherwise, download the upstream source, review the version and installer, and use its documented source installation:

```bash
cd ~
git clone https://github.com/shwetankg07/kbrgb.git
cd kbrgb

# Optional: use the checkout tested with this release.
git checkout 3fc431c

# Review third-party files before running a privileged installation.
cat install.sh
python3 kbrgb.py install-udev --print

sudo bash install.sh
```

This installs the executable and upstream udev rule granting the active local desktop session access to the supported controller. If permissions have not taken effect, reboot or log out and back in, and check upstream troubleshooting instructions.

Test as your normal user:

```bash
/usr/local/bin/kbrgb -b 90 00ffff
/usr/local/bin/kbrgb status
```

Never give all users access to all HID devices or routinely run the RGB GUI as root. Do not use competing RGB tools or animation daemons simultaneously. The app's RGB status is the utility's last saved command, not a direct readback from the keyboard.

### 6. Launch

Open **Predator Control Center** from the application menu or run:

```bash
/usr/bin/python3 ~/predator-control/main.py
```

## Optional: launch from the physical Predator logo button

The logo button and the rectangular thermal-mode button are different keys. On the tested PHN16S-71, the logo key reported scan code `f5` from the internal AT keyboard. The separate thermal-mode button produced no usable Linux input event.

First install and use evtest to verify the logo key actually produces this scan code on your machine:

```bash
sudo apt install evtest
sudo evtest /dev/input/by-path/platform-i8042-serio-0-event-kbd
```

Press only the intended logo button; exit with Ctrl+C. Never record or share the output while typing passwords.

If the observed scan code is `f5` and the DMI model is exactly `Predator PHN16S-71`, an optional model-specific udev hwdb file can map it to F14. If an existing custom mapping already works, leave it unchanged.

Inspect the current DMI alias and confirm the configuration filename is not already in use:

```bash
cat /sys/class/dmi/id/modalias
ls -l /etc/udev/hwdb.d/90-predator-hotkey.hwdb
```

Only if the file does not exist, create the rule:

```bash
sudo tee /etc/udev/hwdb.d/90-predator-hotkey.hwdb >/dev/null <<'RULE'
evdev:atkbd:dmi:*:svnAcer*:pnPredatorPHN16S-71:*
 KEYBOARD_KEY_f5=f14
RULE

sudo systemd-hwdb update
systemd-hwdb query "evdev:atkbd:$(cat /sys/class/dmi/id/modalias)" \
  | grep KEYBOARD_KEY_f5
```

The query must return `KEYBOARD_KEY_f5=f14` before refreshing the input device:

```bash
sudo udevadm trigger --subsystem-match=input --action=change
```

Confirm with evtest that the physical button now reports `KEY_F14` (184). On the tested GNOME X11 session this appears as `XF86Launch5`; other sessions may map it differently. Use X11's `xev -event keyboard` if needed.

In GNOME Settings → Keyboard → View and Customize Shortcuts → Custom Shortcuts, add:

- Name: Predator Control Center
- Command: `/usr/bin/python3 ~/predator-control/main.py` (use the full absolute home path in the GNOME command field; do not rely on tilde expansion)
- Shortcut: press the physical Predator logo key

If GNOME already assigned that accelerator, resolve the specific conflict rather than replacing all existing shortcuts. The installer does not change your keyboard map. The rectangular performance key is not emulated by this setup.

To undo only the optional hwdb change, remove the file you created, rebuild the hwdb and reboot. Remove the custom GNOME shortcut separately. Do not remove pre-existing rules.

## Optional: persistence after boot or login

These choices are intentionally not installed automatically:

- Native driver parameters: if the preceding manual test proved that this model needs `predator_v4=1`, and no conflicting configuration exists, a dedicated `/etc/modprobe.d/acer-predator.conf` can contain `options acer_wmi predator_v4=1`. A dedicated `/etc/modules-load.d/acer-wmi.conf` can contain `acer_wmi` if automatic driver loading is otherwise not working. Review any existing file before editing it. On Ubuntu, run `sudo update-initramfs -u` after making the necessary persistent module configuration, and verify after reboot.
- RGB: kbrgb saves its last setting. To restore it at desktop login, use GNOME's Startup Applications or a user desktop entry in `~/.config/autostart/` with `Exec=/usr/local/bin/kbrgb restore`. The active local session must have permission to the device. RGB restore after suspend is not implemented.
- Performance: firmware/desktop policy can change modes after restart or AC/battery transitions. The app does not install a system-wide boot mode service. Avoid forcing the highest mode on battery. Existing user-configured boot services continue to operate independently.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| App does not open | Run the launch command in a terminal; verify GTK 4, Libadwaita and system Python |
| Missing fan/CPU readings | Run `sensors`; check the Acer driver and whether the kernel exposes sensors |
| Missing GPU values | Check `nvidia-smi` and the GPU-monitoring checkbox |
| Firmware Apply button unavailable | Check the DMI model, platform-profile choices and optional helper installation |
| Profile requested but not retained | Read the actual kernel profile; firmware or another power policy may override it |
| RGB unavailable | Test kbrgb as the desktop user; check controller support and udev permissions |
| Logo key opens another app | Verify the actual scan code and GNOME shortcut binding |
| App starts twice or old window appears | Close the previous app before running an updated version |

Report only sanitized logs. See [SECURITY.md](SECURITY.md) for information that should not be posted.

## Update and uninstall

For updates, close the application, download or pull a trusted release and rerun `bash install.sh`. The installer preserves replaced files in its local backup directory. If you use the optional root helper, review any changed helper source before installing an updated root-owned copy.

To remove the menu launcher and optional helper:

```bash
rm -f ~/.local/share/applications/predator-control.desktop
sudo rm -f /usr/local/libexec/predator-control-profile
```

The app itself lives at `~/predator-control`. Keep your Git checkout and any backups you want; delete the application files only when you no longer need them. Custom RGB schemes live in `~/.config/predator-control/schemes.json`. Removing those is optional. The app does not own the kernel driver, other services or the separately installed kbrgb utility. Do not uninstall them as part of removing the GUI.

## Project layout

```text
main.py                            GTK application entry point
hardware/backend.py                Hardware reads and validated actions
ui/dashboard.py                    GTK dashboard and controls
services/predator-control-profile  Restricted optional root helper
install.sh                         User-space installer and desktop launcher
SECURITY.md                        Security and privacy guidance
```

## Roadmap

Planned, not implemented in v0.1:

- Longer telemetry history and selectable chart time windows.
- System tray and custom shortcuts for mode changes.
- User-defined Gaming, Silent, Development and AI/ML profiles.
- NVIDIA compute process monitoring and richer VRAM telemetry.
- Optional AC/battery profile policies and resume handling.
- Additional hardware models after validation; no blind firmware writes.
- Automated tests for supported interfaces and packaging.

## Credits

- [Linux kernel platform profile interface](https://docs.kernel.org/userspace-api/sysfs-platform_profile.html) and the upstream Acer WMI driver.
- [kbrgb](https://github.com/shwetankg07/kbrgb) for ENEK5130 RGB support, with credit to the related Predator Linux community work documented upstream.
- [GTK](https://www.gtk.org/) and [Libadwaita](https://gnome.pages.gitlab.gnome.org/libadwaita/) for the native UI toolkit.

The third-party utilities and drivers are separate projects with their own licenses. This repository does not redistribute them.

## License

This project is licensed under the MIT License.
See [LICENSE](LICENSE) for details.

Third-party utilities and kernel drivers retain
their respective licenses.
