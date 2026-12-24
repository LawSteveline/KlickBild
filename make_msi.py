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

db = m.init_database(str(dist / "KlickBild-Setup.msi"), schema, "KlickBild",
                     "{D61000DD-A31E-4E1A-9E2B-525E17124D92}", "1.0.0", "KlickBild")
# Use Windows Installer's basic UI without custom exit dialogs.
sequence.InstallUISequence = []
m.add_tables(db, sequence)
m.add_data(db, "Property", [("ALLUSERS", "1"), ("ARPNOMODIFY", "1")])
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
