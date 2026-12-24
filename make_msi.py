"""Build the x64 installer with Python 3.11 or 3.12 after build.bat."""
import msilib as m
from msilib import schema, sequence
from pathlib import Path

if not m.AMD64:
    raise SystemExit("Bitte x64-Python verwenden.")

dist = Path(__file__).resolve().parent / "dist"
exe = dist / "KlickBild.exe"
if not exe.is_file():
    raise SystemExit("Zuerst build.bat ausführen.")

legacy = "{D61000DD-A31E-4E1A-9E2B-525E17124D92}"
family = "{93E59C5A-EC96-4B01-9759-91786D8909F4}"
version = "1.1.0"
db = m.init_database(str(dist / "KlickBild-Setup.msi"), schema, "KlickBild",
                     m.gen_uuid(), version, "KlickBild")
# Use Windows Installer's basic UI without custom exit dialogs.
sequence.InstallUISequence = []
# Remove the previous version inside the transaction, before copying files.
sequence.InstallExecuteSequence = [
    (action, condition, {"RemoveExistingProducts": 1501, "LaunchConditions": 300}.get(action, order))
    for action, condition, order in sequence.InstallExecuteSequence
]
m.add_tables(db, sequence)
m.add_data(db, "Property", [
    ("ALLUSERS", "1"), ("ARPNOMODIFY", "1"), ("UpgradeCode", family),
    ("SecureCustomProperties", "OLDPRODUCTS;NEWERPRODUCTS"),
    ("ARPPRODUCTICON", "Schere.ico"),
])
m.add_data(db, "Icon", [("Schere.ico", m.Binary(str(dist.parent / "build" / "KlickBild.ico")))])
m.add_data(db, "Upgrade", [
    (family, None, version, None, 512, None, "OLDPRODUCTS"),
    (family, version, None, None, 2, None, "NEWERPRODUCTS"),
])
m.add_data(db, "LaunchCondition", [
    ("Installed OR NOT NEWERPRODUCTS", "Eine neuere Version von KlickBild ist bereits installiert.")
])
# The original MSI had no UpgradeCode. Detect its exact uninstall key.
m.add_data(db, "RegLocator", [
    ("LegacyKey", 2, "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\" + legacy,
     "DisplayName", 18)
])
m.add_data(db, "AppSearch", [("LEGACYNAME", "LegacyKey")])
m.add_data(db, "CustomAction", [
    ("IncludeLegacy", 51, "OLDPRODUCTS", legacy),
    ("RepairApp", 51, "REINSTALL", "ALL"),
    ("ReplaceFiles", 51, "REINSTALLMODE", "amus"),
])
m.add_data(db, "InstallExecuteSequence", [
    ("IncludeLegacy", 'LEGACYNAME = "KlickBild" AND NOT OLDPRODUCTS AND NOT Installed', 450),
    ("RepairApp", "Installed AND NOT REMOVE AND NOT REINSTALL", 460),
    ("ReplaceFiles", "REINSTALL AND NOT REMOVE", 470),
])
m.add_data(db, "Directory", [
    ("TARGETDIR", None, "SourceDir"),
    ("ProgramFiles64Folder", "TARGETDIR", "."),
    ("APPDIR", "ProgramFiles64Folder", "KLICKB~1|KlickBild"),
    ("ProgramMenuFolder", "TARGETDIR", "."),
])
m.add_data(db, "Feature", [("Main", None, "KlickBild", None, 1, 1, None, 0)])
m.add_data(db, "Component", [
    ("App", "{16EF6D71-8C45-472E-AA75-43329289A851}", "APPDIR", 256, None, "Exe"),
    ("Startup", "{9732CF50-6135-4636-B576-402BE5352528}", "APPDIR", 260, None, "RunKey"),
])
m.add_data(db, "FeatureComponents", [("Main", "App"), ("Main", "Startup")])
m.add_data(db, "File", [
    ("Exe", "App", "KLICKB~1.EXE|KlickBild.exe", exe.stat().st_size, None, None, 512, 1)
])
m.add_data(db, "Shortcut", [
    ("Menu", "ProgramMenuFolder", "KLICKB~1|KlickBild", "App", "[#Exe]",
     None, "KlickBild", None, None, None, 1, "APPDIR")
])
m.add_data(db, "Registry", [
    ("RunKey", 1, r"Software\Microsoft\Windows\CurrentVersion\Run",
     "KlickBild", '"[#Exe]" --tray', "Startup")
])
cab = m.CAB("app.cab")
cab.append(str(exe), exe.name, "Exe")
cab.commit(db)
