# Security and privacy

## Security model

The application is intended to run as a normal desktop user. It uses local Linux interfaces and command-line utilities; it has no application-managed network endpoint, accounts or analytics. The optional root helper uses a fixed sysfs path, an exact supported DMI model check and a finite set of approved arguments. It requires administrator authorization via polkit. It does not accept an arbitrary command or output path.

Install the root helper only after reviewing its source. Keep the installed copy root-owned and non-writable by ordinary users. Do not use passwordless sudo, broad udev permissions, or Secure Boot changes as shortcuts.

kbrgb is a separate dependency; audit and obtain it from its own upstream repository. The application does not itself read raw keyboard events or implement typing-reactive lighting.

## Reporting issues

For a potential vulnerability, contact the repository maintainer privately or use GitHub's private vulnerability reporting if enabled. Do not open a public issue with exploitable details or private information.

For compatibility reports, the model name, kernel version, driver names and sanitized profile choices are usually sufficient. Do not attach full system logs or unreviewed diagnostic dumps.

Never publish:

- SSH private keys, passphrases, authentication tokens, API keys or passwords.
- Secure Boot signing private keys, MOK material, recovery keys or encrypted-volume credentials.
- Personal filesystem paths, device serial numbers, MAC addresses, hostnames, IP addresses, private Git remotes or raw environment-variable output.
- Local backups, configuration directories, raw ACPI/firmware dumps or keyboard-event recordings.
- Screenshots containing personal accounts, notifications, files or other confidential information.

Git commits include author and committer metadata. For public repositories, contributors can use their GitHub-provided no-reply email address. Check all commits and tags before publishing, not only the current working tree; deleting a tracked file in a later commit does not erase its earlier contents.

A local scan is a useful safety check, not a guarantee. Review source files, changed files, full Git history, metadata and the release archive manually before uploading. If a real secret was previously published, revoke/rotate it promptly; removing the file alone is not enough.
