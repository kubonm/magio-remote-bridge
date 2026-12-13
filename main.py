"""Magio Remote Bridge entry point.

  (no arguments)  installed: settings window; downloaded copy: setup (install / run without installing)
  --settings      settings window (starts the background agent if it is not running)
  --setup         setup window
  --agent         background agent with automatic restart
  --worker        background agent process itself (used by --agent)
  --install       install to Program Files with a progress window (asks for administrator rights)
  --uninstall     remove the installation (settings are kept)
"""
import sys


def main():
    args = sys.argv[1:]
    cmd = args[0] if args else ""
    if cmd == "--agent":
        from rb.agent import run_supervisor
        run_supervisor()
    elif cmd == "--worker":
        from rb.agent import run_worker
        run_worker()
    elif cmd == "--install":
        from rb.setup_ui import run_install
        run_install(args[1] if len(args) > 1 else None)
    elif cmd == "--uninstall":
        from rb.setup_ui import run_uninstall
        run_uninstall()
    elif cmd == "--setup":
        from rb.setup_ui import run_welcome
        run_welcome()
    else:
        from rb import install
        if not cmd and getattr(sys, "frozen", False) and not install.running_installed():
            from rb.setup_ui import run_welcome
            run_welcome()
            return
        from rb.gui import run_gui
        run_gui(reopen=cmd == "--reopen")


if __name__ == "__main__":
    main()
