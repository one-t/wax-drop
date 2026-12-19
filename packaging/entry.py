"""PyInstaller entry point: the frozen engine runs the same CLI as `auto-dj`."""
from auto_dj.cli import main

if __name__ == "__main__":
    main(prog_name="auto-dj")
