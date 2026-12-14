"""Interfaz de texto (curses) estilo wavemon, pensada para 80x24 y SSH."""

import curses

from .export import default_paths, save_json, save_txt

ASCII_LEVELS = " .:-=+*#%@"


def signal_color(signal_dbm):
    if signal_dbm is None:
        return curses.color_pair(0)
    if signal_dbm >= -60:
        return curses.color_pair(3)
    if signal_dbm >= -70:
        return curses.color_pair(2)
    return curses.color_pair(1)


def quality_from_signal(signal_dbm):
    if signal_dbm is None:
        return None
    clamped = max(-100, min(-40, signal_dbm))
    return int(round((clamped + 100) * 100 / 60))


def histogram(history, width):
    if not history:
        return "(sin datos)"
    recent = history[-max(1, width):]
    if all(value is None for value in recent):
        return "(sin datos)"
    chars = []
    levels = len(ASCII_LEVELS)
    for value in recent:
        if value is None:
            chars.append(" ")
        else:
            level = max(0, min(levels - 1, int((value + 100) * levels / 60)))
            chars.append(ASCII_LEVELS[level])
    return "".join(chars)


def fmt(value, suffix=""):
    return "-" if value is None else f"{value}{suffix}"


class Tui:
    def __init__(self, snapshot, interval=2.0):
        self.snapshot = snapshot
        self.interval = max(0.2, interval)
        self.history = [snapshot.link.signal_dbm]
        self.message = "h ayuda · r refrescar · s guardar · i interfaz · q salir"
        self.scroll = 0
        self.live = snapshot.meta.get("mode") != "demo"

    def refresh_data(self):
        if not self.live:
            from .demo import demo_snapshot

            demo = demo_snapshot()
            demo.selected_interface = self.snapshot.selected_interface
            self.snapshot = demo
        else:
            from . import scanner

            try:
                self.snapshot = scanner.snapshot(
                    interface=self.snapshot.selected_interface,
                    interfaces=self.snapshot.interfaces,
                )
            except Exception as error:
                self.message = f"Error al refrescar: {error}"
        self.history.append(self.snapshot.link.signal_dbm)
        del self.history[:-500]

    def save_data(self):
        json_path, txt_path = default_paths()
        save_json(self.snapshot, json_path)
        save_txt(self.snapshot, txt_path)
        self.message = f"Guardado: {json_path} y {txt_path}"

    def switch_interface(self):
        if not self.snapshot.interfaces:
            self.message = "No hay interfaces inalámbricas detectadas"
            return
        current = self.snapshot.selected_interface
        index = self.snapshot.interfaces.index(current) if current in self.snapshot.interfaces else -1
        self.snapshot.selected_interface = self.snapshot.interfaces[(index + 1) % len(self.snapshot.interfaces)]
        self.scroll = 0
        self.message = f"Interfaz seleccionada: {self.snapshot.selected_interface}"

    def panel(self, screen, y, title, lines, color=None):
        max_y, max_x = screen.getmaxyx()
        if max_y - y - 1 < 3:
            return y
        height = min(len(lines) + 2, max_y - y - 1)
        content_width = max((len(line) for line in lines), default=0) + 4
        width = min(max(content_width, len(title) + 4), max_x - 1)
        window = curses.newwin(height, width, y, 0)
        window.border()
        attr = color if color is not None else curses.A_BOLD
        window.addstr(0, 2, f" {title} ", attr)
        for index, line in enumerate(lines[: height - 2]):
            window.addstr(index + 1, 2, line[: width - 3])
        window.noutrefresh()
        return y + height

    def signal_proc(self):
        proc = self.snapshot.proc_wireless
        return proc.signal_level_dbm if proc else None

    def noise_proc(self):
        proc = self.snapshot.proc_wireless
        if proc and proc.noise_level_dbm is not None and proc.noise_level_dbm > -200:
            return proc.noise_level_dbm
        return None

    def retry_proc(self):
        proc = self.snapshot.proc_wireless
        return proc.discarded_retry if proc else None

    def connection_lines(self):
        link = self.snapshot.link
        iface = self.snapshot.interface
        quality = quality_from_signal(link.signal_dbm)
        if link.connected:
            estado = f"conectado a {link.ssid or '(SSID oculto)'}"
        else:
            estado = "sin conexión"
        tx_power = link.tx_power_dbm if link.tx_power_dbm is not None else (iface.tx_power_dbm if iface else None)
        return [
            f"Estado     : {estado}",
            f"BSSID      : {link.bssid or '-'}",
            f"Señal      : {fmt(link.signal_dbm, ' dBm')}"
            + (f"  (calidad {quality}/100)" if quality is not None else ""),
            f"Bitrate    : {fmt(link.bitrate_mbit_s, ' MBit/s')}   Potencia TX: {fmt(tx_power, ' dBm')}",
            f"IP         : {fmt(link.ip_address)}",
            f"/proc      : señal {fmt(self.signal_proc(), ' dBm')} · ruido "
            f"{fmt(self.noise_proc(), ' dBm')} · reintentos {fmt(self.retry_proc())}",
        ]

    def draw(self, screen):
        screen.erase()
        max_y, max_x = screen.getmaxyx()
        if max_y < 12 or max_x < 40:
            screen.addstr(0, 0, "Terminal demasiado pequeña (mínimo 40x12)"[: max_x - 1])
            screen.noutrefresh()
            curses.doupdate()
            return
        screen.addstr(max_y - 1, 0, self.message[: max_x - 1], curses.A_REVERSE)
        screen.noutrefresh()

        snapshot = self.snapshot
        y = self.panel(screen, 0, "ANALIZADOR", [
            f"Interfaz: {snapshot.selected_interface or 'ninguna'}   Modo: {snapshot.meta.get('mode', '-')}",
            f"Host: {snapshot.meta.get('hostname', '-')}   Kernel: {snapshot.meta.get('kernel', '-')}",
        ])

        y = self.panel(
            screen,
            y,
            "CONEXIÓN",
            self.connection_lines(),
            color=signal_color(snapshot.link.signal_dbm),
        )

        y = self.panel(screen, y, "NIVEL DE SEÑAL", [
            f"Ahora: {fmt(snapshot.link.signal_dbm, ' dBm')}   "
            f"[{histogram(self.history, max(10, max_x - 26))}]",
        ])

        self.draw_networks(screen, y, max_y, max_x)
        curses.doupdate()

    def draw_networks(self, screen, y, max_y, max_x):
        access_points = self.snapshot.access_points
        total = len(access_points)
        visible = max(1, max_y - y - 4)
        start = max(0, min(self.scroll, total - visible))
        self.scroll = start
        shown = access_points[start:start + visible]

        if total:
            title = f"REDES ({start + 1}-{start + len(shown)} de {total})  cursores para moverse"
            lines = []
            for ap in shown:
                ssid = (ap.ssid or "(oculta)")[:18]
                lines.append(
                    f"{fmt(ap.signal_dbm):>7} dBm  ch{ap.channel if ap.channel is not None else '?':<3} "
                    f"{(ap.band or '-'): <7} {(ap.security or '-'): <10} {ssid:<18} {ap.bssid}"
                )
        else:
            title = "REDES (0)"
            lines = ["Sin redes detectadas. Ejecuta con sudo para poder escanear."]
        self.panel(screen, y, title, lines)

    def show_help(self, screen):
        max_y, max_x = screen.getmaxyx()
        keys = [
            "r            refrescar los datos",
            "s            guardar informe TXT + JSON para IA",
            "i            cambiar de interfaz inalámbrica",
            "cursores     desplazarse por la lista de redes",
            "+ / -        más o menos velocidad de refresco",
            "h            abrir o cerrar esta ayuda",
            "q            salir",
        ]
        height = min(len(keys) + 4, max_y - 1)
        width = min(52, max_x - 1)
        window = curses.newwin(height, width, max(0, (max_y - height) // 2), max(0, (max_x - width) // 2))
        window.border()
        window.addstr(1, 2, "AYUDA", curses.A_BOLD)
        for index, line in enumerate(keys[: height - 3]):
            window.addstr(index + 2, 2, line[: width - 3])
        window.refresh()
        screen.nodelay(False)
        screen.getch()
        screen.nodelay(True)
        self.message = "h ayuda · r refrescar · s guardar · i interfaz · q salir"

    def loop(self, screen):
        curses.curs_set(0)
        screen.keypad(True)
        screen.nodelay(True)
        delay_ms = int(self.interval * 1000)
        while True:
            self.draw(screen)
            waited = 0
            action = "refresh"
            while waited < delay_ms:
                key = screen.getch()
                if key in (ord("q"), ord("Q"), 27):
                    return
                if key in (ord("r"), ord("R")):
                    action = "refresh"
                    break
                if key in (ord("s"), ord("S")):
                    action = "save"
                    break
                if key in (ord("i"), ord("I")):
                    action = "interface"
                    break
                if key in (ord("h"), ord("H"), ord("?")):
                    action = "help"
                    break
                if key in (curses.KEY_UP, ord("k")):
                    self.scroll = max(0, self.scroll - 1)
                    action = "redraw"
                    break
                if key in (curses.KEY_DOWN, ord("j")):
                    self.scroll += 1
                    action = "redraw"
                    break
                if key == curses.KEY_PPAGE:
                    self.scroll = max(0, self.scroll - 10)
                    action = "redraw"
                    break
                if key == curses.KEY_NPAGE:
                    self.scroll += 10
                    action = "redraw"
                    break
                if key == curses.KEY_RESIZE:
                    action = "redraw"
                    break
                if key in (ord("+"), ord("=")):
                    self.interval = max(0.5, self.interval - 0.5)
                    delay_ms = int(self.interval * 1000)
                    self.message = f"Intervalo de refresco: {self.interval} s"
                if key in (ord("-"), ord("_")):
                    self.interval = min(10.0, self.interval + 0.5)
                    delay_ms = int(self.interval * 1000)
                    self.message = f"Intervalo de refresco: {self.interval} s"
                curses.napms(50)
                waited += 50
            if action == "save":
                self.save_data()
            elif action == "interface":
                self.switch_interface()
            elif action == "help":
                self.show_help(screen)
            elif action == "refresh" or waited >= delay_ms:
                self.refresh_data()


def init_colors():
    try:
        curses.use_default_colors()
    except curses.error:
        pass
    for index, (fg, bg) in enumerate(
        [(curses.COLOR_RED, -1), (curses.COLOR_YELLOW, -1), (curses.COLOR_GREEN, -1)], start=1
    ):
        try:
            curses.init_pair(index, fg, bg)
        except curses.error:
            pass


def run_tui(snapshot, interval=2.0):
    def _run(screen):
        init_colors()
        Tui(snapshot, interval).loop(screen)

    try:
        curses.wrapper(_run)
    except curses.error as error:
        raise SystemExit(
            f"No se pudo iniciar la interfaz de texto ({error}). "
            "Usa --txt, --json o --save para el modo sin interfaz."
        )
