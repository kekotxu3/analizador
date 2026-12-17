"""Interfaz de texto (curses) estilo wavemon con pestañas, gráfico y grabación."""

import curses
import glob
import math
import os
import threading
import time

from . import cloud
from . import webdav
from . import __version__
from .export import default_paths, save_json, save_txt
from .recorder import RecordingConfig, Recorder

ASCII_LEVELS = " .:-=+*#%@"
GRAPH_TOP_DBM = -30
GRAPH_BOTTOM_DBM = -100
TABS = ("CONEXIÓN", "SEÑAL", "REDES", "EXPORTAR")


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


def auto_range(history, default_top=GRAPH_TOP_DBM, default_bottom=GRAPH_BOTTOM_DBM):
    """Escala automática del eje Y según los datos reales, como wavemon.

    Sin escala fija, una señal muy fuerte (>-30 dBm) saturaría todas las barras
    y el gráfico sería un bloque macizo; con señales muy débiles pasaría al
    revés. Devuelve límites redondeados a múltiplos de 5 dBm con margen.
    """
    known = [value for value in history if value is not None]
    if not known:
        return default_top, default_bottom
    high, low = max(known), min(known)
    pad = max(5, (high - low) // 4)
    top = int(math.ceil((high + pad) / 5) * 5)
    bottom = int(math.floor((low - pad) / 5) * 5)
    if top - bottom < 10:
        mid = (top + bottom) // 2
        top, bottom = mid + 5, mid - 5
    return top, bottom


def graph_lines(history, width, height, top=GRAPH_TOP_DBM, bottom=GRAPH_BOTTOM_DBM):
    """Gráfico del nivel de señal imitando la pantalla de wavemon.

    Igual que hace wavemon (lhist_scr.c):
    - una curva de trazos: cada muestra es un '─' a la altura de su nivel,
      desplazándose de derecha a izquierda con el tiempo;
    - una rejilla de '-' cada 5 filas por todo el ancho;
    - etiquetas dBm dentro del área, terminando 5 columnas antes del borde
      derecho, en las filas de la rejilla y en la superior.

    Devuelve `height` líneas de texto de ancho `width`.
    """
    width = max(1, width)
    height = max(2, height)
    span = top - bottom
    lienzo = [[" "] * width for _ in range(height)]

    # Rejilla horizontal cada 5 filas (contando desde abajo, como wavemon).
    filas_rejilla = {r for r in range(height) if (height - 1 - r) % 5 == 0}
    for r in filas_rejilla:
        lienzo[r] = ["-"] * width

    # Etiquetas dBm en las filas de la rejilla y en la superior; en wavemon
    # terminan a LEVEL_TAG_POS (5) columnas del borde derecho.
    for r in sorted(filas_rejilla | {0}):
        valor = bottom + (height - 1 - r) * span / (height - 1)
        etiqueta = f"{round(valor)}"
        col = width - 5 - len(etiqueta)
        if col >= 0:
            for desplazamiento, caracter in enumerate(etiqueta):
                lienzo[r][col + desplazamiento] = caracter

    # Curva: un trazo por muestra, una columna por muestra, la más reciente
    # a la derecha (los valores entran desde la derecha, como en wavemon).
    samples = history[-width:]
    samples = [None] * (width - len(samples)) + samples
    for col, value in enumerate(samples):
        if value is None:
            continue
        fraction = (min(top, max(bottom, value)) - bottom) / span
        r = height - 1 - int(round(fraction * (height - 1)))
        lienzo[r][col] = "─"
    return ["".join(fila) for fila in lienzo]


ESPANA_MIN = 10   # dBm: zoom maximo
ESPANA_MAX = 120  # dBm: zoom minimo


def rango_escala(history, span):
    """Rango (top, bottom) del gráfico con una escala manual de `span` dBm.

    Centrada en los datos visibles y redondeada a múltiplos de 5, como la
    automática; es solo visual (no afecta a lo grabado). span se recorta al
    rango permitido.
    """
    span = max(ESPANA_MIN, min(ESPANA_MAX, int(span)))
    known = [value for value in history if value is not None]
    centro = (max(known) + min(known)) / 2 if known else GRAPH_BOTTOM_DBM + 35
    top = int(round((centro + span / 2) / 5) * 5)
    return top, top - span


def fmt(value, suffix=""):
    return "-" if value is None else f"{value}{suffix}"


class Tui:
    def __init__(self, snapshot, interval=1.0):
        self.snapshot = snapshot
        self.interval = max(0.2, interval)
        self.scan_interval = 10.0
        self.tab = 0
        self.history = [snapshot.link.signal_dbm]
        self.message = ""
        self.escala = None  # None = automática; entero = span manual en dBm
        self.scroll = 0
        self.live = snapshot.meta.get("mode") != "demo"
        self.recorder = Recorder(RecordingConfig())
        self.aps = list(snapshot.access_points)
        self.last_scan = None
        self._lock = threading.Lock()
        self._scan_stop = threading.Event()
        self._scan_thread = None
        self._auto_subidos = set()  # rutas ya subidas automáticamente a la nube
        self._upload_thread = None
        if self.live:
            self._start_scan_thread()

    # ---------- datos ----------

    def _start_scan_thread(self):
        self._scan_stop.set()
        if self._scan_thread is not None:
            self._scan_thread.join(timeout=15)
        self._scan_stop = threading.Event()
        interface = self.snapshot.selected_interface
        if interface is None:
            self._scan_thread = None
            return
        stop = self._scan_stop
        lock = self._lock

        def worker():
            while not stop.is_set():
                started = time.monotonic()
                try:
                    from . import scanner

                    aps = scanner.get_access_points(interface)
                    with lock:
                        self.aps = aps
                        self.last_scan = started
                except Exception:
                    pass
                stop.wait(self.scan_interval)

        self.aps = self.snapshot.access_points
        self.last_scan = time.monotonic()
        self._scan_thread = threading.Thread(target=worker, daemon=True)
        self._scan_thread.start()

    def refresh_data(self):
        """Refresco rápido (1 vez por intervalo): enlace y /proc; escaneo aparte."""
        if not self.live:
            from .demo import demo_snapshot

            demo = demo_snapshot()
            demo.selected_interface = self.snapshot.selected_interface
            with self._lock:
                demo.access_points = self.aps
            self.snapshot = demo
        else:
            from . import scanner

            try:
                interface = self.snapshot.selected_interface
                link = scanner.get_link(interface) if interface else None
                proc = scanner.get_proc_wireless(interface) if interface else None
                if link is not None:
                    self.snapshot.link = link
                if proc is not None:
                    self.snapshot.proc_wireless = proc
                with self._lock:
                    self.snapshot.access_points = self.aps
            except Exception as error:
                self.message = f"Error al refrescar: {error}"
        self.history.append(self.snapshot.link.signal_dbm)
        del self.history[:-2000]
        if self.recorder.active:
            stopped = self.recorder.record(self.snapshot)
            if stopped:
                paths = self.recorder.paths
                if paths:
                    self.message = f"Grabación terminada: {paths.get('resumen', paths)}"
                    self.auto_upload_recording(paths)

    def save_data(self):
        json_path, txt_path = default_paths()
        save_json(self.snapshot, json_path)
        save_txt(self.snapshot, txt_path)
        self.message = f"Guardado: {json_path} y {txt_path}"

    def _recordable_files(self, paths=None):
        paths = paths if paths is not None else self.recorder.paths
        files = [paths[key] for key in ("ia", "humano", "resumen") if paths.get(key)]
        return [path for path in files if os.path.exists(path)]

    def _recent_files(self):
        candidates = (
            glob.glob("analisis_*")  # formato nuevo: analisis_(16-12-2026_18-45-30)
            + glob.glob("analizador_*")  # compatibilidad con ficheros antiguos
        )
        return sorted(set(candidates), key=os.path.getmtime, reverse=True)

    def upload_to_cloud(self, files=None):
        if not cloud.load_config():
            self.message = "Nube sin configurar: pulsa n y entra en tu cuenta de Koofr"
            return
        files = files if files is not None else self._recordable_files() or self._recent_files()
        if not files:
            self.message = "No hay ficheros de análisis que subir"
            return
        try:
            uploaded, errors = cloud.upload_files(files)
        except Exception as error:
            self.message = f"Error al subir a la nube: {error}"
            return
        if uploaded and not errors:
            self.message = f"Subido a la nube ({len(uploaded)} fichero/s)"
        elif uploaded:
            self.message = f"Subido {len(uploaded)}; fallos: {'; '.join(errors)}"
        else:
            self.message = f"No se pudo subir: {'; '.join(errors)}"

    def auto_upload_recording(self, paths):
        """Sube la grabación una sola vez y en segundo plano (sin bloquear la UI)."""
        files = self._recordable_files(paths) if paths else []
        if not files or not cloud.load_config():
            return
        nuevos = [path for path in files if os.path.abspath(path) not in self._auto_subidos]
        if not nuevos:
            return
        self.message = f"Grabación terminada · subiendo {len(nuevos)} fichero/s a la nube..."

        def worker():
            try:
                uploaded, errors = cloud.upload_files(nuevos)
            except Exception as error:
                self.message = f"Error al subir a la nube: {error}"
                return
            if errors:
                self.message = f"Subidos {len(uploaded)}; fallos: {'; '.join(errors)}"
            else:
                for path in nuevos:
                    self._auto_subidos.add(os.path.abspath(path))
                self.message = f"Grabación subida a la nube ({len(uploaded)} fichero/s)"

        self._upload_thread = threading.Thread(target=worker, daemon=True)
        self._upload_thread.start()

    def _ask_fields(self, screen, title, hint, labels):
        """Formulario modal con get_wch (soporta ñ/acentos); devuelve lista o None."""
        max_y, max_x = screen.getmaxyx()
        height = 6 + len(labels) + len(hint.split("\n"))
        width = min(62, max_x - 2)
        window = curses.newwin(height, width, max(0, (max_y - height) // 2), max(0, (max_x - width) // 2))
        window.keypad(True)
        fields = [""] * len(labels)
        focus = 0
        screen.nodelay(False)
        try:
            while True:
                window.erase()
                window.border()
                window.addstr(0, 2, f" {title} ", curses.A_BOLD)
                row = 2
                for line in hint.split("\n"):
                    window.addstr(row, 2, line[: width - 4])
                    row += 1
                row += 1
                for index, label in enumerate(labels):
                    shown = "*" * len(fields[index]) if index == len(labels) - 1 else fields[index]
                    attr = curses.A_REVERSE if index == focus else curses.A_NORMAL
                    window.addstr(row + index, 2, label, curses.A_BOLD)
                    window.addstr(row + index, 2 + len(label), shown + "_", attr)
                window.addstr(height - 2, 2, "Intro: aceptar · Tab: cambiar campo · Esc: cancelar")
                window.refresh()
                # get_wch devuelve el carácter Unicode completo (str); con getch()
                # una contraseña con ñ/acentos llegaba partida en bytes (mojibake).
                ch = window.get_wch()
                if isinstance(ch, str):
                    if ch == "\x1b":
                        return None
                    if ch in ("\n", "\r"):
                        if focus < len(fields) - 1:
                            focus += 1
                            continue
                        return fields
                    if ch == "\t":
                        focus = (focus + 1) % len(fields)
                        continue
                    if ch in ("\x7f", "\b"):
                        fields[focus] = fields[focus][:-1]
                        continue
                    if ch >= " " and len(fields[focus]) < 60:
                        fields[focus] += ch
                else:
                    if ch in (curses.KEY_DOWN, curses.KEY_UP, 9):
                        focus = (focus + 1) % len(fields)
                    elif ch in (10, 13, curses.KEY_ENTER):
                        if focus < len(fields) - 1:
                            focus += 1
                        else:
                            return fields
                    elif ch in (curses.KEY_BACKSPACE, 8, 127, 263):
                        fields[focus] = fields[focus][:-1]
                    elif ch == 27:
                        return None
        finally:
            screen.nodelay(True)

    def cloud_login_form(self, screen):
        self.message = "Configuración de la nube cancelada"
        fields = self._ask_fields(
            screen, "NUBE · KOOFR (10 GB gratis)",
            "Cuenta gratuita en koofr.com. La contraseña es una\n"
            "contraseña de aplicación: koofr.com > Preferencias > Contraseñas.",
            ["Email             : ", "Contraseña app    : "],
        )
        if fields is None:
            return
        email = fields[0].strip()
        password = fields[1]
        if not email or not password:
            self.message = "Faltan el email o la contraseña"
            return
        url = webdav.koofr_url()
        client = webdav.Webdav(url=url, user=email, password=password)
        try:
            client.check()
        except webdav.WebdavError as error:
            if error.status in (401, 403):
                self.message = f"Login rechazado ({error}): ¿contraseña de aplicación correcta?"
            else:
                self.message = f"No se pudo entrar en la nube: {error}"
            return
        except OSError as error:
            self.message = f"Sin conexión con la nube: {error}"
            return
        cloud.save_config({"tipo": "webdav", "user": email, "password": password, "url": url})
        self.message = f"Nube configurada: {email}"
        self.message = f"Nube configurada: {email}"

    def switch_interface(self):
        if not self.snapshot.interfaces:
            self.message = "No hay interfaces inalámbricas detectadas"
            return
        current = self.snapshot.selected_interface
        index = self.snapshot.interfaces.index(current) if current in self.snapshot.interfaces else -1
        self.snapshot.selected_interface = self.snapshot.interfaces[(index + 1) % len(self.snapshot.interfaces)]
        self.scroll = 0
        self.message = f"Interfaz seleccionada: {self.snapshot.selected_interface}"
        if self.live:
            self._start_scan_thread()

    def cleanup(self):
        if self.recorder.active:
            paths = self.recorder.stop()
            if paths:
                self.message = f"Grabación guardada: {paths.get('resumen', paths)}"
                self.auto_upload_recording(paths)
        self._scan_stop.set()
        if self._upload_thread is not None:
            self._upload_thread.join(timeout=2)  # deja terminar una subida rápida

    # ---------- dibujo ----------

    def panel(self, screen, y, title, lines, color=None, line_colors=None):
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
            extra = None
            if line_colors is not None and index < len(line_colors):
                extra = line_colors[index]
            if extra is None:
                window.addstr(index + 1, 2, line[: width - 3])
            else:
                window.addstr(index + 1, 2, line[: width - 3], extra)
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

    def header_lines(self):
        snapshot = self.snapshot
        iface = snapshot.interface
        canal = fmt(iface.channel if iface else None)
        freq = fmt(iface.frequency_mhz if iface else None, " MHz")
        return [
            f"Interfaz: {snapshot.selected_interface or 'ninguna'} ({', '.join(snapshot.interfaces) or 'ninguna'})"
            f"   Modo: {snapshot.meta.get('mode', '-')}",
            f"Canal: {canal}   Frecuencia: {freq}   Host: {snapshot.meta.get('hostname', '-')}",
        ]

    def connection_lines(self):
        link = self.snapshot.link
        iface = self.snapshot.interface
        quality = quality_from_signal(link.signal_dbm)
        estado = f"conectado a {link.ssid or '(SSID oculto)'}" if link.connected else "sin conexión"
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
        # Sincronizar stdscr (vacío) antes de dibujar los paneles: si no,
        # el wrefresh implícito que hace getch() sobre stdscr borra los paneles.
        screen.noutrefresh()
        max_y, max_x = screen.getmaxyx()
        if max_y < 12 or max_x < 40:
            screen.addstr(0, 0, "Terminal demasiado pequeña (mínimo 40x12)"[: max_x - 1])
            screen.noutrefresh()
            curses.doupdate()
            return
        tab_title = f"ANALIZADOR v{__version__} · pantalla {self.tab + 1}/4 {TABS[self.tab]}"
        footer_window = curses.newwin(1, max_x, max_y - 1, 0)
        footer_window.bkgd(" ", curses.A_REVERSE)
        footer_window.addstr(0, 0, self.footer()[: max_x - 1])
        y = self.panel(screen, 0, tab_title, self.header_lines())

        if self.tab == 0:
            y = self.panel(screen, y, "CONEXIÓN", self.connection_lines(),
                           color=signal_color(self.snapshot.link.signal_dbm))
            y = self.panel(screen, y, "NIVEL DE SEÑAL", [
                f"Ahora: {fmt(self.snapshot.link.signal_dbm, ' dBm')}   "
                f"[{histogram(self.history, max(10, max_x - 26))}]",
            ])
        elif self.tab == 1:
            y = self.draw_graph(screen, y, max_y, max_x)
        elif self.tab == 2:
            self.draw_networks(screen, y, max_y, max_x)
        else:
            y = self.draw_export(screen, y, max_y, max_x)
            self.draw_cloud(screen, y, max_y, max_x)

        footer_window.noutrefresh()
        curses.doupdate()

    def footer(self):
        base = f"1-4/Tab pantalla · r refrescar · s guardar · h ayuda · q salir"
        if self.tab == 1:
            base = "flechas escala · a automática · 1-4/Tab pantalla · h ayuda · q salir"
        elif self.tab == 2:
            base = "cursores scroll redes · 1-4/Tab pantalla · h ayuda · q salir"
        elif self.tab == 3:
            base = "d destino · c cadencia · u duración · b grabar · n nube · m subir · q salir"
        if self.recorder.active:
            base = f"● GRABANDO ({self.recorder.config.destino}) · " + base
        if self.message:
            return f"{self.message}  |  {base}"
        return base

    def _span_auto(self):
        top, bottom = auto_range(self.history)
        return top - bottom

    def draw_graph(self, screen, y, max_y, max_x):
        link = self.snapshot.link
        current = link.signal_dbm
        known = [value for value in self.history if value is not None]
        escala_txt = "automática" if self.escala is None else f"{self.escala} dBm (flechas la cambian)"
        stats = f"escala {escala_txt}"
        if known:
            stats = (f"ahora {fmt(current, ' dBm')} · media {sum(known)/len(known):.1f} dBm · "
                     f"mín {min(known)} · máx {max(known)} · muestras {len(known)} · escala {escala_txt}")
        height = max(6, min(14, max_y - y - 6))
        width = max(20, max_x - 6)
        if self.escala is None:
            top, bottom = auto_range(self.history)
        else:
            top, bottom = rango_escala(self.history, self.escala)
        lines = graph_lines(self.history, width, height, top=top, bottom=bottom)
        color = signal_color(current)
        # rejilla y etiquetas en azul suave (pair 4), curva del color de señal
        line_colors = [
            curses.color_pair(4) if ((height - 1 - row) % 5 == 0 or row == 0) else color
            for row in range(height)
        ]
        lines.append(stats)
        line_colors.append(None)
        return self.panel(screen, y, "SEÑAL dBm EN EL TIEMPO", lines,
                          color=color, line_colors=line_colors)

    def draw_networks(self, screen, y, max_y, max_x):
        with self._lock:
            access_points = list(self.aps) if self.live else list(self.snapshot.access_points)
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

    def draw_export(self, screen, y, max_y, max_x):
        config = self.recorder.config
        status_lines = []
        if self.recorder.active:
            samples = len(self.recorder.samples)
            status_lines.append(
                f"Estado     : ● GRABANDO · {samples} muestras · {self.recorder.elapsed_s():.0f} s transcurridos"
            )
            for destino in ("ia", "humano"):
                path = self.recorder.paths.get(destino)
                if path:
                    status_lines.append(f"Fichero {destino:<6}: {path}")
        else:
            status_lines.append("Estado     : parado (pulsa b para empezar a grabar)")

        settings = [
            f"Qué exportar: {config.destino}   (d para cambiar: humano → IA → ambos)",
            f"Cadencia    : cada {config.cadencia_s} s   (c para cambiar)",
            f"Duración    : {config.duracion_label()}   (u para cambiar)",
            f"Refresco pantalla: cada {self.interval:g} s   (+/- para cambiar)",
        ]
        y = self.panel(screen, y, "EXPORTACIÓN PERIÓDICA", settings)
        y = self.panel(screen, y, "GRABACIÓN", status_lines)
        last = []
        if self.recorder.paths.get("resumen"):
            last.append(f"Resumen     : {self.recorder.paths['resumen']}")
        if last:
            y = self.panel(screen, y, "ÚLTIMA GRABACIÓN", last)
        return y

    def draw_cloud(self, screen, y, max_y, max_x):
        config = cloud.load_config()
        if config:
            servicio = "WebDAV" if config.get("tipo") == "webdav" else "pCloud"
            lines = [
                f"Cuenta     : {config['user']} ({servicio})   (n para volver a entrar)",
                "Al parar una grabación se sube sola a la nube · m para subir ahora",
            ]
        else:
            lines = [
                "Sin cuenta configurada (n para entrar en Koofr: cuenta gratuita en koofr.com)",
                "Al configurarla, cada grabación se sube sola al terminar (m = subir ahora)",
            ]
        if max_y - y - 1 >= 3:
            self.panel(screen, y, "NUBE (Koofr)", lines)

    def show_help(self, screen):
        max_y, max_x = screen.getmaxyx()
        keys = [
            "1-4 / Tab    cambiar de pantalla",
            "r            refrescar los datos",
            "s            guardar informe TXT + JSON del momento",
            "i            cambiar de interfaz inalámbrica",
            "cursores     desplazarse por la lista de redes",
            "+ / -        más o menos refresco de pantalla",
            "flechas      (en SEÑAL) zoom de la escala del gráfico",
            "a            (en SEÑAL) volver a la escala automática",
            "d / c / u    (en EXPORTAR) destino, cadencia y duración",
            "b            (en EXPORTAR) empezar o parar la grabación",
            "n            (en EXPORTAR) entrar en Koofr para subir los análisis",
            "m            (en EXPORTAR) subir los análisis a la nube ahora",
            "h            abrir o cerrar esta ayuda",
            "q            salir",
        ]
        height = min(len(keys) + 4, max_y - 1)
        width = min(56, max_x - 1)
        window = curses.newwin(height, width, max(0, (max_y - height) // 2), max(0, (max_x - width) // 2))
        window.border()
        window.addstr(1, 2, "AYUDA", curses.A_BOLD)
        for index, line in enumerate(keys[: height - 3]):
            window.addstr(index + 2, 2, line[: width - 3])
        window.refresh()
        screen.nodelay(False)
        screen.getch()
        screen.nodelay(True)
        self.message = "1-4 pantallas · h ayuda · q salir"
    # ---------- bucle ----------

    def loop(self, screen):
        curses.curs_set(0)
        screen.keypad(True)
        screen.nodelay(True)
        delay_ms = int(self.interval * 1000)
        try:
            while True:
                self.draw(screen)
                waited = 0
                action = "refresh"
                while waited < delay_ms:
                    key = screen.getch()
                    if key in (ord("q"), ord("Q")):
                        return "quit"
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
                        if self.tab == 1:  # en SEÑAL, las flechas cambian la escala
                            actual = self.escala if self.escala is not None else self._span_auto()
                            self.escala = max(ESPANA_MIN, actual - 10)
                            self.message = f"Escala del gráfico: {self.escala} dBm (a para volver a automática)"
                        else:
                            self.scroll = max(0, self.scroll - 1)
                        action = "redraw"
                        break
                    if key in (curses.KEY_DOWN, ord("j")):
                        if self.tab == 1:
                            actual = self.escala if self.escala is not None else self._span_auto()
                            self.escala = min(ESPANA_MAX, actual + 10)
                            self.message = f"Escala del gráfico: {self.escala} dBm (a para volver a automática)"
                        else:
                            self.scroll += 1
                        action = "redraw"
                        break
                    if self.tab == 1 and key in (ord("a"), ord("A")):
                        self.escala = None
                        self.message = "Escala del gráfico: automática"
                        action = "redraw"
                        break
                    if key in (curses.KEY_PPAGE,):
                        self.scroll = max(0, self.scroll - 10)
                        action = "redraw"
                        break
                    if key in (curses.KEY_NPAGE,):
                        self.scroll += 10
                        action = "redraw"
                        break
                    if key in (9, curses.KEY_BTAB, curses.KEY_LEFT, curses.KEY_RIGHT):
                        if key == curses.KEY_BTAB:
                            self.tab = (self.tab - 1) % len(TABS)
                        else:
                            self.tab = (self.tab + 1) % len(TABS)
                        self.scroll = 0
                        action = "redraw"
                        break
                    if ord("1") <= key <= ord("4"):
                        self.tab = key - ord("1")
                        self.scroll = 0
                        action = "redraw"
                        break
                    if key == curses.KEY_RESIZE:
                        action = "redraw"
                        break
                    if key in (ord("+"), ord("=")):
                        self.interval = max(0.5, self.interval - 0.5)
                        delay_ms = int(self.interval * 1000)
                        self.message = f"Intervalo de refresco: {self.interval:g} s"
                        action = "redraw"
                        break
                    if key in (ord("-"), ord("_")):
                        self.interval = min(10.0, self.interval + 0.5)
                        delay_ms = int(self.interval * 1000)
                        self.message = f"Intervalo de refresco: {self.interval:g} s"
                        action = "redraw"
                        break
                    if self.tab == 3:
                        if key in (ord("d"), ord("D")):
                            self.recorder.config.next_destino()
                            self.message = f"Destino de exportación: {self.recorder.config.destino}"
                            action = "redraw"
                            break
                        if key in (ord("c"), ord("C")):
                            self.recorder.config.next_cadencia()
                            self.message = f"Cadencia: cada {self.recorder.config.cadencia_s} s"
                            action = "redraw"
                            break
                        if key in (ord("u"), ord("U")):
                            self.recorder.config.next_duracion()
                            self.message = f"Duración: {self.recorder.config.duracion_label()}"
                            action = "redraw"
                            break
                        if key in (ord("b"), ord("B")):
                            action = "toggle_record"
                            break
                        if key in (ord("n"), ord("N")):
                            action = "cloud_login"
                            break
                        if key in (ord("m"), ord("M")):
                            action = "upload"
                            break
                    curses.napms(50)
                    waited += 50
                if action == "save":
                    self.save_data()
                elif action == "interface":
                    self.switch_interface()
                elif action == "help":
                    self.show_help(screen)
                elif action == "cloud_login":
                    self.cloud_login_form(screen)
                elif action == "upload":
                    self.upload_to_cloud()
                elif action == "toggle_record":
                    if self.recorder.active:
                        paths = self.recorder.stop()
                        if paths:
                            self.message = f"Grabación terminada: {paths.get('resumen', paths)}"
                            self.auto_upload_recording(paths)
                    else:
                        self.recorder.start()
                        self.recorder.record(self.snapshot)
                        self.message = f"Grabación iniciada ({self.recorder.config.destino}, cada {self.recorder.config.cadencia_s} s)"
                elif action == "refresh" or waited >= delay_ms:
                    self.refresh_data()
        finally:
            self.cleanup()


def init_colors():
    try:
        curses.use_default_colors()
    except curses.error:
        pass
    for index, (fg, bg) in enumerate(
        [(curses.COLOR_RED, -1), (curses.COLOR_YELLOW, -1), (curses.COLOR_GREEN, -1),
         (curses.COLOR_CYAN, -1)],  # 4 = rejilla/etiquetas del gráfico, como el azul de wavemon
        start=1
    ):
        try:
            curses.init_pair(index, fg, bg)
        except curses.error:
            pass


def _ensure_utf8_locale():
    """Fuerza un locale UTF-8 para que curses lea ñ/acentos correctamente.

    En Raspbian Lite por SSH el locale puede quedar en C/POSIX; entonces
    get_wch() parte la contraseñía en bytes (mojibake) y el login falla aunque
    las credenciales sean correctas. C.UTF-8 siempre existe en glibc.
    """
    import locale

    try:
        current = locale.setlocale(locale.LC_CTYPE)
    except locale.Error:
        current = "C"
    if "utf" not in current.lower():
        os.environ["LC_ALL"] = "C.UTF-8"
        try:
            locale.setlocale(locale.LC_ALL, "C.UTF-8")
        except locale.Error:
            pass


def run_tui(snapshot, interval=1.0):
    _ensure_utf8_locale()

    def _run(screen):
        init_colors()
        return Tui(snapshot, interval).loop(screen)

    try:
        curses.wrapper(_run)
    except curses.error as error:
        raise SystemExit(
            f"No se pudo iniciar la interfaz de texto ({error}). "
            "Usa --txt, --json o --save para el modo sin interfaz."
        )
