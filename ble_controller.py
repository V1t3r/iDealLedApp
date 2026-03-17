import simplepyble
import threading
import time
from Crypto.Cipher import AES

SECRET_ENCRYPTION_KEY = bytes([
    0x34, 0x52, 0x2A, 0x5B, 0x7A, 0x6E, 0x49, 0x2C, 
    0x08, 0x09, 0x0A, 0x9D, 0x8D, 0x2A, 0x23, 0xF8
])

SERVICE_UUID             = "0000fff0-0000-1000-8000-00805f9b34fb"
WRITE_CMD_UUID           = "d44bc439-abfd-45a2-b575-925416129600"
WRITE_DATA_UUID          = "d44bc439-abfd-45a2-b575-92541612960a"
NOTIFICATION_UUID        = "d44bc439-abfd-45a2-b575-925416129601"

COMMAND_BYTES = {
    "TYPE1" : {
        "turn_on_bytes"  : bytearray.fromhex("06 4C 45 44 4F 4E 00 00 00 00 00 00 00 00 00 00"),
        "turn_off_bytes" : bytearray.fromhex("06 4C 45 44 4F 46 46 00 00 00 00 00 00 00 00 00"),
        "rgb_bytes" :      bytearray.fromhex("07 43 4F 4C 4F 00 FF 00 00 00 00 00 00 00 00 00"),
        "red_offset" :     6,
        "green_offset" :   5,
        "blue_offset" :    7,
        "effects_bytes" :  bytearray.fromhex("06 4C 49 47 48 54 0C 00 00 00 00 00 00 00 00 00"),
        "effect_offset" :  5,
    },
    "TYPE2" : {
        "turn_on_bytes"  : bytearray.fromhex("05 54 55 52 4E 01 00 00 00 00 00 00 00 00 00 00"),
        "turn_off_bytes" : bytearray.fromhex("05 54 55 52 4E 00 00 00 00 00 00 00 00 00 00 00"),
        "rgb_bytes" :      bytearray.fromhex("0F 53 47 4C 53 00 00 64 50 1F 00 00 1F 00 00 32"),
        "red_offset" :     9,
        "green_offset" :   10,
        "blue_offset" :    11,
        "effects_bytes" :  bytearray.fromhex("0A 4D 55 4C 54 08 00 64 50 07 32 00 00 00 00 00"),
        "effect_offset" :  5,
    }
}

