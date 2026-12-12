import ctypes, json, os, sys, threading, time
import tkinter as tk
from ctypes import wintypes as w

u, g = ctypes.windll.user32, ctypes.windll.gdi32
u.SetProcessDPIAware()
u.GetDC.restype = w.HDC
u.ReleaseDC.argtypes = [w.HWND, w.HDC]
u.GetForegroundWindow.restype = w.HWND
g.GetPixel.argtypes = [w.HDC, ctypes.c_int, ctypes.c_int]
g.GetPixel.restype = w.DWORD

class KI(ctypes.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

class MI(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("data", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

class U(ctypes.Union):
    _fields_ = [("ki", KI), ("mi", MI)]

class INPUT(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("u", U)]

def send(i):
    u.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT))

def key(scan, down):
    send(INPUT(1, U(ki=KI(0, scan, 0x8 | (0 if down else 0x2), 0, 0))))

def mouse(down):
    send(INPUT(0, U(mi=MI(0, 0, 0, 0x2 if down else 0x4, 0, 0))))

WALK = [0x11, 0x20, 0x1F, 0x1E]  # W D S A, любая раскладка
running = False
bag = None
left = None
level = 0
status = "F2/F4 — края шкалы, F1 — старт, F3 — стоп"
cfg = (1.5, [0] * 7)

def pixel(x, y):
    dc = u.GetDC(None)
    c = g.GetPixel(dc, x, y)
    u.ReleaseDC(None, dc)
    return (c & 255, c >> 8 & 255, c >> 16 & 255)

def fill():
    """Сколько процентов шкалы изменилось по сравнению с пустой."""
    changed = sum(sum(abs(a - b) for a, b in zip(pixel(x, y), c)) > 60 for x, y, c in bag)
    return round(changed * 100 / len(bag))

def roblox():
    buf = ctypes.create_unicode_buffer(64)
    u.GetWindowTextW(u.GetForegroundWindow(), buf, 64)
    return buf.value == "Roblox"

def release():
    for k in WALK:
        key(k, False)
    mouse(False)

def worker():
    global status, level
    d, last, was = 0, [0] * 7, False
    while True:
        if not running:
            was = False
            time.sleep(0.05)
            continue
        if not was:
            d, last, was = 0, [0] * 7, True
        if not roblox():
            status = "Жду окно Roblox"
            time.sleep(0.3)
            continue
        percent = fill() if bag else None
        level = percent or 0
        if percent is not None and percent >= 90:
            status = f"Сумка {percent}% — пауза"
            time.sleep(1)
            continue
        side, every = cfg
        for i in range(7):
            if every[i] > 0 and time.time() - last[i] >= every[i]:
                key(2 + i, True); time.sleep(0.08); key(2 + i, False)
                last[i] = time.time()
                time.sleep(0.2)
        if not (running and roblox()):
            continue
        status = "Фарм" if percent is None else f"Фарм, сумка ≈{percent}%"
        end = time.time() + side
        mouse(True); key(WALK[d], True)
        while running and roblox() and time.time() < end:
            time.sleep(0.02)
        release()
        d = (d + 1) % 4

BG, CARD, FG, YELLOW = "#1e1f26", "#2a2c36", "#f2f2f2", "#ffc629"
FILE = os.path.splitext(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))[0] + ".json"
try:
    with open(FILE, encoding="utf-8") as f:
        saved = json.load(f)
except (OSError, ValueError):
    saved = {}

def num(var):
    try:
        return max(float(var.get().replace(",", ".")), 0)
    except ValueError:
        return 0

def start():
    global running, status
    running, status = True, "Переключись в Roblox"

def stop():
    global running, status
    running, status = False, "Стоп"

