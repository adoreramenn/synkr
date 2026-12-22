"""Creates .venv with the PyTorch build for this computer's GPU.
Override detection with: nvidia, amd, intel or cpu."""
import shutil, subprocess, sys
from pathlib import Path

WINDOWS = sys.platform == "win32"
PYTORCH = "https://download.pytorch.org/whl/"


def gpu_names():
    if WINDOWS:
        return subprocess.run(["powershell", "-NoProfile", "-Command",
                               "(Get-CimInstance Win32_VideoController).Name"],
                              capture_output=True, text=True).stdout.upper()
    ids = {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "INTEL ARC"}
    return " ".join(ids.get(p.read_text().strip(), "")
                    for p in Path("/sys/class/drm").glob("card*/device/vendor"))


names = gpu_names()
kind = sys.argv[1].lower() if len(sys.argv) > 1 else (
    "nvidia" if "NVIDIA" in names else
    "amd" if "AMD" in names else
    "intel" if "ARC" in names else "cpu")
python = [sys.executable]

if kind == "amd" and WINDOWS:
    win10 = sys.getwindowsversion().build < 22000
    if win10 and len(sys.argv) < 2:
        print("AMD GPUs aren't officially supported on Windows 10, so installing the CPU version.")
        print("To try the GPU anyway, run: setup.bat amd")
        kind = "cpu"
    elif subprocess.run(["py", "-3.13", "-c", ""]).returncode:
        sys.exit("AMD needs Python 3.13. Run: py install 3.13   then run setup again.")
    else:
        python = ["py", "-3.13"]

if kind == "nvidia":
    cuda = "cu128" if "RTX 50" in names else "cu126"
    torch = ["torch==2.8.0", "torchaudio==2.8.0", "--index-url", PYTORCH + cuda]
elif kind == "amd" and WINDOWS:
    torch = ["torch[device-all]==2.13.0+rocm10.0.0", "torchaudio==2.11.0.2+rocm10.0.0",
             "--index-url", "https://stable.repo.amd.com/rocm/whl-next/"]
elif kind == "amd":
    torch = ["torch", "torchaudio", "--index-url", PYTORCH + "rocm7.2"]
elif kind == "intel":
    torch = ["torch", "torchaudio", "--index-url", PYTORCH + "xpu"]
elif kind == "cpu":
    torch = ["torch", "torchaudio", "--index-url", PYTORCH + "cpu"]
else:
    sys.exit("Use one of: nvidia, amd, intel, cpu")

print(f"Installing the {kind.upper()} version...")
subprocess.run(python + ["-m", "venv", "--clear", ".venv"], check=True)
venv = ".venv\\Scripts\\python.exe" if WINDOWS else ".venv/bin/python"
for packages in (["--upgrade", "pip"], torch, ["PySide6", "stable-ts", "demucs", "imageio-ffmpeg"]):
    subprocess.run([venv, "-m", "pip", "install"] + packages, check=True)
print("Setup finished.")
