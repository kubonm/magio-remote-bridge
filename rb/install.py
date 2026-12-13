"""Install / uninstall the app (the frozen exe), with progress reporting.

install_steps() / uninstall_steps() are generators that yield (fraction 0..1, text) while they
work; they need administrator rights. The windows around them are in setup_ui.py.
"""
import ctypes, os, shutil, subprocess, sys, tempfile, winreg
from . import APP_NAME, APP_ID, VERSION, WEBSITE

TASK = APP_NAME
TARGET = os.path.join(os.environ.get("ProgramW6432", os.environ.get("ProgramFiles", r"C:\Program Files")), APP_NAME)
EXE_NAME = APP_ID + ".exe"
INSTALLED_EXE = os.path.join(TARGET, EXE_NAME)
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}"
START_MENU = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"),
                          r"Microsoft\Windows\Start Menu\Programs", APP_NAME + ".lnk")
NO_WINDOW = 0x08000000


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def is_installed():
    return os.path.exists(INSTALLED_EXE)


def running_installed():
    return getattr(sys, "frozen", False) and \
        os.path.normcase(os.path.dirname(sys.executable)) == os.path.normcase(TARGET)


def installed_version():
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, UNINSTALL_KEY) as k:
            return winreg.QueryValueEx(k, "DisplayVersion")[0]
    except OSError:
        return None


def needs_local_copy():
    """An elevated process does not see mapped network drives."""
    drive = os.path.splitdrive(sys.executable)[0] + "\\"
    return drive.startswith("\\\\") or ctypes.windll.kernel32.GetDriveTypeW(drive) != 3


def local_copy(progress=None):
    """Copy the app folder to %TEMP% (with progress) and return the exe path there."""
    src = os.path.dirname(sys.executable)
    tmp = os.path.join(tempfile.gettempdir(), APP_ID + "-setup")
    shutil.rmtree(tmp, ignore_errors=True)
    for f, _ in _copy_tree(src, tmp):
        if progress:
            progress(f)
    return os.path.join(tmp, os.path.basename(sys.executable))


def elevate(exe, *args):
    """Run exe elevated (UAC prompt). Returns True if the user accepted."""
    params = " ".join(f'"{a}"' for a in args)
    r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, os.path.dirname(exe), 1)
    return r > 32


def launch_as_user(exe):
    """Start a program without administrator rights from an elevated process (via Explorer)."""
    subprocess.Popen(["explorer.exe", exe])


def task_exists():
    r = subprocess.run(["schtasks", "/query", "/tn", TASK], capture_output=True, creationflags=NO_WINDOW)
    return r.returncode == 0


def user_sid():
    out = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True,
                         creationflags=NO_WINDOW).stdout
    return out.strip().split(",")[-1].strip('"')


def task_xml(exe, sid):
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>{APP_NAME}: lets a TV remote control this PC.</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{sid}</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{sid}</UserId><LogonType>InteractiveToken</LogonType>
    <RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled><Hidden>false</Hidden>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>4</Priority>
    <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure>
  </Settings>
  <Actions Context="Author"><Exec><Command>"{exe}"</Command><Arguments>--agent</Arguments></Exec></Actions>
</Task>"""


def _shortcut(path, target):
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{path}');"
          f"$s.TargetPath='{target}';$s.WorkingDirectory='{os.path.dirname(target)}';"
          f"$s.IconLocation='{target},0';$s.Description='{APP_NAME}';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NO_WINDOW, check=True)


def _stop_running():
    subprocess.run(["schtasks", "/end", "/tn", TASK], capture_output=True, creationflags=NO_WINDOW)
    subprocess.run(["taskkill", "/f", "/im", EXE_NAME, "/fi", f"PID ne {os.getpid()}"],
                   capture_output=True, creationflags=NO_WINDOW)


def _copy_tree(src, dst):
    """Copy a folder, yielding (fraction, file name) after each file."""
    files = [os.path.join(dp, f) for dp, _, fs in os.walk(src) for f in fs]
    total = sum(os.path.getsize(f) for f in files) or 1
    done = 0
    for f in files:
        rel = os.path.relpath(f, src)
        out = os.path.join(dst, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copy2(f, out)
        done += os.path.getsize(f)
        yield done / total, rel


def install_steps(sid=None):
    src = os.path.dirname(sys.executable)
    yield 0.02, "Stopping the running version…"
    _stop_running()
    if os.path.normcase(src) != os.path.normcase(TARGET):
        yield 0.05, "Removing the old version…"
        if os.path.isdir(TARGET):
            shutil.rmtree(TARGET, ignore_errors=True)
        for f, name in _copy_tree(src, TARGET):
            yield 0.05 + 0.80 * f, "Copying files…"
    yield 0.87, "Setting up automatic start at sign-in…"
    xml = os.path.join(tempfile.gettempdir(), APP_ID + "_task.xml")
    with open(xml, "w", encoding="utf-16") as fh:
        fh.write(task_xml(INSTALLED_EXE, sid or user_sid()))
    r = subprocess.run(["schtasks", "/create", "/f", "/tn", TASK, "/xml", xml],
                       capture_output=True, text=True, creationflags=NO_WINDOW)
    os.remove(xml)
    if r.returncode:
        raise RuntimeError("Could not create the background task: " + (r.stderr or r.stdout).strip())
    yield 0.91, "Adding to the Start menu…"
    _shortcut(START_MENU, INSTALLED_EXE)
    yield 0.95, "Registering in Installed apps…"
    size_kb = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(TARGET) for f in fs) // 1024
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, UNINSTALL_KEY, 0, winreg.KEY_WRITE) as k:
        for name, val in (("DisplayName", APP_NAME), ("DisplayVersion", VERSION),
                          ("Publisher", "kjubounmedia"), ("URLInfoAbout", WEBSITE),
                          ("DisplayIcon", INSTALLED_EXE), ("InstallLocation", TARGET),
                          ("UninstallString", f'"{INSTALLED_EXE}" --uninstall')):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, size_kb)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
    yield 0.98, "Starting…"
    subprocess.run(["schtasks", "/run", "/tn", TASK], capture_output=True, creationflags=NO_WINDOW)
    yield 1.0, "Done"


def uninstall_steps():
    yield 0.1, "Stopping…"
    _stop_running()
    yield 0.4, "Removing automatic start…"
    subprocess.run(["schtasks", "/delete", "/f", "/tn", TASK], capture_output=True, creationflags=NO_WINDOW)
    yield 0.6, "Removing from the Start menu and Installed apps…"
    try:
        os.remove(START_MENU)
    except OSError:
        pass
    try:
        winreg.DeleteKey(winreg.HKEY_LOCAL_MACHINE, UNINSTALL_KEY)
    except OSError:
        pass
    yield 0.8, "Removing program files…"
    if running_installed():
        # the running exe cannot delete its own folder: cmd does it after we exit
        subprocess.Popen(f'cmd /c timeout /t 3 /nobreak >nul & rmdir /s /q "{TARGET}"',
                         shell=True, creationflags=NO_WINDOW, cwd=tempfile.gettempdir())
    else:
        shutil.rmtree(TARGET, ignore_errors=True)
    yield 1.0, "Done"
