import json
import os
import tkinter as tk
from tkinter import ttk, messagebox
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Dict, List, Optional, Tuple


DATA_FILE = "app_data.json"


# =========================
# Palīgfunkcijas
# =========================

def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def safe_float(s: str) -> Optional[float]:
    try:
        v = float(s.replace(",", ".").strip())
        return v
    except Exception:
        return None


def safe_int(s: str) -> Optional[int]:
    try:
        v = int(s.strip())
        return v
    except Exception:
        return None


def choose_unit(ch_type: str) -> str:
    t = (ch_type or "").strip().lower()
    if "sol" in t or "step" in t:
        return "steps"
    if "pietup" in t or "reps" in t or "atkār" in t:
        return "reps"
    return "km"


def points_for_result(value: float, unit: str) -> int:
    """
    Vienkārša punktu sistēma:
    - km: 10 punkti par 1 km
    - steps: 1 punkts par 100 soļiem
    - reps: 1 punkts par 10 atkārtojumiem
    """
    if value <= 0:
        return 0
    if unit == "km":
        return max(0, int(round(value * 10)))
    if unit == "steps":
        return max(0, int(value // 100))
    if unit == "reps":
        return max(0, int(value // 10))
    return 0


BADGE_RULES = [
    ("Pirmais rezultāts", lambda user, data: len(user["history"]) >= 1),
    ("100 punkti", lambda user, data: user["points"] >= 100),
    ("500 punkti", lambda user, data: user["points"] >= 500),
    ("10 aktivitātes", lambda user, data: len(user["history"]) >= 10),
]


# =========================
# Datu modeļi
# =========================

@dataclass
class Challenge:
    id: int
    type: str
    name: str
    duration_days: int
    created_at: str


@dataclass
class ActivityResult:
    id: int
    challenge_id: int
    method: str          # "manual" vai "sync"
    value: float
    unit: str
    recorded_at: str
    approved: bool
    points_awarded: int


# =========================
# Datu slānis (drošāks)
# =========================

class DataStore:
    def __init__(self, path: str = DATA_FILE):
        self.path = path
        self.data = self._load()

    def _default(self) -> dict:
        return {
            "user": {
                "name": "Skolēns",
                "points": 0,
                "badges": [],
                "history": []
            },
            "challenges": []
        }

    def _load(self) -> dict:
        if not os.path.exists(self.path):
            return self._default()
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                d = json.load(f)
            # minimāla “schema” pārbaude
            if "user" not in d or "challenges" not in d:
                return self._default()
            d["user"].setdefault("name", "Skolēns")
            d["user"].setdefault("points", 0)
            d["user"].setdefault("badges", [])
            d["user"].setdefault("history", [])
            d.setdefault("challenges", [])
            return d
        except Exception:
            # ja fails bojāts, labāk atgriezt tukšu nekā mest kļūdu
            return self._default()

    def save(self) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def reset(self) -> None:
        if os.path.exists(self.path):
            os.remove(self.path)
        self.data = self._default()

    def next_id(self, key: str, subkey: Optional[str] = None) -> int:
        if subkey:
            items = self.data[key][subkey]
        else:
            items = self.data[key]
        return (max([x.get("id", 0) for x in items], default=0) + 1)

    # ---- Challenges ----

    def list_challenges(self) -> List[dict]:
        return list(self.data["challenges"])

    def get_challenge(self, ch_id: int) -> Optional[dict]:
        for ch in self.data["challenges"]:
            if ch.get("id") == ch_id:
                return ch
        return None

    def add_challenge(self, ch_type: str, name: str, duration_days: int) -> Challenge:
        ch = Challenge(
            id=self.next_id("challenges"),
            type=ch_type.strip(),
            name=name.strip(),
            duration_days=duration_days,
            created_at=now_iso()
        )
        self.data["challenges"].append(asdict(ch))
        self.save()
        return ch

    # ---- Results / user ----

    def add_result(
        self,
        challenge_id: int,
        method: str,
        value: float,
        approved: bool
    ) -> Tuple[ActivityResult, List[str]]:
        ch = self.get_challenge(challenge_id)
        if not ch:
            raise ValueError("Izaicinājums nav atrasts.")

        unit = choose_unit(ch.get("type", ""))
        pts = points_for_result(value, unit) if approved else 0

        r = ActivityResult(
            id=self.next_id("user", "history"),
            challenge_id=challenge_id,
            method=method,
            value=value,
            unit=unit,
            recorded_at=now_iso(),
            approved=approved,
            points_awarded=pts
        )
        self.data["user"]["history"].append(asdict(r))

        if approved:
            self.data["user"]["points"] = int(self.data["user"]["points"]) + int(pts)

        new_badges = self._award_badges()
        self.save()
        return r, new_badges

    def _award_badges(self) -> List[str]:
        user = self.data["user"]
        new_badges = []
        for badge_name, rule in BADGE_RULES:
            if badge_name not in user["badges"] and rule(user, self.data):
                user["badges"].append(badge_name)
                new_badges.append(badge_name)
        return new_badges

    def set_user_name(self, name: str) -> None:
        self.data["user"]["name"] = name.strip()
        self.save()

    def stats(self) -> dict:
        user = self.data["user"]
        history = user.get("history", [])
        totals: Dict[str, float] = {}
        approved_count = 0
        for r in history:
            if r.get("approved"):
                approved_count += 1
                unit = r.get("unit", "?")
                totals[unit] = totals.get(unit, 0.0) + float(r.get("value", 0))

        return {
            "name": user.get("name", "Skolēns"),
            "points": int(user.get("points", 0)),
            "badges": list(user.get("badges", [])),
            "activity_count": len(history),
            "approved_count": approved_count,
            "totals": totals,
            "history": history
        }


# =========================
# UI Komponentes
# =========================

class ModalDialog(tk.Toplevel):
    """Vienkāršs modal dialogs ar centrēšanu."""
    def __init__(self, parent: tk.Tk, title: str):
        super().__init__(parent)
        self.parent = parent
        self.title(title)
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.bind("<Escape>", lambda e: self.destroy())

        self._center()

    def _center(self):
        self.update_idletasks()
        pw = self.parent.winfo_width()
        ph = self.parent.winfo_height()
        px = self.parent.winfo_rootx()
        py = self.parent.winfo_rooty()
        w = self.winfo_reqwidth()
        h = self.winfo_reqheight()
        x = px + (pw - w) // 2
        y = py + (ph - h) // 2
        self.geometry(f"+{max(0,x)}+{max(0,y)}")


class CreateChallengeDialog(ModalDialog):
    def __init__(self, parent: tk.Tk, on_submit):
        super().__init__(parent, "Izveidot izaicinājumu")
        self.on_submit = on_submit

        container = ttk.Frame(self, padding=16)
        container.grid(row=0, column=0, sticky="nsew")

        ttk.Label(container, text="Izaicinājuma veids").grid(row=0, column=0, sticky="w")
        self.type_var = tk.StringVar(value="Skriešana")
        self.type_cb = ttk.Combobox(
            container,
            textvariable=self.type_var,
            values=["Skriešana", "Soļi", "Pietupieni", "Velo", "Pastaiga", "Cits"],
            state="readonly",
            width=28
        )
        self.type_cb.grid(row=1, column=0, sticky="ew", pady=(4, 10))

        ttk.Label(container, text="Nosaukums").grid(row=2, column=0, sticky="w")
        self.name_var = tk.StringVar()
        self.name_entry = ttk.Entry(container, textvariable=self.name_var, width=32)
        self.name_entry.grid(row=3, column=0, sticky="ew", pady=(4, 10))

        ttk.Label(container, text="Ilgums (dienās)").grid(row=4, column=0, sticky="w")
        self.days_var = tk.StringVar(value="7")
        self.days_entry = ttk.Entry(container, textvariable=self.days_var, width=12)
        self.days_entry.grid(row=5, column=0, sticky="w", pady=(4, 12))

        btns = ttk.Frame(container)
        btns.grid(row=6, column=0, sticky="ew")
        btns.columnconfigure(0, weight=1)
        btns.columnconfigure(1, weight=1)

        ttk.Button(btns, text="Atcelt", command=self.destroy).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ttk.Button(btns, text="Izveidot", command=self._submit).grid(row=0, column=1, sticky="ew", padx=(6, 0))

        self.name_entry.focus_set()

    def _submit(self):
        ch_type = self.type_var.get().strip()
        name = self.name_var.get().strip()
        days = safe_int(self.days_var.get())

        if not name:
            messagebox.showerror("Kļūda", "Nosaukums nedrīkst būt tukšs.", parent=self)
            return
        if days is None or days <= 0:
            messagebox.showerror("Kļūda", "Ilgumam jābūt pozitīvam skaitlim (dienās).", parent=self)
            return

        self.on_submit(ch_type, name, days)
        self.destroy()


class AddResultDialog(ModalDialog):
    def __init__(self, parent: tk.Tk, challenges: List[dict], on_submit):
        super().__init__(parent, "Pievienot rezultātu")
        self.on_submit = on_submit
        self.challenges = challenges

        container = ttk.Frame(self, padding=16)
        container.grid(row=0, column=0, sticky="nsew")
        container.columnconfigure(0, weight=1)

        ttk.Label(container, text="Izaicinājums").grid(row=0, column=0, sticky="w")
        self.ch_var = tk.StringVar()
        self.ch_cb = ttk.Combobox(container, textvariable=self.ch_var, state="readonly", width=44)
        self.ch_cb["values"] = [f'{c["id"]} — {c["name"]} ({c["type"]})' for c in challenges]
        if challenges:
            self.ch_var.set(self.ch_cb["values"][0])
        self.ch_cb.grid(row=1, column=0, sticky="ew", pady=(4, 10))
        self.ch_cb.bind("<<ComboboxSelected>>", lambda e: self._update_unit())

        row2 = ttk.Frame(container)
        row2.grid(row=2, column=0, sticky="ew")
        row2.columnconfigure(0, weight=1)
        row2.columnconfigure(1, weight=1)

        left = ttk.Frame(row2)
        right = ttk.Frame(row2)
        left.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        right.grid(row=0, column=1, sticky="ew")

        ttk.Label(left, text="Metode").grid(row=0, column=0, sticky="w")
        self.method_var = tk.StringVar(value="manual")
        self.method_cb = ttk.Combobox(left, textvariable=self.method_var, values=["manual", "sync"], state="readonly", width=18)
        self.method_cb.grid(row=1, column=0, sticky="w", pady=(4, 10))

        ttk.Label(right, text="Vērtība").grid(row=0, column=0, sticky="w")
        self.value_var = tk.StringVar()
        self.value_entry = ttk.Entry(right, textvariable=self.value_var, width=18)
        self.value_entry.grid(row=1, column=0, sticky="w", pady=(4, 6))

        self.unit_label = ttk.Label(right, text="Vienība: —")
        self.unit_label.grid(row=2, column=0, sticky="w", pady=(0, 10))

        self.approved_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(container, text="Apstiprināt (piešķir punktus)", variable=self.approved_var).grid(
            row=3, column=0, sticky="w", pady=(0, 12)
        )

        btns = ttk.Frame(container)
        btns.grid(row=4, column=0, sticky="ew")
        btns.columnconfigure(0, weight=1)
        btns.columnconfigure(1, weight=1)

        ttk.Button(btns, text="Atcelt", command=self.destroy).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ttk.Button(btns, text="Saglabāt", command=self._submit).grid(row=0, column=1, sticky="ew", padx=(6, 0))

        self._update_unit()
        self.value_entry.focus_set()

    def _parse_ch_id(self) -> Optional[int]:
        s = self.ch_var.get().strip()
        if not s:
            return None
        try:
            return int(s.split("—")[0].strip())
        except Exception:
            return None

    def _update_unit(self):
        ch_id = self._parse_ch_id()
        unit = "—"
        if ch_id is not None:
            ch = next((c for c in self.challenges if c.get("id") == ch_id), None)
            if ch:
                unit = choose_unit(ch.get("type", ""))
        self.unit_label.config(text=f"Vienība: {unit}")

    def _submit(self):
        ch_id = self._parse_ch_id()
        if ch_id is None:
            messagebox.showerror("Kļūda", "Izvēlies izaicinājumu.", parent=self)
            return

        value = safe_float(self.value_var.get())
        if value is None or value <= 0:
            messagebox.showerror("Kļūda", "Vērtībai jābūt pozitīvam skaitlim.", parent=self)
            return

        method = self.method_var.get().strip()
        if method not in ("manual", "sync"):
            messagebox.showerror("Kļūda", "Metode nav korekta.", parent=self)
            return

        approved = bool(self.approved_var.get())
        self.on_submit(ch_id, method, value, approved)
        self.destroy()


# =========================
# Galvenā aplikācija
# =========================

class SportApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Skolēnu sporta aplikācija")
        self.geometry("1100x650")
        self.minsize(980, 600)

        self.store = DataStore()

        self._setup_style()
        self._build_layout()
        self.refresh_all()

    def _setup_style(self):
        # Theme
        style = ttk.Style()
        # mēģinām “clam”, jo tas parasti izskatās modernāk nekā default
        try:
            style.theme_use("clam")
        except Exception:
            pass

        # Base fonts
        self.option_add("*Font", ("Segoe UI", 10))


        # Modernāks "card" izskats
        style.configure("App.TFrame", background="#F5F7FA")
        style.configure("Card.TFrame", background="white")
        style.configure("Sidebar.TFrame", background="#111827")
        style.configure("Sidebar.TLabel", background="#111827", foreground="#E5E7EB")
        style.configure("Title.TLabel", background="#F5F7FA", foreground="#111827", font=("Segoe UI", 16, "bold"))
        style.configure("Muted.TLabel", background="#F5F7FA", foreground="#6B7280")
        style.configure("CardTitle.TLabel", background="white", foreground="#111827", font=("Segoe UI", 12, "bold"))
        style.configure("CardText.TLabel", background="white", foreground="#374151")

        style.configure("Nav.TButton", padding=(12, 10))
        style.map("Nav.TButton",
                  background=[("active", "#1F2937")],
                  foreground=[("active", "#F9FAFB")])

        style.configure("Primary.TButton", padding=(12, 10))
        style.configure("Danger.TButton", padding=(12, 10))

        # Treeview tweaks
        style.configure("Treeview", rowheight=28)
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))

    def _build_layout(self):
        # Root background
        root = ttk.Frame(self, style="App.TFrame")
        root.pack(fill="both", expand=True)

        root.columnconfigure(1, weight=1)
        root.rowconfigure(0, weight=1)

        # Sidebar
        self.sidebar = ttk.Frame(root, style="Sidebar.TFrame", width=230)
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_propagate(False)

        # Main area
        self.main = ttk.Frame(root, style="App.TFrame")
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.columnconfigure(0, weight=1)
        self.main.rowconfigure(1, weight=1)

        # Sidebar content
        ttk.Label(self.sidebar, text="SPORTA APP", style="Sidebar.TLabel", font=("Segoe UI", 12, "bold")).pack(
            anchor="w", padx=14, pady=(16, 8)
        )
        ttk.Label(self.sidebar, text="Skolēnu prototips", style="Sidebar.TLabel").pack(
            anchor="w", padx=14, pady=(0, 16)
        )

        self.nav_var = tk.StringVar(value="dashboard")

        self.btn_dashboard = ttk.Button(self.sidebar, text="🏠  Pārskats", style="Nav.TButton",
                                        command=lambda: self.show_view("dashboard"))
        self.btn_challenges = ttk.Button(self.sidebar, text="🎯  Izaicinājumi", style="Nav.TButton",
                                         command=lambda: self.show_view("challenges"))
        self.btn_results = ttk.Button(self.sidebar, text="✅  Rezultāti", style="Nav.TButton",
                                      command=lambda: self.show_view("results"))
        self.btn_profile = ttk.Button(self.sidebar, text="👤  Profils", style="Nav.TButton",
                                      command=lambda: self.show_view("profile"))

        for b in [self.btn_dashboard, self.btn_challenges, self.btn_results, self.btn_profile]:
            b.pack(fill="x", padx=10, pady=6)

        ttk.Separator(self.sidebar).pack(fill="x", padx=10, pady=14)

        ttk.Button(self.sidebar, text="🔄  Atsvaidzināt", style="Nav.TButton", command=self.refresh_all).pack(
            fill="x", padx=10, pady=6
        )
        ttk.Button(self.sidebar, text="🗑️  Notīrīt datus", style="Nav.TButton", command=self.reset_data).pack(
            fill="x", padx=10, pady=6
        )

        # Header + status bar
        self.header = ttk.Frame(self.main, style="App.TFrame")
        self.header.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 10))
        self.header.columnconfigure(0, weight=1)

        self.title_label = ttk.Label(self.header, text="Pārskats", style="Title.TLabel")
        self.title_label.grid(row=0, column=0, sticky="w")

        self.subtitle_label = ttk.Label(self.header, text="Ātrs kopsavilkums par progresu", style="Muted.TLabel")
        self.subtitle_label.grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.content = ttk.Frame(self.main, style="App.TFrame")
        self.content.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 10))
        self.content.columnconfigure(0, weight=1)
        self.content.rowconfigure(0, weight=1)

        self.status = ttk.Label(self.main, text="Gatavs", style="Muted.TLabel")
        self.status.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 12))

        # Views
        self.views: Dict[str, ttk.Frame] = {}
        self._build_views()

        self.show_view("dashboard")

    def _build_views(self):
        self.views["dashboard"] = self._view_dashboard()
        self.views["challenges"] = self._view_challenges()
        self.views["results"] = self._view_results()
        self.views["profile"] = self._view_profile()

        for v in self.views.values():
            v.grid(row=0, column=0, sticky="nsew")
            v.grid_remove()

    # ---------------------
    # Views
    # ---------------------

    def _card(self, parent, title: str) -> ttk.Frame:
        card = ttk.Frame(parent, style="Card.TFrame", padding=14)
        card.pack_propagate(False)
        ttk.Label(card, text=title, style="CardTitle.TLabel").pack(anchor="w")
        return card

    def _view_dashboard(self) -> ttk.Frame:
        frame = ttk.Frame(self.content, style="App.TFrame")
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)

        # Cards row
        row = ttk.Frame(frame, style="App.TFrame")
        row.grid(row=0, column=0, columnspan=2, sticky="ew")
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=1)
        row.columnconfigure(2, weight=1)

        self.card_points = ttk.Frame(row, style="Card.TFrame", padding=14)
        self.card_points.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        ttk.Label(self.card_points, text="Punkti", style="CardTitle.TLabel").pack(anchor="w")
        self.points_big = ttk.Label(self.card_points, text="0", font=("Segoe UI", 24, "bold"), background="white")
        self.points_big.pack(anchor="w", pady=(6, 0))

        self.card_acts = ttk.Frame(row, style="Card.TFrame", padding=14)
        self.card_acts.grid(row=0, column=1, sticky="ew", padx=10)
        ttk.Label(self.card_acts, text="Aktivitātes", style="CardTitle.TLabel").pack(anchor="w")
        self.acts_big = ttk.Label(self.card_acts, text="0", font=("Segoe UI", 24, "bold"), background="white")
        self.acts_big.pack(anchor="w", pady=(6, 0))

        self.card_badges = ttk.Frame(row, style="Card.TFrame", padding=14)
        self.card_badges.grid(row=0, column=2, sticky="ew", padx=(10, 0))
        ttk.Label(self.card_badges, text="Nozīmītes", style="CardTitle.TLabel").pack(anchor="w")
        self.badges_big = ttk.Label(self.card_badges, text="—", font=("Segoe UI", 14, "bold"), background="white")
        self.badges_big.pack(anchor="w", pady=(10, 0))

        # Quick actions + recent
        lower = ttk.Frame(frame, style="App.TFrame")
        lower.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(12, 0))
        lower.columnconfigure(0, weight=1)
        lower.columnconfigure(1, weight=2)
        lower.rowconfigure(0, weight=1)

        left = ttk.Frame(lower, style="Card.TFrame", padding=14)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        ttk.Label(left, text="Ātrās darbības", style="CardTitle.TLabel").pack(anchor="w")

        ttk.Button(left, text="🎯 Izveidot izaicinājumu", style="Primary.TButton",
                   command=self.open_create_challenge).pack(fill="x", pady=(10, 8))
        ttk.Button(left, text="✅ Pievienot rezultātu", style="Primary.TButton",
                   command=self.open_add_result).pack(fill="x")

        right = ttk.Frame(lower, style="Card.TFrame", padding=14)
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        ttk.Label(right, text="Pēdējās aktivitātes", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")

        cols = ("time", "challenge", "value", "unit", "points")
        self.recent_tree = ttk.Treeview(right, columns=cols, show="headings", height=10)
        for c, t in [("time", "Laiks"), ("challenge", "Izaicinājums"), ("value", "Vērtība"), ("unit", "Vienība"), ("points", "Punkti")]:
            self.recent_tree.heading(c, text=t)

        self.recent_tree.column("time", width=170)
        self.recent_tree.column("challenge", width=300)
        self.recent_tree.column("value", width=90, anchor="e")
        self.recent_tree.column("unit", width=70, anchor="center")
        self.recent_tree.column("points", width=70, anchor="e")

        self.recent_tree.grid(row=1, column=0, sticky="nsew", pady=(10, 0))

        return frame

    def _view_challenges(self) -> ttk.Frame:
        frame = ttk.Frame(self.content, style="App.TFrame")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        card = ttk.Frame(frame, style="Card.TFrame", padding=14)
        card.grid(row=0, column=0, sticky="nsew")
        card.rowconfigure(2, weight=1)
        card.columnconfigure(0, weight=1)

        head = ttk.Frame(card, style="Card.TFrame")
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)

        ttk.Label(head, text="Izaicinājumi", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Button(head, text="＋ Izveidot", style="Primary.TButton", command=self.open_create_challenge).grid(
            row=0, column=1, sticky="e"
        )

        ttk.Label(card, text="Šeit vari pārskatīt visus izveidotos izaicinājumus.", style="CardText.TLabel").grid(
            row=1, column=0, sticky="w", pady=(6, 10)
        )

        cols = ("id", "name", "type", "days", "created")
        self.ch_tree = ttk.Treeview(card, columns=cols, show="headings", height=14)
        for c, t in [("id", "ID"), ("name", "Nosaukums"), ("type", "Veids"), ("days", "Dienas"), ("created", "Izveidots")]:
            self.ch_tree.heading(c, text=t)

        self.ch_tree.column("id", width=60, anchor="center")
        self.ch_tree.column("name", width=320)
        self.ch_tree.column("type", width=160)
        self.ch_tree.column("days", width=90, anchor="center")
        self.ch_tree.column("created", width=180)

        self.ch_tree.grid(row=2, column=0, sticky="nsew")

        return frame

    def _view_results(self) -> ttk.Frame:
        frame = ttk.Frame(self.content, style="App.TFrame")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

        card = ttk.Frame(frame, style="Card.TFrame", padding=14)
        card.grid(row=0, column=0, sticky="nsew")
        card.columnconfigure(0, weight=1)
        card.rowconfigure(2, weight=1)

        head = ttk.Frame(card, style="Card.TFrame")
        head.grid(row=0, column=0, sticky="ew")
        head.columnconfigure(0, weight=1)

        ttk.Label(head, text="Rezultāti", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Button(head, text="＋ Pievienot", style="Primary.TButton", command=self.open_add_result).grid(
            row=0, column=1, sticky="e"
        )

        ttk.Label(card, text="Pievieno un pārskati aktivitāšu vēsturi.", style="CardText.TLabel").grid(
            row=1, column=0, sticky="w", pady=(6, 10)
        )

        cols = ("time", "challenge", "value", "unit", "method", "status", "points")
        self.hist_tree = ttk.Treeview(card, columns=cols, show="headings", height=14)
        for c, t in [
            ("time", "Laiks"),
            ("challenge", "Izaicinājums"),
            ("value", "Vērtība"),
            ("unit", "Vienība"),
            ("method", "Metode"),
            ("status", "Statuss"),
            ("points", "Punkti"),
        ]:
            self.hist_tree.heading(c, text=t)

        self.hist_tree.column("time", width=170)
        self.hist_tree.column("challenge", width=320)
        self.hist_tree.column("value", width=90, anchor="e")
        self.hist_tree.column("unit", width=70, anchor="center")
        self.hist_tree.column("method", width=80, anchor="center")
        self.hist_tree.column("status", width=130, anchor="center")
        self.hist_tree.column("points", width=70, anchor="e")

        self.hist_tree.grid(row=2, column=0, sticky="nsew")

        return frame

    def _view_profile(self) -> ttk.Frame:
        frame = ttk.Frame(self.content, style="App.TFrame")
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(1, weight=1)

        top = ttk.Frame(frame, style="Card.TFrame", padding=14)
        top.grid(row=0, column=0, columnspan=2, sticky="ew")
        top.columnconfigure(1, weight=1)

        ttk.Label(top, text="Profils", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(top, text="Vārds:", background="white").grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.name_var = tk.StringVar(value=self.store.stats()["name"])
        self.name_entry = ttk.Entry(top, textvariable=self.name_var, width=30)
        self.name_entry.grid(row=1, column=1, sticky="w", pady=(10, 0), padx=(8, 0))
        ttk.Button(top, text="Saglabāt", style="Primary.TButton", command=self.save_profile).grid(
            row=1, column=2, sticky="e", padx=(12, 0), pady=(10, 0)
        )

        left = ttk.Frame(frame, style="Card.TFrame", padding=14)
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        left.columnconfigure(0, weight=1)

        ttk.Label(left, text="Statistika", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")

        self.profile_points = ttk.Label(left, text="Punkti: 0", font=("Segoe UI", 14, "bold"), background="white")
        self.profile_points.grid(row=1, column=0, sticky="w", pady=(10, 2))

        self.profile_badges = ttk.Label(left, text="Nozīmītes: —", background="white", wraplength=420)
        self.profile_badges.grid(row=2, column=0, sticky="w", pady=(0, 10))

        self.profile_totals = tk.Text(left, height=10, wrap="word")
        self.profile_totals.grid(row=3, column=0, sticky="nsew")
        self.profile_totals.configure(state="disabled")

        right = ttk.Frame(frame, style="Card.TFrame", padding=14)
        right.grid(row=1, column=1, sticky="nsew", padx=(10, 0))
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)

        ttk.Label(right, text="Nozīmītes", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        self.badges_list = tk.Listbox(right, height=12)
        self.badges_list.grid(row=1, column=0, sticky="nsew", pady=(10, 0))

        return frame

    # ---------------------
    # Navigācija
    # ---------------------

    def show_view(self, key: str):
        for k, v in self.views.items():
            v.grid_remove()

        self.views[key].grid()
        self.nav_var.set(key)

        titles = {
            "dashboard": ("Pārskats", "Ātrs kopsavilkums par progresu"),
            "challenges": ("Izaicinājumi", "Izveido un pārskati savus sporta izaicinājumus"),
            "results": ("Rezultāti", "Ievadi vai sinhronizē rezultātus un saņem punktus"),
            "profile": ("Profils", "Skaties statistiku, nozīmītes un vēsturi"),
        }
        t, s = titles.get(key, ("", ""))
        self.title_label.config(text=t)
        self.subtitle_label.config(text=s)

        self.set_status("Gatavs")
        self.refresh_all(silent=True)

    # ---------------------
    # Darbības
    # ---------------------

    def set_status(self, text: str):
        self.status.config(text=text)

    def refresh_all(self, silent: bool = False):
        # pārlādējam no diska (drošāk)
        self.store = DataStore(self.store.path)
        st = self.store.stats()

        # Dashboard cards
        if hasattr(self, "points_big"):
            self.points_big.config(text=str(st["points"]))
            self.acts_big.config(text=str(st["activity_count"]))
            self.badges_big.config(text=str(len(st["badges"])) if st["badges"] else "—")

        # Recent list
        if hasattr(self, "recent_tree"):
            for i in self.recent_tree.get_children():
                self.recent_tree.delete(i)

            recent = st["history"][-10:]
            for r in reversed(recent):
                ch = self.store.get_challenge(r["challenge_id"])
                ch_name = f'{ch["name"]} ({ch["type"]})' if ch else f'ID {r["challenge_id"]}'
                self.recent_tree.insert(
                    "",
                    "end",
                    values=(r["recorded_at"], ch_name, r["value"], r["unit"], r["points_awarded"])
                )

        # Challenges table
        if hasattr(self, "ch_tree"):
            for i in self.ch_tree.get_children():
                self.ch_tree.delete(i)
            for ch in self.store.list_challenges():
                self.ch_tree.insert(
                    "",
                    "end",
                    values=(ch["id"], ch["name"], ch["type"], ch["duration_days"], ch["created_at"])
                )

        # History table
        if hasattr(self, "hist_tree"):
            for i in self.hist_tree.get_children():
                self.hist_tree.delete(i)
            history = st["history"][-50:]
            for r in reversed(history):
                ch = self.store.get_challenge(r["challenge_id"])
                ch_name = f'{ch["name"]} ({ch["type"]})' if ch else f'ID {r["challenge_id"]}'
                status = "APSTIPRINĀTS" if r["approved"] else "NEAPSTIPRINĀTS"
                self.hist_tree.insert(
                    "",
                    "end",
                    values=(r["recorded_at"], ch_name, r["value"], r["unit"], r["method"], status, r["points_awarded"])
                )

        # Profile
        if hasattr(self, "profile_points"):
            self.name_var.set(st["name"])
            self.profile_points.config(text=f'Punkti: {st["points"]}')
            self.profile_badges.config(text=f'Nozīmītes: {", ".join(st["badges"]) if st["badges"] else "—"}')

            totals = st["totals"]
            lines = []
            lines.append(f"Aktivitātes: {st['activity_count']}")
            lines.append(f"Apstiprinātas: {st['approved_count']}")
            lines.append("")
            lines.append("Kopējie apjomi:")
            if totals:
                for unit, total in totals.items():
                    if unit == "steps":
                        lines.append(f" • {int(total)} {unit}")
                    else:
                        lines.append(f" • {total:.2f} {unit}")
            else:
                lines.append(" • —")

            self.profile_totals.configure(state="normal")
            self.profile_totals.delete("1.0", "end")
            self.profile_totals.insert("1.0", "\n".join(lines))
            self.profile_totals.configure(state="disabled")

            self.badges_list.delete(0, "end")
            if st["badges"]:
                for b in st["badges"]:
                    self.badges_list.insert("end", f"🏅 {b}")
            else:
                self.badges_list.insert("end", "— Nav nozīmīšu vēl —")

        if not silent:
            self.set_status("Dati atjaunoti")

    def open_create_challenge(self):
        CreateChallengeDialog(self, self._create_challenge_submit)

    def _create_challenge_submit(self, ch_type: str, name: str, days: int):
        try:
            ch = self.store.add_challenge(ch_type, name, days)
            self.refresh_all()
            self.set_status(f"Izaicinājums izveidots (ID {ch.id})")
            messagebox.showinfo("Gatavs", f"Izaicinājums izveidots!\n\nID: {ch.id}\nNosaukums: {ch.name}\nVeids: {ch.type}")
        except Exception as e:
            messagebox.showerror("Kļūda", f"Neizdevās izveidot izaicinājumu:\n{e}")

    def open_add_result(self):
        challenges = self.store.list_challenges()
        if not challenges:
            messagebox.showwarning("Nav izaicinājumu", "Vispirms izveido izaicinājumu (Izaicinājumi → Izveidot).")
            return
        AddResultDialog(self, challenges, self._add_result_submit)

    def _add_result_submit(self, ch_id: int, method: str, value: float, approved: bool):
        try:
            r, new_badges = self.store.add_result(ch_id, method, value, approved)
            self.refresh_all()
            unit = r.unit
            msg = "Rezultāts saglabāts.\n"
            msg += f"Vērtība: {r.value} {unit}\n"
            msg += f"Apstiprināts: {'Jā' if r.approved else 'Nē'}\n"
            if r.approved:
                msg += f"Punkti: +{r.points_awarded}\n"
                msg += f"Kopā punkti: {self.store.stats()['points']}\n"
            if new_badges:
                msg += "\nJaunas nozīmītes:\n- " + "\n- ".join(new_badges)

            self.set_status("Rezultāts pievienots")
            messagebox.showinfo("Gatavs", msg)
        except Exception as e:
            messagebox.showerror("Kļūda", f"Neizdevās saglabāt rezultātu:\n{e}")

    def save_profile(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showerror("Kļūda", "Vārds nedrīkst būt tukšs.")
            return
        self.store.set_user_name(name)
        self.refresh_all()
        self.set_status("Profils saglabāts")

    def reset_data(self):
        if not messagebox.askyesno("Apstiprini", "Tiešām notīrīt visus datus?"):
            return
        self.store.reset()
        self.store.save()
        self.refresh_all()
        self.set_status("Dati notīrīti")


def main():
    # (neobligāti) mazliet labāks DPI uz Windows
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    app = SportApp()
    app.mainloop()


if __name__ == "__main__":
    main()