class BleController:
    def __init__(self, log_callback=None):
        self.log_callback = log_callback
        adapters = simplepyble.Adapter.get_adapters()
        if len(adapters) == 0:
            self.log("ОШИБКА: Bluetooth адаптер не найден!")
            self.adapter = None
        else:
            self.adapter = adapters[0]
            self.log(f"Адаптер инициализирован: {self.adapter.identifier()}")
            
        self.client = None
        self.command_type = "TYPE2"  # Значение по умолчанию
        
    def log(self, msg):
        if self.log_callback:
            self.log_callback(msg)
            
    def _encrypt(self, data: bytearray):
        cipher = AES.new(SECRET_ENCRYPTION_KEY, AES.MODE_ECB)
        return cipher.encrypt(data)
        
    def scan(self, callback):
        """Сканирование BLE устройств (в отдельном потоке)"""
        def _task():
            if not self.adapter:
                callback([])
                return
            self.log("Начинаю сканирование BLE устройств (5 сек)...")
            self.adapter.scan_for(5000)
            devices = self.adapter.scan_get_results()
            valid_devices = [d for d in devices if d.identifier().startswith("ISP-") or d.identifier().startswith("IDL-")]
            self.log(f"Найдено {len(valid_devices)} подходящих устройств.")
            callback(valid_devices)
        threading.Thread(target=_task, daemon=True).start()
        
    def connect(self, ble_device, callback):
        """Подключение к выбранному устройству (Peripheral)"""
        def _task():
            self.log(f"Подключение к {ble_device.identifier()} [{ble_device.address()}]...")
            try:
                ble_device.connect()
                self.client = ble_device
                self.log(f"Успешно подключено. MTU: {ble_device.mtu()}")
                
                # Задержка 3 секунды, как в рабочем idealled_controller.py
                self.log("Ждем 3 секунды инициализации контроллера...")
                time.sleep(3)
                
                def _notification_handler(data):
                    self.log(f"<- Уведомление: {data.hex()}")
                    
                self.client.notify(SERVICE_UUID, NOTIFICATION_UUID, _notification_handler)
                self.log("Подписка на уведомления выполнена успешно.")
                
                callback(True, "")
            except Exception as e:
                self.log(f"Ошибка подключения: {e}")
                callback(False, str(e))
        threading.Thread(target=_task, daemon=True).start()
        
    def disconnect(self, callback=None):
        """Отключение"""
        def _task():
            self.log("Отключение...")
            if self.client and self.client.is_connected():
                self.client.disconnect()
                self.log("Устройство отключено.")
            self.client = None
            if callback:
                callback()
        threading.Thread(target=_task, daemon=True).start()

    def write_packet(self, packet):
        """Шифрование и отправка командного пакета"""
        def _task():
            if self.client and self.client.is_connected():
                encrypted = self._encrypt(packet)
                self.log(f"-> CMD: {encrypted.hex()}")
                self.client.write_request(SERVICE_UUID, WRITE_CMD_UUID, bytes(encrypted))
        threading.Thread(target=_task, daemon=True).start()

    def write_colour_data(self, packet):
        """Отправка пакета цветовых данных (без шифрования)"""
        def _task():
            if self.client and self.client.is_connected():
                self.log(f"-> DATA (len {len(packet)})")
                self.client.write_request(SERVICE_UUID, WRITE_DATA_UUID, bytes(packet))
        threading.Thread(target=_task, daemon=True).start()

    def set_lamp_count(self, count):
        packet = bytearray.fromhex("09 4C 41 4D 50 4E 00 32 00 32 00 00 00 00 00 00")
        top = count >> 8
        bottom = count & 0xFF
        packet[6] = top
        packet[7] = bottom
        packet[8] = top
        packet[9] = bottom
        self.write_packet(packet)

    def turn_on(self):
        packet = COMMAND_BYTES[self.command_type]["turn_on_bytes"].copy()
        self.write_packet(packet)

    def turn_off(self):
        packet = COMMAND_BYTES[self.command_type]["turn_off_bytes"].copy()
        self.write_packet(packet)

    def set_color(self, r, g, b, brightness=255):
        packet = COMMAND_BYTES[self.command_type]["rgb_bytes"].copy()
        
        red = int(r * brightness / 255) >> 3
        green = int(g * brightness / 255) >> 3
        blue = int(b * brightness / 255) >> 3

        packet[COMMAND_BYTES[self.command_type]["red_offset"]] = red
        packet[COMMAND_BYTES[self.command_type]["green_offset"]] = green
        packet[COMMAND_BYTES[self.command_type]["blue_offset"]] = blue

        if self.command_type == "TYPE2":
            packet[12] = red
            packet[13] = green
            packet[14] = blue
            
        self.write_packet(packet)

    def set_effect(self, effect_id, speed=50, brightness=255):
        packet = COMMAND_BYTES[self.command_type]["effects_bytes"].copy()
        if effect_id > 11:
            effect_id = 11

        brightness_pct = int(brightness / 255 * 100)

        if self.command_type == "TYPE2":
            packet[COMMAND_BYTES[self.command_type]["effect_offset"]] = effect_id
            packet[6] = 0 # reverse
            packet[8] = speed
            packet[10] = brightness_pct
            self.write_packet(packet)
            
            self._write_rainbow_type2(brightness_pct)
        else:
            packet[COMMAND_BYTES[self.command_type]["effect_offset"]] = effect_id
            self.write_packet(packet)

    def _write_rainbow_type2(self, brightness_pct):
        import colorsys
        colour_list = []
        colour_divisions = int(360 / 7)
        for i in range(7):
            h = i * colour_divisions
            r, g, b = colorsys.hsv_to_rgb(h / 360, 1, brightness_pct / 100.0)
            colour_list.append((int(r * 255), int(g * 255), int(b * 255)))
        
        colour_data = bytearray()
        colour_data.append(len(colour_list) * 3)
        colour_data.append(0)
        for colour in colour_list:
            colour_data.append(colour[0])
            colour_data.append(colour[1])
            colour_data.append(colour[2])
            
        self.write_colour_data(colour_data)
