"""Interfaz de texto (curses) estilo wavemon."""

import curses

from .demo import demo_snapshot
from .export import default_paths, save_json, save_txt

SIGNAL_BARS = [
    (-100, curses.COLOR_RED),
    (-70, curses.COLOR_YELLOW),
    (-60, curses.COLOR_GREEN),
]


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


class Tui:
    def __init__(self, snapshot, interval=2.0):
        self.snapshot = snapshot
        self.interval = max(0.2, interval)
        self.history = [snapshot.link.signal_dbm]
        self.message = "q salir · r refrescar · s guardar TXT+JSON · i cambiar interfaz · +/- velocidad"
        self.live = snapshot.meta.get("mode") != "demo"

    def refresh_data(self, screen):
        if not self.live:
            self.snapshot = demo_snapshot()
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
        del self.history[:-200]

    def save_data(self, screen):
        json_path, txt_path = default_paths()
        save_json(self.snapshot, json_path)
        save_txt(self.snapshot, txt_path)
        self.message = f"Guardado: {json_path} y {txt_path}"

    def panel(self, screen, y, title, lines, color=None):
        max_y, max_x = screen.getmaxyx()
        height = min(len(lines) + 2, max_y - y - 1)
        if height <= 2:
            return y
        width = min(max(max(len(line) for line in lines) + 4, len(title) + 4), max_x - 1)
        window = curses.newwin(height, width, y, 0)
        window.border()
        attr = color if color is not None else curses.A_BOLD
        window.addstr(0, 2, f" {title} ", attr)
        for index, line in enumerate(lines[: height - 2]):
            window.addstr(index + 1, 2, line[: width - 3])
        window.noutrefresh()
        return y + height

    def draw(self, screen):
        screen.erase()
        max_y, max_x = screen.getmaxyx()
        screen.addstr(max_y - 1, 0, self.message[: max_x - 1], curses.A_REVERSE)
        screen.noutrefresh()
        y = 0

        link = self.snapshot.link
        iface = self.snapshot.interface
        mode = self.snapshot.meta.get("mode", "")
        y = self.panel(screen, y, "ANALIZADOR", [
            f"Interfaz   : {self.snapshot.selected_interface} (de {', '.join(self.snapshot.interfaces) or 'ninguna'})",
            f"Modo       : {mode}",
            f"Host       : {self.snapshot.meta.get('hostname', '-')} · kernel {self.snapshot.meta.get('kernel', '-')}",
        ])

        signal = link.signal_dbm
        quality = quality_from_signal(signal)
        signal_line = f"{signal} dBm" if signal is not None else "-"
        info_lines = [
            f"Estado     : {'conectado' if link.connected else 'sin conexión'}",
            f"SSID       : {link.ssid or '-'}",
            f"BSSID      : {link.bssid or '-'}",
            f"Señal      : {signal_line}" + (f"  ({quality}/100)" if quality is not None else ""),
            f"Bitrate TX : {link.bitrate_mbit_s if link.bitrate_mbit_s is not None else '-'} MBit/s",
            f"Frecuencia : {link.frequency or (f'{iface.frequency_mhz} MHz' if iface and iface.frequency_mhz else '-')}",
            f"Canal      : {iface.channel if iface and iface.channel is not None else '-'}",
            f"Potencia TX: {link.tx_power_dbm if link.tx_power_dbm is not None else (iface.tx_power_dbm if iface else None) or '-'} dBm",
        ]
        y = self.panel(screen, y, "CONEXIÓN", info_lines, color=signal_color(signal))

        y = self.panel(screen, y, "NIVEL DE SEÑAL (histórico)", [
            f"Actual: {signal_line}   Muestras: {len(self.history)}",
            histogram(self.history, max_x - 8),
        ])

        ap_lines = []
        if not self.snapshot.access_points:
            ap_lines.append("No se detectaron redes (prueba a ejecutar con sudo para escanear).")
        for ap in self.snapshot.access_points[: max(0, max_y - y - 6)]:
            ssid = (ap.ssid or "(oculta)")[:20]
            ap_lines.append(
                f"{ap.signal_dbm if ap.signal_dbm is not None else '-':>6} dBm  "
                f"ch{ap.channel if ap.channel is not None else '?':<3} "
                f"{(ap.band or '-'): <7} {(ap.security or '-'): <10} {ssid:<20} {ap.bssid}"
            )
        y = self.panel(screen, y, f"REDES DETECTADAS ({len(self.snapshot.access_points)})", ap_lines)

        curses.doupdate()

    def loop(self, screen):
        curses.curs_set(0)
        screen.keypad(True)
        screen.nodelay(True)
        delay_ms = int(self.interval * 1000)
        while True:
            self.draw(screen)
            waited = 0
            action = None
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
                self.save_data(screen)
            elif action == "interface":
                self.switch_interface()
            elif action == "refresh" or waited >= delay_ms:
                self.refresh_data(screen)


    def switch_interface(self):
        if not self.snapshot.interfaces:
            return
        current = self.snapshot.selected_interface
        index = self.snapshot.interfaces.index(current) if current in self.snapshot.interfaces else -1
        self.snapshot.selected_interface = self.snapshot.interfaces[(index + 1) % len(self.snapshot.interfaces)]
        self.message = f"Interfaz seleccionada: {self.snapshot.selected_interface}"


def histogram(history, width):
    blocks = "▁▂▃▄▅▆▇█"
    recent = [value for value in history[-(width):] if value is not None]
    if not recent:
        return "(sin datos)"
    chars = []
    for value in recent:
        level = max(0, min(7, int((value + 100) * 8 / 60)))
        chars.append(blocks[level])
    return "".join(chars)


def run_tui(snapshot, interval=2.0):
    def _run(screen):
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
        Tui(snapshot, interval).loop(screen)

    try:
        curses.wrapper(_run)
    except curses.error as error:
        raise SystemExit(
            f"No se pudo iniciar la interfaz de texto ({error}). "
            "Usa --txt, --json o --save para el modo sin interfaz."
        )
