import customtkinter as ctk
from tkinter import colorchooser
from ble_controller import BleController

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("iDealLED Controller")
        self.geometry("550x950")
        
        self.ble = BleController(log_callback=self.add_log)
        self.devices = []
        self.selected_device = None
        self.is_connected = False
        
        self.current_r = 255
        self.current_g = 255
        self.current_b = 255
        
        self._build_ui()

    def _build_ui(self):
        # Фрейм подключения
        conn_frame = ctk.CTkFrame(self)
        conn_frame.pack(pady=10, padx=10, fill="x")
        
        self.scan_btn = ctk.CTkButton(conn_frame, text="Scan Devices", command=self.scan_devices)
        self.scan_btn.pack(pady=5, padx=5, fill="x")
        
        self.device_combo = ctk.CTkComboBox(conn_frame, values=["No devices found"], state="readonly")
        self.device_combo.pack(pady=5, padx=5, fill="x")
        
        self.connect_btn = ctk.CTkButton(conn_frame, text="Connect", command=self.toggle_connect)
        self.connect_btn.pack(pady=5, padx=5, fill="x")

        self.status_lbl = ctk.CTkLabel(conn_frame, text="Status: Disconnected", text_color="red")
        self.status_lbl.pack(pady=5)
        
        # Фрейм базовых настроек
        settings_frame = ctk.CTkFrame(self)
        settings_frame.pack(pady=10, padx=10, fill="x")
        
        ctk.CTkLabel(settings_frame, text="Количество диодов:").pack(pady=(5,0))
        self.led_count_entry = ctk.CTkEntry(settings_frame, justify="center")
        self.led_count_entry.insert(0, "100")
        self.led_count_entry.pack(pady=5)
        
        self.set_leds_btn = ctk.CTkButton(settings_frame, text="Применить количество", command=self.set_leds)
        self.set_leds_btn.pack(pady=5)
        
        # Фрейм управления
        ctrl_frame = ctk.CTkFrame(self)
        ctrl_frame.pack(pady=10, padx=10, fill="both", expand=True)
        
        self.power_switch = ctk.CTkSwitch(ctrl_frame, text="Power (Вкл/Выкл)", command=self.toggle_power)
        self.power_switch.pack(pady=10)
        
        ctk.CTkLabel(ctrl_frame, text="Яркость").pack()
        self.brightness_slider = ctk.CTkSlider(ctrl_frame, from_=0, to=255, command=self.update_color)
        self.brightness_slider.set(255)
        self.brightness_slider.pack(pady=5, fill="x", padx=20)
        
        self.color_btn = ctk.CTkButton(ctrl_frame, text="Выбрать цвет (Color Picker)", command=self.pick_color)
        self.color_btn.pack(pady=15)
        
        ctk.CTkLabel(ctrl_frame, text="Эффекты").pack(pady=(10,0))
        self.effect_combo = ctk.CTkComboBox(ctrl_frame, values=[f"Effect {i:02d}" for i in range(1, 11)], command=self.set_effect)
        self.effect_combo.pack(pady=5)
        
        ctk.CTkLabel(ctrl_frame, text="Скорость эффекта").pack()
        self.speed_slider = ctk.CTkSlider(ctrl_frame, from_=1, to=100, command=self.update_effect)
        self.speed_slider.set(50)
        self.speed_slider.pack(pady=5, fill="x", padx=20)
        
        # Фрейм логов
        log_frame = ctk.CTkFrame(self)
        log_frame.pack(pady=10, padx=10, fill="both", expand=True)
        ctk.CTkLabel(log_frame, text="Логи (Console)").pack(pady=(5,0))
        self.log_box = ctk.CTkTextbox(log_frame, state="disabled", height=150)
        self.log_box.pack(fill="both", expand=True, pady=5, padx=5)

    def add_log(self, msg):
        """Безопасное добавление лога из любого потока"""
        def _append():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        self.after(0, _append)

    def scan_devices(self):
        """Запуск сканирования BLE устройств"""
        self.scan_btn.configure(state="disabled", text="Сканирование...")
        self.ble.scan(self.on_scan_complete)
        
    def on_scan_complete(self, devices):
        """Коллбек по завершению сканирования (заворачиваем в UI поток)"""
        def _update():
            self.devices = devices
            self.scan_btn.configure(state="normal", text="Scan Devices")
            if devices:
                self.device_combo.configure(values=[f"{d.identifier()} [{d.address()}]" for d in devices])
                self.device_combo.set(f"{devices[0].identifier()} [{devices[0].address()}]")
            else:
                self.device_combo.configure(values=["No devices found"])
                self.device_combo.set("No devices found")
        self.after(0, _update)

    def toggle_connect(self):
        """Обработка кнопки подключения/отключения"""
        if self.is_connected:
            self.ble.disconnect(self.on_disconnect)
        else:
            selection = self.device_combo.get()
            if selection and "[" in selection:
                mac = selection.split("[")[1].replace("]", "")
                selected_device = next((d for d in self.devices if d.address() == mac), None)
                if selected_device:
                    self.connect_btn.configure(state="disabled", text="Connecting...")
                    self.ble.connect(selected_device, self.on_connect_result)
                else:
                    self.add_log(f"Ошибка: устройство {mac} не найдено в кэше сканирования. Сделайте Scan заново.")

    def on_connect_result(self, success, error_msg):
        """Коллбек результата подключения"""
        def _update():
            self.connect_btn.configure(state="normal")
            if success:
                self.add_log("GUI: Успешное соединение установлено!")
                self.is_connected = True
                self.connect_btn.configure(text="Disconnect")
                self.status_lbl.configure(text="Status: Connected", text_color="green")
                self.power_switch.select()
            else:
                self.status_lbl.configure(text=f"Error: {error_msg}", text_color="red")
        self.after(0, _update)
            
    def on_disconnect(self):
        """Коллбек при отключении"""
        def _update():
            self.is_connected = False
            self.connect_btn.configure(text="Connect")
            self.status_lbl.configure(text="Status: Disconnected", text_color="red")
            self.power_switch.deselect()
        self.after(0, _update)

    def set_leds(self):
        """Установить количество светодиодов"""
        try:
            count = int(self.led_count_entry.get())
            self.ble.set_lamp_count(count)
        except ValueError:
            pass

    def toggle_power(self):
        """Включить/выключить гирлянду"""
        if self.power_switch.get() == 1:
            self.ble.turn_on()
        else:
            self.ble.turn_off()

    def pick_color(self):
        """Вызов стандартного колор пикера ОС"""
        color = colorchooser.askcolor(title="Выберите цвет")
        if color and color[0]:
            r, g, b = [int(x) for x in color[0]]
            self.current_r = r
            self.current_g = g
            self.current_b = b
            self.update_color()

    def update_color(self, _=None):
        """Отправить цвет гирлянде"""
        brightness = int(self.brightness_slider.get())
        self.ble.set_color(self.current_r, self.current_g, self.current_b, brightness)

    def set_effect(self, choice):
        """Выбрать эффект из списка"""
        self.update_effect()

    def update_effect(self, _=None):
        """Применить эффект со слайдерами скорости и яркости"""
        effect_str = self.effect_combo.get()
        try:
            effect_id = int(effect_str.replace("Effect ", ""))
        except:
            return
        speed = int(self.speed_slider.get())
        brightness = int(self.brightness_slider.get())
        self.ble.set_effect(effect_id, speed, brightness)

if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")
    app = App()
    app.mainloop()
