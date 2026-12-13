WIDGET_ID = "net_spike_radar"
WIDGET_NAME = "Net-Spike & Traffic Radar"
DEFAULT_W = 280
DEFAULT_H = 115

# Хранилище состояния между кадрами
_state = {
    "last_t": 0.0,
    "last_recv": 0,
    "last_sent": 0,
    "rx_kbps": 0.0,
    "tx_kbps": 0.0,
    "history_rx": [0.0] * 60,
    "history_tx": [0.0] * 60,
    "spike_timer": 0.0,
    "was_active": False
}

def _format_speed(kbps):
    if kbps >= 1024.0:
        return f"{kbps / 1024.0:.2f} MB/s"
    return f"{kbps:.1f} KB/s"

def render(dl, x, y, w, h, opacity, accent, imgui, time_sec):
    # Инициализация при первом запуске
    if _state["last_t"] == 0.0:
        net = psutil.net_io_counters()
        _state["last_t"] = time_sec
        _state["last_recv"] = net.bytes_recv
        _state["last_sent"] = net.bytes_sent

    dt = time_sec - _state["last_t"]
    # Обновляем данные 10 раз в секунду (каждые 0.1 сек) для плавности и точности
    if dt >= 0.1:
        net = psutil.net_io_counters()
        rx_diff = max(0, net.bytes_recv - _state["last_recv"])
        tx_diff = max(0, net.bytes_sent - _state["last_sent"])

        rx_kbps = (rx_diff / 1024.0) / dt
        tx_kbps = (tx_diff / 1024.0) / dt

        _state["rx_kbps"] = rx_kbps
        _state["tx_kbps"] = tx_kbps
        _state["last_recv"] = net.bytes_recv
        _state["last_sent"] = net.bytes_sent
        _state["last_t"] = time_sec

        _state["history_rx"].append(rx_kbps)
        _state["history_rx"].pop(0)
        _state["history_tx"].append(tx_kbps)
        _state["history_tx"].pop(0)

        # Детектор микро-фризов (Spike Detection):
        # Если до этого шел стабильный поток (> 15 KB/s), а сейчас резко упал почти в ноль (< 1.5 KB/s)
        avg_prev = sum(_state["history_rx"][-8:-2]) / 6.0
        if avg_prev > 15.0 and rx_kbps < 1.5:
            _state["spike_timer"] = 1.5  # Держим алерт 1.5 секунды

    if _state["spike_timer"] > 0:
        _state["spike_timer"] = max(0.0, _state["spike_timer"] - 0.016)

    is_spike = _state["spike_timer"] > 0

    # Цвета (меняем рамку на тревожно-красную при потере потока)
    bg = imgui.get_color_u32(imgui.ImVec4(0.06, 0.06, 0.08, 0.88 * opacity))
    if is_spike:
        pulse = 0.5 + 0.5 * math.sin(time_sec * 18.0)
        brd = imgui.get_color_u32(imgui.ImVec4(1.0, 0.2, 0.2, (0.4 + 0.6 * pulse) * opacity))
    else:
        brd = imgui.get_color_u32(imgui.ImVec4(1.0, 1.0, 1.0, 0.14 * opacity))

    txt_main = imgui.get_color_u32(imgui.ImVec4(0.95, 0.96, 0.98, opacity))
    txt_dim = imgui.get_color_u32(imgui.ImVec4(0.60, 0.62, 0.68, opacity))
    col_rx = imgui.get_color_u32(imgui.ImVec4(accent[0], accent[1], accent[2], 0.95 * opacity))
    col_rx_fill = imgui.get_color_u32(imgui.ImVec4(accent[0], accent[1], accent[2], 0.18 * opacity))
    col_tx = imgui.get_color_u32(imgui.ImVec4(0.35, 0.85, 0.65, 0.85 * opacity))
    col_warn = imgui.get_color_u32(imgui.ImVec4(1.0, 0.25, 0.25, opacity))

    # Фон и рамка
    dl.add_rect_filled(imgui.ImVec2(x, y), imgui.ImVec2(x + w, y + h), bg, 8.0)
    dl.add_rect(imgui.ImVec2(x, y), imgui.ImVec2(x + w, y + h), brd, 8.0, thickness=1.5 if is_spike else 1.0)

    # Заголовок и статус
    dl.add_text(imgui.ImVec2(x + 12, y + 9), txt_dim, "NET RADAR")
    if is_spike:
        dl.add_text(imgui.ImVec2(x + w - 92, y + 9), col_warn, "⚠ LAG SPIKE")
    else:
        dl.add_text(imgui.ImVec2(x + w - 62, y + 9), col_tx, "● STABLE")

    # Показатели скорости (Download / Upload)
    rx_str = f"▼ {_format_speed(_state['rx_kbps'])}"
    tx_str = f"▲ {_format_speed(_state['tx_kbps'])}"
    dl.add_text(imgui.ImVec2(x + 12, y + 27), col_rx, rx_str)
    dl.add_text(imgui.ImVec2(x + w * 0.52, y + 27), col_tx, tx_str)

    # Область графика (осциллографа)
    gx1, gy1 = x + 12, y + 48
    gx2, gy2 = x + w - 12, y + h - 10
    gw = gx2 - gx1
    gh = gy2 - gy1

    if gw > 10 and gh > 10:
        # Сетка графика
        grid_col = imgui.get_color_u32(imgui.ImVec4(1.0, 1.0, 1.0, 0.06 * opacity))
        dl.add_rect_filled(imgui.ImVec2(gx1, gy1), imgui.ImVec2(gx2, gy2), grid_col, 4.0)
        mid_y = gy1 + gh * 0.5
        dl.add_line(imgui.ImVec2(gx1, mid_y), imgui.ImVec2(gx2, mid_y), grid_col, 1.0)

        # Авто-масштабирование по пику в истории (минимум 50 KB/s, чтобы график не прыгал от шума)
        peak = max(50.0, max(_state["history_rx"]), max(_state["history_tx"]))
        n = len(_state["history_rx"])
        step_x = gw / max(1, n - 1)

        # Отрисовка линий RX (входящий) и TX (исходящий)
        for i in range(n - 1):
            x1 = gx1 + i * step_x
            x2 = gx1 + (i + 1) * step_x

            # TX (тонкая зеленая линия на фоне)
            ty1 = gy2 - (_state["history_tx"][i] / peak) * gh
            ty2 = gy2 - (_state["history_tx"][i + 1] / peak) * gh
            dl.add_line(imgui.ImVec2(x1, ty1), imgui.ImVec2(x2, ty2), col_tx, 1.2)

            # RX (основная акцентная линия + легкая заливка под ней)
            ry1 = gy2 - (_state["history_rx"][i] / peak) * gh
            ry2 = gy2 - (_state["history_rx"][i + 1] / peak) * gh
            dl.add_line(imgui.ImVec2(x1, ry1), imgui.ImVec2(x2, ry2), col_rx, 2.0)
