# SPDX-License-Identifier: Apache-2.0
"""Per-attempt diagnostics. Never retry a job or infer validity from HTTP success."""
from __future__ import annotations

import os
import re
from pathlib import Path


def with_checksum_logging(cmd: list[str], *, metadata: bool = False) -> list[str]:
    """Record metadata transfers independently of optional local package checks."""
    if not metadata and "--checksums" not in cmd:
        return cmd
    configs = []
    # An explicit config replaces debmirror's two optional default files.
    # Preserve their order unless the job already supplies an auth config.
    if not any(arg.startswith("--config-file=") for arg in cmd):
        for path in (Path("/etc/debmirror.conf"), Path.home() / ".debmirror.conf"):
            if path.is_file() and os.access(path, os.R_OK):
                configs.append(f"--config-file={path}")
    configs.append(f"--config-file={Path(__file__).with_name('debmirror-log.conf')}")
    return [*cmd[:-1], *configs, cmd[-1]]


# Do not replay URLs, query strings, config paths or arbitrary error text.
_PATH = r"(?:pool|dists)/[a-zA-Z0-9_./+~%:@=-]{1,1000}"
_LOCAL = re.compile(rf"^\[DMM-local\] (checksum|size|verified|invalid|unverified) ({_PATH})$")
_TRANSFER = re.compile(rf"(?:^|\]\s+)(Getting|Retrying):\s+({_PATH}?)(?:\.\.\.|\s|$)")
_FAILURE_PATH = re.compile(rf"(?:^|\s)({_PATH}) failed checksum verification", re.I)
CHECKSUM_FAILURE = re.compile(
    r"\b(?:failed checksum verification|checksum verification failed|hash sum mismatch|checksum mismatch|"
    r"(?:sha(?:1|256|512)|md5)(?:sum)? mismatch)\b", re.I,
)


class MirrorTransferLog:
    """Track only exceptional transfers, independently of the captured output tail."""

    def __init__(self, dry_run: bool):
        self.dry_run = dry_run
        self.local_checksums = self.sizes = self.failures = 0
        self.started = self.completed = self.retries = 0
        self.verified = self.invalid = self.unverified = 0
        self.pending: set[str] = set()
        self.limited = False
        self.active = ""

    def remember(self, path: str) -> None:
        if len(self.pending) < 1024:
            self.pending.add(path)
        else:
            self.limited = True

    def observe(self, line: str) -> str:
        local = _LOCAL.match(line)
        if local:
            reason, path = local.groups()
            if reason in {"verified", "invalid", "unverified"}:
                if self.dry_run:
                    return ""
                self.pending.discard(path)
                self.active = ""
                if reason == "verified":
                    self.verified += 1
                    return f"Nachprüfung bestanden · Größe und Prüfsumme stimmen · {path}"
                if reason == "invalid":
                    self.invalid += 1
                    return f"WARNUNG · Nachprüfung fehlgeschlagen · Größe oder Prüfsumme weicht weiterhin ab · {path}"
                self.unverified += 1
                return f"WARNUNG · Nachprüfung nach dem Download nicht möglich · {path}"
            if reason == "checksum":
                self.local_checksums += 1
                label = "Lokale Prüfsumme abweichend"
            else:
                self.sizes += 1
                label = "Lokale Dateigröße abweichend"
            if self.dry_run:
                return f"{label} · {path} · Dry-Run, kein Download."
            self.remember(path)
            return f"{label} · {path} · Erneuter Download vorgesehen."

        if CHECKSUM_FAILURE.search(line):
            self.failures += 1
            self.active = ""
            match = _FAILURE_PATH.search(line)
            if match and not self.dry_run:
                self.remember(match[1])
            return "debmirror meldet eine fehlgeschlagene Prüfsummenprüfung."

        if self.dry_run:
            return ""
        message = ""
        if self.active and ("failed" in line.lower() or "Cleanup mirror" in line or "Transfer truncated" in line):
            self.active = ""
        if "Getting:" in line or "Retrying:" in line:
            transfer = _TRANSFER.search(line)
            if not transfer or transfer[1] == "Getting" or transfer[2] != self.active:
                self.active = ""
            if transfer:
                action, path = transfer.groups()
                if action == "Retrying":
                    self.retries += 1
                    message = f"Übertragung wird erneut versucht · {path}"
                elif path in self.pending:
                    self.pending.discard(path)
                    self.active = path
                    self.started += 1
                    message = f"Erneuter Download gestartet · {path}"
        # debmirror writes 'ok' on the same line or after LWP progress output.
        if self.active and (line.strip() == "ok" or re.search(r"\.\.\.\s*#?ok\s*$", line)):
            self.completed += 1
            message = f"Erneuter Download abgeschlossen · {self.active}"
            self.active = ""
        return message

    def summary(self) -> str:
        rechecked = self.verified + self.invalid + self.unverified
        if not (self.local_checksums or self.sizes or self.failures or self.retries or rechecked):
            return ""
        text = (f"Lokale Abweichungen · Prüfsumme {self.local_checksums}, Größe {self.sizes}. "
                f"Prüffehler-Meldungen von debmirror {self.failures}.")
        if self.dry_run:
            return text + " Dry-Run, keine Paketübertragung."
        text += (f" Im Log erkannte erneute Downloads · gestartet {self.started}, "
                 f"Übertragung abgeschlossen {self.completed}. Weitere Übertragungsversuche {self.retries}.")
        if rechecked:
            if self.invalid or self.unverified:
                text += " WARNUNG."
            text += (f" Nachprüfung · bestanden {self.verified}, fehlgeschlagen {self.invalid}, "
                     f"nicht möglich {self.unverified}.")
        if self.limited:
            text += " Zuordnung auf 1024 gleichzeitig vorgemerkte Pfade begrenzt."
        return text
