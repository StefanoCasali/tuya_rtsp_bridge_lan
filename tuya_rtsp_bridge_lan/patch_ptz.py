"""Patch local_ptz.py of tuya-rtsp-bridge (commit 226b082):
- find cameras by their own UDP broadcast (device ID -> current IP), no status probe
- on a failed LAN command forget the cached IP, rediscover and retry once
- keep the local key in lan.json so a restart needs no rediscovery
Fails the build if the source does not match what this patch expects."""
import re
import sys

path = sys.argv[1]
src = open(path, encoding="utf-8").read()


def replace_once(old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit(f"patch_ptz: expected 1 match, found {n}: {old[:60]!r}")
    src = src.replace(old, new)


# 1. remember the local key in the cache file
replace_once(
    'did: {"ip": v["ip"], "version": v["version"]}',
    'did: {"ip": v["ip"], "version": v["version"], "key": v.get("key", "")}',
)

# 2. ensure(): ask the network where the camera is before any probing
replace_once(
    "        key = self._local_key(device_id)\n",
    "        key = self._local_key(device_id)\n"
    "        found = self._discover(device_id)\n"
    "        if found:\n"
    '            rec = {"ip": found[0], "version": found[1], "key": key}\n'
    "            with self._lock:\n"
    "                self._map[device_id] = rec\n"
    "                self._save_cache()\n"
    "            return rec\n",
)

# 3. helpers
replace_once(
    "    def move(self, device_id: str, direction: str) -> dict:\n",
    '''    _discover_lock = threading.Lock()

    def _discover(self, device_id: str):
        """Current IP/version of the camera, from its UDP broadcast (patch)."""
        with LocalPtz._discover_lock:
            try:
                info = tinytuya.find_device(dev_id=device_id) or {}
            except Exception:
                return None
        ip = info.get("ip")
        if not ip:
            return None
        try:
            ver = float(info.get("version") or 3.3)
        except (TypeError, ValueError):
            ver = 3.3
        return ip, ver

    def _lan_set(self, device_id: str, dp: str, value, timeout: float = 5.0):
        """set_value over LAN; on failure forget the IP, rediscover, retry once (patch)."""
        last = None
        for _attempt in range(2):
            rec = self.ensure(device_id)
            d = tinytuya.Device(device_id, rec["ip"], rec["key"], version=rec["version"])
            d.set_socketTimeout(timeout)
            try:
                res = d.set_value(dp, value)
            except Exception as exc:
                res = {"Error": str(exc)}
            if res is None or (isinstance(res, dict) and not res.get("Error") and not res.get("Err")):
                return res, rec
            last = res
            with self._lock:
                self._map.pop(device_id, None)
                self._save_cache()
        raise RuntimeError(f"LAN set failed: {last}")

    def move(self, device_id: str, direction: str) -> dict:
''',
)

# 4. move(): use the self-healing setter (2 places)
src, n = re.subn(
    r"( +)d = self\._device\(device_id\)\n +res = d\.set_value\(PTZ_DP, DIR\[direction\]\)",
    r"\1res, _rec = self._lan_set(device_id, PTZ_DP, DIR[direction])",
    src,
)
if n != 2:
    sys.exit(f"patch_ptz: expected 2 move() matches, found {n}")

# 5. stop(): same
replace_once(
    '''            rec = self.ensure(device_id)
            d = tinytuya.Device(device_id, rec["ip"], rec["key"], version=rec["version"])
            d.set_socketTimeout(2.0)
            res = d.set_value(STOP_DP, True)
''',
    "            res, rec = self._lan_set(device_id, STOP_DP, True, timeout=2.0)\n",
)

open(path, "w", encoding="utf-8").write(src)
print("patch_ptz: local_ptz.py patched")
