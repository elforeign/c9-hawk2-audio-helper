"""Read-only intake check for a prospective C9 test. Run with Python -B."""

from __future__ import print_function

import json
import os
import sys

import profiles
import state


def check():
    results = {}
    try:
        state.verify_firmware()
    except (IOError, OSError, ValueError):
        return {"firmware_match": False, "result": "unsupported-firmware-or-environment"}
    results["firmware_match"] = True

    try:
        config = state.luna(
            state.READ_METHODS[4],
            {"configNames": ["tv.model.hdmiSwitchType", "tv.model.edidType"]},
        )["configs"]
        results["hawk2_truehd"] = config == {
            "tv.model.hdmiSwitchType": "HAWK2",
            "tv.model.edidType": "TrueHD",
        }
        results["active"] = state.luna(state.READ_METHODS[5], {})["state"] == "Active"
        if not results["hawk2_truehd"] or not results["active"]:
            results["result"] = "needs-matching-active-tv"
            return results

        results["existing_installation"] = os.path.lexists(state.BASE)
        results["legacy_monitor_enabled"] = os.path.exists("/var/lib/c9-hdmi1-audio/enabled")
        results["operation_pending"] = any(os.path.exists(path) for path in (
            state.BASE + "/operation.json",
            state.BASE + "/disable-requested",
            "/tmp/webosbrew_startup.lock",
            "/var/luna/preferences/webosbrew_failsafe",
        ))
        if results["operation_pending"]:
            results["result"] = "operation-pending"
            return results

        first = state.read_edids()
        preserved = state.preserved()
        results["stable_edids"] = state.read_edids() == first
        results["stable_protected_settings"] = state.preserved() == preserved
        if results["existing_installation"]:
            backup = state.load_backup()
            profiles.validate_map(backup, first)
            results["matches_saved_protected_settings"] = preserved == backup["preservation"]
            results["result"] = "existing-installation-review"
        elif results["legacy_monitor_enabled"]:
            results["result"] = "existing-legacy-monitor-review"
        elif results["stable_edids"] and results["stable_protected_settings"]:
            profiles.candidates({"edids": first})
            results["result"] = "candidate-for-review"
        else:
            results["result"] = "unstable-readback"
    except (IOError, OSError, ValueError, KeyError, TypeError):
        results["result"] = "readback-or-profile-check-failed"
    return results


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("Usage: /usr/bin/python -B check-compatibility.py")
    report = check()
    print(json.dumps(report, sort_keys=True))
    sys.exit(0 if report["result"] == "candidate-for-review" else 1)
