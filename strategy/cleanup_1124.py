import os
for p in ["/home/ubuntu/.hermes/profiles/quant/cache/scratch/scan_1124.log",
          "/home/ubuntu/.hermes/profiles/quant/cache/scratch/detail_1124.log"]:
    try:
        print(p, os.path.getsize(p)/1e6, "MB ->", end=" ")
        os.remove(p)
        print("removed")
    except OSError as e:
        print("skip", e)
import subprocess
print(subprocess.run(["df", "-h", "/home"], capture_output=True, text=True).stdout)
