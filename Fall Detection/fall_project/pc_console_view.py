"""Console live view (no GUI). Shows heat + detection state in terminal."""
import sys, time, serial, numpy as np
PORT = sys.argv[1] if len(sys.argv) > 1 else "COM8"
W,H=32,24
ser = serial.Serial(PORT,115200,timeout=1)
print("LIVE VIEW (Ctrl+C to stop)")
while True:
    line = ser.readline()
    if not line.startswith(b"F,"):
        continue
    p=line.strip().split(b",")
    if len(p) < 10+W*H:
        continue
    try:
        frame_no=p[1].decode(); state=p[2].decode(); posture=p[3].decode()
        area=p[4].decode(); y=p[5].decode(); h=p[6].decode(); asp=p[7].decode()
        alert=p[8].decode()=="1"; pending=p[9].decode()=="1"
        vals=np.array(p[10:10+W*H],dtype=np.float32).reshape(H,W)/50.0
    except Exception:
        continue
    flag = " *** ALERT ***" if alert else (" (pending)" if pending else "")
    print(f"\nframe {frame_no} | min {vals.min():.1f}C max {vals.max():.1f}C | {state}/{posture} area={area} y={y} h={h} asp={asp}{flag}")
    # small ascii map (downsampled rows)
    chars=" .:-=+*#%@"
    for r in range(0,H,2):
        row=""
        for c in range(0,W,2):
            t=vals[r,c]
            v=int((t-20)/2)
            v=0 if v<0 else (9 if v>9 else v)
            row+=chars[v]
        print(row)
    sys.stdout.flush()
