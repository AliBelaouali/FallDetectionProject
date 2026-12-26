"""Resend real CSV files already stored on the device to the PC collector.

Run this on the device while auto_collect.py is running on the PC.
It uploads every /flash/real_*.csv whose label is recognized.
"""
import os

import real_upload

ALLOWED_LABELS = ("falling", "falled", "walking", "sitting",
                  "sitdown", "lying", "sleeping", "empty")

files = [name for name in os.listdir()
         if name.startswith("real_") and name.endswith(".csv")]
if not files:
    print("No real_*.csv files on device")
else:
    print("Found", len(files), "real CSV file(s) on device")
    for filename in sorted(files):
        parts = filename.split("_")
        label = parts[2] if len(parts) > 2 else ""
        if label not in ALLOWED_LABELS:
            print("skip unknown label:", filename)
            continue
        real_upload.upload_one(filename, label)
    print("DONE")
