import os
import tkinter as tk
import threading
import time
import serial
import serial.tools.list_ports

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

BAUDRATE = 9600
POLL_MS = 300
SENSOR_SLOTS = 4   # Puestos 1 al 4 (reales con Arduino)
TOTAL_SLOTS = 18   # Total visual en la maqueta
IMG_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "autos")


class ParkingApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Sistema de Parqueo Inteligente - 18 Puestos")
        self.root.geometry("1160x660")
        self.root.configure(bg="#0f172a")

        self.ser = None
        self.connected_port = None
        self.running = True
        self.lock = threading.Lock()
        self.states = [0] * SENSOR_SLOTS  # 0 = Disponible, 1 = Ocupado

        self.car_images = {}
        self._load_car_images()

        self._build_ui()
        self._start_serial_thread()
        self._schedule_ui_update()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _load_car_images(self):
        if not HAS_PIL or not os.path.isdir(IMG_FOLDER):
            return
        for i in range(1, TOTAL_SLOTS + 1):
            for ext in (".png", ".jpg", ".jpeg", ".webp"):
                path = os.path.join(IMG_FOLDER, f"p{i}{ext}")
                if os.path.exists(path):
                    try:
                        img = Image.open(path).convert("RGBA")
                        img = img.resize((95, 65), Image.Resampling.LANCZOS)
                        self.car_images[i - 1] = ImageTk.PhotoImage(img)
                        break
                    except Exception:
                        pass

    def _build_ui(self):
        # Encabezado
        header = tk.Frame(self.root, bg="#1e293b", padx=18, pady=12)
        header.pack(fill="x")

        tk.Label(
            header,
            text="SISTEMA DE PARQUEO INTELIGENTE (18 ESPACIOS)",
            font=("Segoe UI", 15, "bold"),
            fg="#f8fafc",
            bg="#1e293b",
        ).pack(side="left")

        self.status_lbl = tk.Label(
            header,
            text="● Desconectado",
            font=("Segoe UI", 11, "bold"),
            fg="#f87171",
            bg="#1e293b",
        )
        self.status_lbl.pack(side="right", padx=(0, 12))

        tk.Button(
            header,
            text="Reintentar conexión",
            font=("Segoe UI", 10, "bold"),
            bg="#2563eb",
            fg="#ffffff",
            activebackground="#1d4ed8",
            activeforeground="#ffffff",
            relief="flat",
            padx=12,
            pady=4,
            cursor="hand2",
            command=self.retry_connection,
        ).pack(side="right")

        # Contenedor principal
        body = tk.Frame(self.root, bg="#0f172a", padx=16, pady=14)
        body.pack(fill="both", expand=True)

        # Columna izquierda
        left = tk.Frame(body, bg="#0f172a", width=295)
        left.pack(side="left", fill="y", padx=(0, 14))

        gen_card = tk.Frame(left, bg="#1e293b", padx=16, pady=14)
        gen_card.pack(fill="x", pady=(0, 12))

        tk.Label(
            gen_card,
            text="RESUMEN GENERAL",
            font=("Segoe UI", 10, "bold"),
            fg="#94a3b8",
            bg="#1e293b",
        ).pack(anchor="w", pady=(0, 8))

        self.total_lbl = self._metric_row(gen_card, "Espacios totales:", str(TOTAL_SLOTS), "#e2e8f0")
        self.occ_lbl = self._metric_row(gen_card, "Ocupados:", str(TOTAL_SLOTS - SENSOR_SLOTS), "#f87171")
        self.free_lbl = self._metric_row(gen_card, "Disponibles:", str(SENSOR_SLOTS), "#4ade80")

        list_card = tk.Frame(left, bg="#1e293b", padx=16, pady=14)
        list_card.pack(fill="both", expand=True)

        tk.Label(
            list_card,
            text="ESTADO EN TIEMPO REAL",
            font=("Segoe UI", 10, "bold"),
            fg="#94a3b8",
            bg="#1e293b",
        ).pack(anchor="w", pady=(0, 8))

        self.slot_rows = []
        for i in range(SENSOR_SLOTS):
            row = tk.Frame(list_card, bg="#0f172a", padx=12, pady=9)
            row.pack(fill="x", pady=4)
            tk.Label(
                row,
                text=f"Puesto {i + 1}",
                font=("Segoe UI", 11, "bold"),
                fg="#f8fafc",
                bg="#0f172a",
            ).pack(side="left")
            state_lbl = tk.Label(
                row,
                text="Disponible",
                font=("Segoe UI", 11, "bold"),
                fg="#4ade80",
                bg="#0f172a",
            )
            state_lbl.pack(side="right")
            self.slot_rows.append(state_lbl)

        tk.Label(
            list_card,
            text="Puestos 5 al 18: ocupados por\ndefecto en la maqueta.\n\nFotos: carpeta 'autos/p1.jpg'\nhasta 'autos/p18.jpg'.",
            font=("Segoe UI", 9),
            fg="#94a3b8",
            bg="#1e293b",
            justify="left",
        ).pack(anchor="w", pady=(12, 0))

        # Columna derecha: Plano visual de 18 espacios (6x3)
        right = tk.Frame(body, bg="#1e293b", padx=16, pady=14)
        right.pack(side="left", fill="both", expand=True)

        top_bar = tk.Frame(right, bg="#1e293b")
        top_bar.pack(fill="x", pady=(0, 10))

        tk.Label(
            top_bar,
            text="PLANO DEL PARKING",
            font=("Segoe UI", 11, "bold"),
            fg="#94a3b8",
            bg="#1e293b",
        ).pack(side="left")

        tk.Label(
            top_bar,
            text="■ Disponible   ■ Ocupado",
            font=("Segoe UI", 9, "bold"),
            fg="#cbd5e1",
            bg="#1e293b",
        ).pack(side="right")

        grid = tk.Frame(right, bg="#1e293b")
        grid.pack(fill="both", expand=True)

        cols = 6
        rows = 3
        for c in range(cols):
            grid.columnconfigure(c, weight=1, uniform="col")
        for r in range(rows):
            grid.rowconfigure(r, weight=1, uniform="row")

        self.slot_boxes = []
        for i in range(TOTAL_SLOTS):
            r, c = divmod(i, cols)
            is_sensor = i < SENSOR_SLOTS

            if is_sensor:
                bg = "#14532d"
                border = "#22c55e"
                sub_txt = "DISPONIBLE"
                sub_fg = "#dcfce7"
            else:
                bg = "#7f1d1d"
                border = "#ef4444"
                sub_txt = "OCUPADO"
                sub_fg = "#fee2e2"

            box = tk.Frame(
                grid,
                bg=bg,
                highlightbackground=border,
                highlightthickness=2,
                padx=8,
                pady=8,
            )
            box.grid(row=r, column=c, sticky="nsew", padx=5, pady=5)

            title = tk.Label(
                box,
                text=f"P{i + 1}",
                font=("Segoe UI", 11, "bold"),
                fg="#ffffff",
                bg=bg,
            )
            title.pack(anchor="w")

            if not is_sensor and i in self.car_images:
                icon = tk.Label(box, image=self.car_images[i], bg=bg)
            else:
                icon = tk.Label(
                    box,
                    text="✓" if is_sensor else "🚗",
                    font=("Segoe UI", 24),
                    fg=sub_fg,
                    bg=bg,
                )
            icon.pack(expand=True)

            sub = tk.Label(
                box,
                text=sub_txt,
                font=("Segoe UI", 9, "bold"),
                fg=sub_fg,
                bg=bg,
            )
            sub.pack()

            self.slot_boxes.append((box, title, icon, sub, is_sensor))

    def _metric_row(self, parent, label, value, color):
        frame = tk.Frame(parent, bg="#1e293b")
        frame.pack(fill="x", pady=2)
        tk.Label(
            frame,
            text=label,
            font=("Segoe UI", 10),
            fg="#cbd5e1",
            bg="#1e293b",
        ).pack(side="left")
        val_lbl = tk.Label(
            frame,
            text=value,
            font=("Segoe UI", 10, "bold"),
            fg=color,
            bg="#1e293b",
        )
        val_lbl.pack(side="right")
        return val_lbl

    def _find_candidate_ports(self):
        ports = list(serial.tools.list_ports.comports())
        prioritized = []
        others = []
        for p in ports:
            desc = f"{p.device} {p.description}".lower()
            if any(k in desc for k in ("usb", "ch340", "cp210", "ftdi", "arduino", "serial")):
                prioritized.append(p.device)
            elif p.device.upper() != "COM1":
                others.append(p.device)
        return prioritized + others

    def _close_serial(self):
        if self.ser is not None:
            try:
                self.ser.close()
            except Exception:
                pass
            self.ser = None
            self.connected_port = None

    def retry_connection(self):
        with self.lock:
            self._close_serial()

    def _start_serial_thread(self):
        t = threading.Thread(target=self._serial_loop, daemon=True)
        t.start()

    def _serial_loop(self):
        while self.running:
            with self.lock:
                ser = self.ser

            if ser is None:
                for port in self._find_candidate_ports():
                    try:
                        candidate = serial.Serial(port, BAUDRATE, timeout=1)
                        time.sleep(1.2)
                        with self.lock:
                            self.ser = candidate
                            self.connected_port = port
                        break
                    except Exception:
                        continue
                time.sleep(1.0)
                continue

            try:
                raw = ser.readline().decode("utf-8", errors="ignore").strip()
                if raw:
                    parts = [x.strip() for x in raw.split(",")]
                    if len(parts) == SENSOR_SLOTS and all(x in ("0", "1") for x in parts):
                        parsed = [int(x) for x in parts]
                        with self.lock:
                            self.states = parsed
            except Exception:
                with self.lock:
                    self._close_serial()
                time.sleep(0.5)

    def _schedule_ui_update(self):
        if not self.running:
            return
        self._update_ui()
        self.root.after(POLL_MS, self._schedule_ui_update)

    def _update_ui(self):
        with self.lock:
            states = list(self.states)
            port = self.connected_port

        if port:
            self.status_lbl.config(text=f"● Conectado ({port})", fg="#4ade80")
        else:
            self.status_lbl.config(text="● Desconectado", fg="#f87171")

        # Puestos 5-18 siempre se cuentan como ocupados (14)
        fixed_occupied = TOTAL_SLOTS - SENSOR_SLOTS
        occupied = sum(states) + fixed_occupied
        available = TOTAL_SLOTS - occupied
        self.occ_lbl.config(text=str(occupied))
        self.free_lbl.config(text=str(available))

        for i in range(SENSOR_SLOTS):
            is_occ = states[i] == 1
            lbl = self.slot_rows[i]
            box, title, icon, sub, _ = self.slot_boxes[i]

            if is_occ:
                lbl.config(text="Ocupado", fg="#f87171")
                bg = "#7f1d1d"
                border = "#ef4444"
                sub_txt = "OCUPADO"
                fg_txt = "#fee2e2"
                if i in self.car_images:
                    icon.config(image=self.car_images[i], text="", bg=bg)
                else:
                    icon.config(image="", text="🚗", bg=bg, fg=fg_txt)
            else:
                lbl.config(text="Disponible", fg="#4ade80")
                bg = "#14532d"
                border = "#22c55e"
                sub_txt = "DISPONIBLE"
                fg_txt = "#dcfce7"
                icon.config(image="", text="✓", bg=bg, fg=fg_txt)

            box.config(bg=bg, highlightbackground=border)
            title.config(bg=bg)
            sub.config(text=sub_txt, bg=bg, fg=fg_txt)

    def _on_close(self):
        self.running = False
        with self.lock:
            self._close_serial()self._close_serial()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = ParkingApp(root)
    root.mainloop()