def calibrate(vk):
    global bag, left, status
    p = w.POINT()
    u.GetCursorPos(ctypes.byref(p))
    if vk == 0x71:
        left, bag, status = (p.x, p.y), None, "Левый край ✓ Теперь F4 на правом"
    elif left:
        xs = [left[0] + (p.x - left[0]) * i // 29 for i in range(30)]
        bag = [(x, left[1], pixel(x, left[1])) for x in xs]
        status = "Шкала настроена ✓"
    else:
        status = "Сначала F2 на левом краю"

pressed = set()

def poll():
    global cfg
    every = [num(v) if on.get() else 0 for on, v in slot_vars]
    cfg = (num(side) / 1000 or 1.5, every)
    for vk in (0x70, 0x71, 0x72, 0x73):  # F1 F2 F3 F4
        down = bool(u.GetAsyncKeyState(vk) & 0x8000)
        if down and vk not in pressed:
            if vk == 0x70:
                start()
            elif vk == 0x72:
                stop()
            else:
                calibrate(vk)
        pressed.add(vk) if down else pressed.discard(vk)
    label.config(text=status, fg=YELLOW if running else FG)
    canvas.coords(progress, 0, 0, 260 * level / 100, 14)
    root.after(30, poll)

def close():
    data = {"side": side.get(), "slots": [[on.get(), v.get()] for on, v in slot_vars]}
    try:
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except OSError:
        pass
    root.destroy()

root = tk.Tk()
root.title("Bee Macro")
root.configure(bg=BG, padx=12, pady=12)
root.attributes("-topmost", True)
root.resizable(False, False)

def text(parent, t, color=FG, size=10):
    return tk.Label(parent, text=t, bg=parent["bg"], fg=color, font=("Segoe UI", size))

def card(title):
    box = tk.Frame(root, bg=CARD, padx=10, pady=8)
    box.pack(fill="x", pady=4)
    text(box, title, YELLOW, 11).grid(row=0, column=0, columnspan=3, sticky="w")
    return box

def entry(parent, value, row, col):
    var = tk.StringVar(value=value)
    tk.Entry(parent, textvariable=var, width=7, bg=BG, fg=FG, insertbackground=FG,
             relief="flat", justify="center").grid(row=row, column=col, padx=6, pady=2)
    return var

text(root, "🐝 Bee Macro", YELLOW, 16).pack()
label = text(root, status)
label.pack(pady=4)
canvas = tk.Canvas(root, width=260, height=14, bg=CARD, highlightthickness=0)
canvas.pack()
progress = canvas.create_rectangle(0, 0, 0, 14, fill=YELLOW, width=0)

box = card("Шкала пыльцы (сумка пустая)")
text(box, "F2 на левом краю, F4 на правом").grid(row=1, column=0, sticky="w")

box = card("Ходьба")
text(box, "Сторона квадрата, мс").grid(row=1, column=0, sticky="w")
side = entry(box, saved.get("side", "1500"), 1, 1)

box = card("Слоты (галочка = использовать)")
text(box, "каждые, сек").grid(row=1, column=1)
slot_vars = []
for i in range(7):
    on_value, seconds = saved.get("slots", [[False, "30"]] * 7)[i]
    on = tk.BooleanVar(value=on_value)
    tk.Checkbutton(box, text=f"Слот {i + 1}", variable=on, bg=CARD, fg=FG, selectcolor=BG,
                   activebackground=CARD, activeforeground=FG).grid(row=i + 2, column=0, sticky="w")
    slot_vars.append((on, entry(box, seconds, i + 2, 1)))

row = tk.Frame(root, bg=BG)
row.pack(fill="x", pady=(8, 0))
for t, color, action in (("▶ Старт (F1)", "#3fb95f", start), ("■ Стоп (F3)", "#e5534b", stop)):
    tk.Button(row, text=t, bg=color, fg="white", relief="flat", font=("Segoe UI", 12, "bold"),
              command=action).pack(side="left", expand=True, fill="x", padx=3, ipady=6)

root.protocol("WM_DELETE_WINDOW", close)
threading.Thread(target=worker, daemon=True).start()
poll()
root.mainloop()
running = False
release()
