#!/usr/bin/env python3
"""Read a car's handling from GTA VI's data/vehiclehandling.

  python tools/import/handling.py <car> [--raw]      e.g. tulip, bogan, asterope2, ganado

Reads game/extract/vehiclehandling.xml, made once from data.rpf with:
  openrage-cli rpf9 extract game/data.rpf game/extract --entry data/vehiclehandling --decrypt
  openrage-cli meta to-xml game/extract/data/vehiclehandling game/extract/vehiclehandling.xml --anyway

Field names in the file are 32-bit hashes. Car names are lower-case joaat; field names are joaat
*without* lower-casing (case-sensitive: fMass = 0x23762435). NAMES below are the ones found so far by
trying GTA V's handling names and camel-case word combinations; the rest stay hash_XXXXXXXX.
Standard library only, so the web interface (ui.py) can import it.
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
XML = ROOT / "game" / "extract" / "vehiclehandling.xml"
CACHE = ROOT / "game" / "extract" / "vehiclehandling.cache.json"

NAMES = {
    0xDD53A106: "CentreDifferential", 0xE43AEF0E: "FrontDifferential", 0x93F0D90A: "RearDifferential",
    0x41C8DEC7: "HandlingData", 0x93DB5464: "HandlingName", 0x95D1533A: "InertiaMultiplier",
    0x177E5996: "RollStrengthFactor", 0xD244FA73: "Wheels", 0x4AA61533: "X", 0x38CF7186: "Y",
    0x71B90263: "fAntiRollBarForce", 0x14552442: "fBrakeBias", 0xE490391B: "fBrakeForce",
    0x0DC12C55: "fBrakingStabilityMult", 0x453939B1: "fCollisionDamageMult",
    0x884436A3: "fDeformationDamageMult", 0x8BAEDE6C: "fDownforceBias", 0xBD115D49: "fDriveBias",
    0xE2971AA2: "fDriveBiasFront", 0x56F69B37: "fEngineDamageMult", 0x4EFFC576: "fEngineInertia",
    0xD752DF18: "fFinalDriveRatio", 0x1AE80313: "fFrontToe", 0x15ADD5EF: "fGearRatios",
    0xB52D7A76: "fGearboxMaxSpeed", 0xE8790661: "fGroundBumpScale", 0x4317F291: "fHandBrakeForce",
    0x864AAADD: "fInitialDragCoeff", 0xF808BD65: "fLiftMult", 0xC2D58F77: "fLowSpeedTractionLossMult",
    0x23762435: "fMass", 0xCEDA3A03: "fMaxBrakingForce", 0xDD3CD3C9: "fMaxDownforceScale",
    0x114A8B03: "fMaxOffset", 0x2F5D6699: "fMaxSpeed", 0x190DC3AD: "fMaxSteerAngle",
    0x155BFE5E: "fMinDownforceScale", 0x72360CA7: "fNitrousCapacity", 0x04BC3189: "fOilVolume",
    0xA37FCF58: "fOpenLimit", 0x80593873: "fPetrolConsumptionRate", 0x1B180F2B: "fPetrolTankVolume",
    0x9C2809CD: "fPitchMult", 0x8A8BBB97: "fPreloadStrength", 0xE542508B: "fRearToe",
    0x8BC7E62F: "fRearToeScale", 0x5C9AB192: "fReverseThrottleMult", 0xCCC2D0CB: "fRollMult",
    0x3800060B: "fRollTorqueMax", 0xF290E2A2: "fRollingSpeedMax", 0x1BD30D41: "fSeatMass",
    0x959C6B83: "fSideForceMult", 0x5E51E778: "fSideSlipMult", 0x156E7A10: "fSpeedLimiter",
    0xB45435B7: "fSteerAngleScale", 0xA2766841: "fSteerReturnSpeed", 0x6D599701: "fSteerSpeed",
    0x0B28743F: "fSteerTorque", 0xD9CD734B: "fSteeringLock", 0xEFB55BA5: "fSuspensionCompDamp",
    0x4E8CB375: "fSuspensionLowerLimit", 0x72D22009: "fSuspensionRaise",
    0xF92AD261: "fSuspensionReboundDamp", 0xF1CA7F6C: "fSuspensionUpperLimit",
    0xFCE028CF: "fThrottleReturnRate", 0x858E9437: "fTorqueCurve", 0x26689441: "fTractionBias",
    0x5F013C8A: "fTractionPeak", 0xB328C73F: "fVelocityResistance", 0x9A22DA8B: "fVolumeScale",
    0x58604D22: "fWeaponDamageMult", 0x3F4BACD4: "fWeaponDamageScaledToVehHealthMult",
    0x39A50FE0: "fWheelMass", 0x3C242A84: "fYawMult",
}


def joaat(s, lower=True):
    h = 0
    for c in (s.lower() if lower else s).encode():
        h = (h + c) & 0xFFFFFFFF
        h = (h + (h << 10)) & 0xFFFFFFFF
        h ^= h >> 6
    h = (h + (h << 3)) & 0xFFFFFFFF
    h ^= h >> 11
    return (h + (h << 15)) & 0xFFFFFFFF


def _name(tag):
    if tag.startswith("hash_"):
        try:
            return NAMES.get(int(tag[5:], 16), tag)
        except ValueError:
            return tag
    return tag


def _value(text):
    try:
        return float(text) if re.fullmatch(r"-?[\d.]+(e-?\d+)?", text) else text
    except ValueError:
        return text


def _tree(e):
    """An element as plain data: {name: ...} for records, [...] for Item lists, scalars at leaves.
    Repeated names in one record (Key/Value maps) become lists."""
    if len(e) == 0:
        v = e.get("value")
        return _value(v if v is not None else (e.text or "").strip())
    kids = list(e)
    if all(k.tag == "Item" for k in kids):
        return [{"_type": _name(k.get("type", "")), **x} if isinstance(x := _tree(k), dict) and k.get("type")
                else x for k in kids]
    out = {}
    for k in kids:
        n, v = _name(k.tag), _tree(k)
        if n in out:
            out[n] = out[n] if isinstance(out[n], list) and n in ("Key", "Value", "X", "Y") else [out[n]]
            out[n].append(v)
        else:
            out[n] = v
    return out


def _load():
    """{car hash (int): entry tree}, cached as JSON next to the XML."""
    if CACHE.exists() and XML.exists() and CACHE.stat().st_mtime >= XML.stat().st_mtime:
        return {int(k): v for k, v in json.loads(CACHE.read_text()).items()}
    if not XML.exists():
        raise FileNotFoundError(f"{XML.relative_to(ROOT)} is missing (see tools/import/handling.py)")
    txt = XML.read_text(encoding="utf-8")
    # two tag names openrage writes are not valid XML
    txt = txt.replace("<Fn5:", "<Fn5_").replace("</Fn5:", "</Fn5_").replace("<5jj@", "<x5jj_").replace("</5jj@", "</x5jj_")
    root = ET.fromstring(txt)
    out = {}
    for it in root.find("HandlingEntries"):
        nm = (it.findtext("hash_93DB5464") or "").strip()
        h = int(nm[5:], 16) if nm.startswith("hash_") else joaat(nm)
        out[h] = _tree(it)
    CACHE.write_text(json.dumps({str(k): v for k, v in out.items()}))
    return out


_DATA = None


def entry(car):
    global _DATA
    if _DATA is None:
        _DATA = _load()
    return _DATA.get(joaat(car))


def _find(node, name):
    """First value called `name` anywhere under node (depth first)."""
    if isinstance(node, dict):
        if name in node:
            return node[name]
        node = list(node.values())
    if isinstance(node, list):
        for v in node:
            r = _find(v, name)
            if r is not None:
                return r
    return None


def _block(e, type_hash):
    for b in e.get("HandlingData", []):
        if isinstance(b, dict) and b.get("_type") == f"hash_{type_hash}":
            return b
    return {}


def summary(car):
    """The values a player cares about, with units, or None if the car has no entry."""
    e = entry(car)
    if e is None:
        return None
    phys = _block(e, "B4E0F8B0")       # body: mass, drag
    drive = _block(e, "6FDD2F18")      # drivetrain: gears, top speed, drive bias
    eng = _block(e, "88D3A1A3")        # engine: torque curve, inertia
    fuel = _block(e, "70317F27")       # fuel and oil
    axles = _block(e, "C746F5ED")      # suspension per axle

    def num(v):
        return round(v, 4) if isinstance(v, float) else v

    rows = []

    def add(group, label, value, unit="", note=""):
        if value is not None and value != "":
            rows.append({"group": group, "label": label, "value": num(value), "unit": unit, "note": note})

    add("Body", "Mass", phys.get("fMass"), "kg")
    add("Body", "Drag coefficient", phys.get("fInitialDragCoeff"))
    ratios = drive.get("fGearRatios") or []
    fwd = [r for r in ratios if isinstance(r, float) and r > 0]
    top = drive.get("fGearboxMaxSpeed")
    add("Drivetrain", "Top speed (gearbox)", round(top * 3.6) if isinstance(top, float) else None, "km/h",
        f"{num(top)} m/s" if isinstance(top, float) else "")
    add("Drivetrain", "Forward gears", len(fwd) or None)
    add("Drivetrain", "Gear ratios", ", ".join(f"{r:g}" for r in ratios) or None, "", "reverse first")
    fdr = drive.get("fFinalDriveRatio")
    add("Drivetrain", "Final drive", fdr, "", "-1 = default" if fdr == -1.0 else "")
    bias = drive.get("fDriveBiasFront")
    if isinstance(bias, float):
        layout = "RWD" if bias == 0 else "FWD" if bias == 1 else f"AWD, {round(bias * 100)}% front"
        add("Drivetrain", "Drive", layout, "", f"fDriveBiasFront {bias:g}")
    add("Drivetrain", "Electric", drive.get("bElectric"))
    lim = drive.get("fSpeedLimiter")
    add("Drivetrain", "Speed limiter", None if lim == -1.0 else lim, "m/s")
    pts = []

    def points(node):
        if isinstance(node, dict):
            if isinstance(node.get("X"), float) and isinstance(node.get("Y"), float):
                pts.append((node["X"], node["Y"]))
            node = list(node.values())
        if isinstance(node, list):
            for v in node:
                points(v)

    points(eng.get("fTorqueCurve"))
    if pts:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        n = len(pts)
        if n:
            peak = max(range(n), key=lambda i: ys[i])
            add("Engine", "Torque curve", f"{n} points, peak at {xs[peak]:g} rpm", "", "")
            rows[-1]["curve"] = [[xs[i], ys[i]] for i in range(n)]
            add("Engine", "Highest curve rpm", xs[n - 1], "rpm")
    add("Engine", "Engine inertia", eng.get("fEngineInertia"))
    for key, label, unit in (("hash_17C18A65", "Max rpm (likely)", "rpm"), ("hash_81B322E1", "Torque (likely)", "Nm")):
        add("Engine", label, eng.get(key), unit, f"unnamed field {key[5:]}")
    for nm, label in (("fBrakeForce", "Brake force"), ("fBrakeBias", "Brake bias front"),
                      ("fHandBrakeForce", "Handbrake force"), ("fMaxBrakingForce", "Max braking force"),
                      ("fSteeringLock", "Steering lock"), ("fMaxSteerAngle", "Max steer angle"),
                      ("fSteerSpeed", "Steer speed"), ("fTractionPeak", "Traction peak"),
                      ("fTractionBias", "Traction bias front"),
                      ("fLowSpeedTractionLossMult", "Low-speed traction loss")):
        add("Brakes, steering, grip", label, _find(e, nm))
    for i, ax in enumerate(axles.get(next((k for k in axles if isinstance(axles[k], list)), ""), []) or []):
        if not isinstance(ax, dict):
            continue
        side = {1.0: "front", 4.0: "rear"}.get(float(int(str(ax.get("Axles", "0")), 16)) if str(ax.get("Axles", "")).startswith("0x") else 0, f"axle {i + 1}")
        for nm, label in (("fSuspensionCompDamp", "compression damping"), ("fSuspensionReboundDamp", "rebound damping"),
                          ("fSuspensionUpperLimit", "upper limit"), ("fSuspensionLowerLimit", "lower limit"),
                          ("fSuspensionRaise", "raise"), ("fAntiRollBarForce", "anti-roll bar")):
            add("Suspension", f"{side.capitalize()} {label}", ax.get(nm), "m" if "limit" in label or label == "raise" else "")
    add("Fuel", "Tank", fuel.get("fPetrolTankVolume"), "L")
    add("Fuel", "Consumption rate", None if fuel.get("fPetrolConsumptionRate") == -1.0 else fuel.get("fPetrolConsumptionRate"))
    add("Fuel", "Oil", eng.get("fOilVolume"), "L")
    for nm, label in (("fCollisionDamageMult", "Collision"), ("fWeaponDamageMult", "Weapon"),
                      ("fDeformationDamageMult", "Deformation"), ("fEngineDamageMult", "Engine")):
        add("Damage multipliers", label, _find(e, nm))
    parent = e.get("ParentName")
    return {"car": car, "hash": f"{joaat(car):08X}", "parent": parent or "", "rows": rows}


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    car = sys.argv[1]
    if "--raw" in sys.argv:
        print(json.dumps(entry(car), indent=1))
        return
    s = summary(car)
    if not s:
        sys.exit(f"no handling entry for {car!r} (hash {joaat(car):08X})")
    group = None
    for r in s["rows"]:
        if r["group"] != group:
            group = r["group"]
            print(f"\n{group}")
        print(f"  {r['label']:<28} {r['value']} {r['unit']}".rstrip() + (f"   ({r['note']})" if r["note"] else ""))


if __name__ == "__main__":
    main()
